"""Disposable page reconstruction. Offline assembly, read-only wireless preflight by default."""
import io
import json
from ctypes import c_float
from dataclasses import replace
from uuid import UUID, uuid4
from zipfile import ZipFile, ZIP_DEFLATED
from rmscene.scene_stream import (AuthorIdsBlock, CrdtId, CrdtSequenceItem,
    SceneLineItemBlock, read_blocks, read_tree, write_blocks, si)
import native_trial as t
from native_trial import require

TITLE = "IB Reconstructed 7429"

def encode(blocks):
    buf=io.BytesIO()
    write_blocks(buf,blocks,options={"version":"3.10"})
    return buf.getvalue()


def scene_parts(data):
    """Keep unknown records verbatim. Only author tables may be re-encoded."""
    header=encode([])
    require(data.startswith(header),'scene version mismatch')
    offset=len(header)
    records=[]
    authors={}
    while offset<len(data):
        size=int.from_bytes(data[offset:offset+4],'little')
        end=offset+8+size
        require(end<=len(data),'truncated scene')
        record=data[offset:end]
        if record[7]==AuthorIdsBlock.BLOCK_TYPE:
            [table]=read_blocks(io.BytesIO(header+record))
            require(isinstance(table,AuthorIdsBlock) and encode([table])==header+record,
                    'unsupported author table')
            for idx,uid in table.author_uuids.items():
                require(idx not in authors or authors[idx]==uid,'ambiguous author')
                authors[idx]=uid
        else:
            records.append(record)
        offset=end
    require(authors,'author table missing')
    return authors,b''.join(records)


def preserved(original,merged):
    authors,body=scene_parts(original)
    newer,more=scene_parts(merged)
    return authors.items()<=newer.items() and more.startswith(body)


def lines(tree):
    return [v for v in tree.walk() if isinstance(v,si.Line)]


def combine(original,answer,box,reserved=()):
    tree = read_tree(io.BytesIO(original))
    [layer] = [v for v in tree.root.children.values() if v.label.value=="InkBridge"]
    require(layer.visible.value and not tree.root_text, "unsupported hidden layer or text")
    x,y,r,b = box
    require(0<=x<r<=1404 and 0<=y<b<1872, "invalid box")
    ink = [p for line in lines(tree) for p in line.points]
    require(any(x<=p.x+702<=r and y<=p.y<=b for p in ink), "no ink at query")
    # Allow a small tail only on a stroke that crosses the selection.
    for line in lines(tree):
        if any(p.y>b for p in line.points):
            require(all(p.y<=b+8 for p in line.points) and
                    any(x<=p.x+702<=r and y<=p.y<=b for p in line.points),
                    "ink below question")
    b = max(b,max(p.y for p in ink))
    reply = lines(read_tree(io.BytesIO(answer)))
    pts = [p for line in reply for p in line.points]
    require(pts and all(line.tool==si.Pen.FINELINER_2 for line in reply), "unexpected answer")
    dx,dy = x-702-min(p.x for p in pts), b+32-min(p.y for p in pts)
    require(max(p.x for p in pts)+dx<=min(680,r-702) and
            max(p.y for p in pts)+dy<1850, "answer does not fit")
    authors,body=scene_parts(original)
    ids=set(authors)
    require(ids and max(ids)<250, "author mapping unavailable")
    index = max(ids.union(reserved))+1
    require(index < 255, "author slots exhausted")
    author = uuid4()
    authors[index]=author
    additions = []
    left = layer.children.keys()[-1]
    start=max(1000,1+max(k.part2 for k in layer.children.keys()))
    for n,line in enumerate(reply,start):
        item = CrdtId(index,n)
        # Match the scene's single-precision coordinates before exact round-trip checks.
        stroke = replace(line,points=[replace(p,x=c_float(p.x+dx).value,
                                              y=c_float(p.y+dy).value) for p in line.points])
        additions.append(SceneLineItemBlock(layer.node_id,
            CrdtSequenceItem(item,left,CrdtId(0,0),0,stroke)))
        left = item
    merged=encode([AuthorIdsBlock(author_uuids=authors)])+body+encode(additions)[len(encode([])):]
    require(preserved(original,merged),'original scene records changed')
    check = read_tree(io.BytesIO(merged))
    require(len(lines(check))==len(lines(tree))+len(reply), "stroke count mismatch")
    children = check[layer.node_id].children
    for block in additions:
        require(children[block.item.item_id]==block.item.value, "new stroke mismatch")
    return merged, index, author


def assets(archive,doc,page):
    result={}
    with ZipFile(io.BytesIO(archive)) as z:
        for n in z.namelist():
            if not n.startswith(doc+'/'+page+'/'):
                continue
            name=n.split('/',2)[2]
            require(name.endswith('.jpg') and str(UUID(name[:-4]))+'.jpg'==name and
                    name not in result, 'unexpected page attachment')
            value=z.read(n)
            require(value.startswith(b'\xff\xd8\xff'), 'invalid JPEG')
            result[name]=value
    return result


def assemble(archive,doc,ids,box,*,answer=None,title=TITLE,target=None):
    source = 2 if answer is None else len(ids)-1
    if target is not None:
        require(answer is not None and target in ids,"invalid target")
        source = ids.index(target)
    require((len(ids)==4 if answer is None else 5<=len(ids)<=30) and t.pages(archive)==ids, "wrong source snapshot")
    with ZipFile(io.BytesIO(archive)) as z:
        content = json.loads(z.read(doc+'.content'))
        require(content['orientation']=='portrait' and content['customZoomScale']==1 and
                content['customZoomCenterX']==0 and content['customZoomCenterY']==936 and
                content['customZoomPageWidth']==1404 and content['customZoomPageHeight']==1872,
                "requires default portrait layout")
        require(all(n in [doc+'.content',doc+'.metadata']+[doc+'/'+p+'.rm' for p in ids] or
                    any(n.startswith(doc+'/'+p+'/') for p in ids)
                    for n in z.namelist()), "external assets need separate handling")
        original = z.read(doc+'/'+ids[source]+'.rm')
        if answer is None:
            answer = z.read(doc+'/'+ids[3]+'.rm')
    attachments=assets(archive,doc,ids[source])
    cp = content['cPages']
    merged,index,author = combine(original,answer,box,[u['second'] for u in cp['uuids']])
    require(index not in [u['second'] for u in cp['uuids']], "author conflict")
    cp['uuids'].append(dict(first=str(author),second=index))
    row = next(p for p in cp['pages'] if p['id']==ids[source])
    require(row['template']['value']=='Blank' and not content.get('pageTags'), "unexpected template or tags")
    newdoc,newpage = str(uuid4()),str(uuid4())
    cp['pages']=[dict(id=newpage,template=row['template'],idx=dict(timestamp='1:2',value='ba'))]
    cp['lastOpened']=dict(timestamp='1:1',value=newpage)
    content.update(pageCount=1,coverPageNumber=0,sizeInBytes=str(len(merged)+sum(map(len,attachments.values()))),tags=[])
    now=str(t.time.time_ns()//1000000)
    meta=dict(visibleName=title,type='DocumentType',createdTime=now,lastModified=now,
              parent='',pinned=False,lastOpenedPage=0)
    out=io.BytesIO()
    with ZipFile(out,'w',ZIP_DEFLATED) as z:
        z.writestr(newdoc+'.content',json.dumps(content))
        z.writestr(newdoc+'.metadata',json.dumps(meta))
        z.writestr(newdoc+'/'+newpage+'.rm',merged)
        for filename,payload in attachments.items():
            z.writestr(newdoc+'/'+newpage+'/'+filename,payload)
    data=out.getvalue()
    require(t.pages(data)==[newpage] and t.single_page(data)==merged, "archive mismatch")
    return data
