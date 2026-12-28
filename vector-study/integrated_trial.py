"""Approval-gated integrated trial in IB Copy 7429. Read-only unless --watch."""
import argparse
import re
import secrets
from uuid import UUID
import hashlib
import io
import json
import time
from zipfile import ZipFile
import native_trial as t
from native_trial import require
from reconstruct import assemble, preserved, assets


def snapshot(request,target=None):
    doc=t.lookup(request,t.TARGET)
    raw=request('/download/'+doc+'/rmdoc')
    ids=t.pages(raw)
    require(5<=len(ids)<=30, 'expected 5 to 30 pages')
    if target is None:
        target=ids[-1]
    require(target in ids,'unknown capture page')
    with ZipFile(io.BytesIO(raw)) as z:
        page=z.read(doc+'/'+target+'.rm')
    return (doc,ids),raw,page


def inspect_archive(raw,doc,ids,original,inserted=None):
    require(t.pages(raw)==ids,'unexpected page order')
    with ZipFile(io.BytesIO(raw)) as z:
        require(z.testzip() is None and len(z.namelist())==len(set(z.namelist())),'invalid archive')
        c=json.loads(z.read(doc+'.content'))
        require(c['pageTags']==[] and c['coverPageNumber']!=ids.index(original),'tags or cover present')
        rows={r['id']:r for r in c['cPages']['pages']}
        require(all(rows[i]['template']['value']=='Blank' for i in ([original,inserted] if inserted else [original])),
                'template changed')
        files={name:z.read(name) for name in z.namelist() if name.startswith(doc+'/')}
        return rows[original],files


def claim_path(root,doc,key):
    return root/'documents'/doc/('native-'+hashlib.sha256(key.encode()).hexdigest())


BACKUP='IB Copy 7429 before replacement.rmdoc'


def verify(request,claim,packet,inserted):
    record=json.loads((claim/'verification.json').read_text())
    doc,ids=packet['doc'],packet['original']
    require(record['doc']==doc==t.lookup(request,t.TARGET) and record['pages']==ids and
            packet['action']=='replace' and inserted not in ids and str(UUID(inserted))==inserted,
            'wrong replacement target')
    target=packet['page']
    require(target==record['target'] and target in ids,'capture target changed')
    slot=ids.index(target)+1
    saved=(claim/BACKUP).read_bytes()
    require(hashlib.sha256(saved).hexdigest()==record['backup'],'backup changed')
    row,files=inspect_archive(saved,doc,ids,target)
    raw=request('/download/'+doc+'/rmdoc')
    current,latest=inspect_archive(raw,doc,ids[:slot]+[inserted]+ids[slot:],target,inserted)
    prefix=doc+'/'+inserted
    require(row==current and files=={k:v for k,v in latest.items()
            if k!=prefix+'.rm' and not k.startswith(prefix+'/')},'original pages changed')
    original=files[doc+'/'+target+'.rm']
    merged=latest[prefix+'.rm']
    require(hashlib.sha256(merged).hexdigest()==record['merged'] and preserved(original,merged)
            and assets(saved,doc,target)==assets(raw,doc,inserted),'copy differs')
    (claim/'removal-requested').mkdir()
    return dict(packet,mode='verified',inserted=inserted)


def process(request,root,dest,key,text,action='add'):
    require(action in ('add','replace'),'invalid choice')
    doc,ids=dest
    _,answer,packet=t.prepare(key,text,dest,any_page=True)
    target=packet["page"]
    claim=claim_path(root,doc,key)
    require(not claim.exists(),'capture already attempted')
    m=t.publisher.KEY.fullmatch(key)
    box=[int(m[k]) for k in ('x','y','r','b')]
    title='IB Combined '+packet['token'][:12]
    current,archive,original=snapshot(request,target)
    require(current==dest,'page order changed')
    data=assemble(archive,doc,ids,box,answer=t.single_page(answer),title=title,target=target)
    merged=t.single_page(data)
    require(preserved(original,merged),'source scene not preserved')
    require(not any(x.get('VisibleName')==title for x in json.loads(request('/documents/'))),
            'temporary notebook already exists')
    claim.mkdir()
    if action=='replace':
        inspect_archive(archive,doc,ids,target)
        with (claim/BACKUP).open('xb') as f:
            f.write(archive)
        require((claim/BACKUP).read_bytes()==archive,'backup mismatch')
    (claim/'verification.json').write_text(json.dumps(dict(doc=doc,pages=ids,target=target,title=title,backup=hashlib.sha256(archive).hexdigest(),
        original=hashlib.sha256(original).hexdigest(),merged=hashlib.sha256(merged).hexdigest())))
    request('/upload',(title,data))
    time.sleep(2)
    source=t.lookup(request,title)
    require(source!=doc,'ambiguous source')
    received=request('/download/'+source+'/rmdoc')
    require(len(t.pages(received))==1 and t.single_page(received)==merged,'import mismatch')
    expected=assets(archive,doc,target)
    require(assets(received,source,t.pages(received)[0])==expected,'image attachments differ')
    latest,latest_raw,page=snapshot(request,target)
    require(latest==dest and page==original and assets(latest_raw,doc,target)==expected,
            'original changed during upload')
    return dict(packet,action=action,source=source,mode='approved',box=[box[0],box[1],box[2]-box[0],box[3]-box[1]])



def event(label,token,pattern):
    require(re.fullmatch('[a-f0-9]{24}',token),'invalid token')
    prefix='InkBridge '+label+' '+token+' '
    cmd = ('pid=$(pidof xochitl) && journalctl -b _PID="$pid" -o cat --no-pager -n 500 '
           "| grep -F '"+prefix+"'")
    output=t.subprocess.run(t.SSH[:-1]+[cmd],capture_output=True,timeout=12)
    lines=re.sub(r'\x1b\[[0-9;]*m','',output.stdout.decode())
    function={'approve combined':'ibApproveCombined','replacement ready':'ibCombinedStep'}[label]
    suffix=r'(?: \('+function+r' qrc:/qml/device/view/main/MainView\.qml:\d+\))? *$'
    matches=re.findall(re.escape(prefix)+'('+pattern+')'+suffix,lines,re.M)
    return matches[0] if output.returncode==0 and len(matches)==1 else None


def authorize_removal(root,key,result):
    deadline=time.monotonic()+35
    while time.monotonic()<deadline:
        inserted=event('replacement ready',result['token'],'[a-f0-9-]{36}')
        if inserted:
            with t.bridge() as request:
                verified=verify(request,claim_path(root,result['doc'],key),result,inserted)
            t.notify(verified)
            print('Verified backup and both pages. Sent one removal authorization.',flush=True)
            return
        time.sleep(0.6)
    raise TimeoutError('no verified navigation')


def handle(root,doc,key):
    text=(root/'documents'/doc/'responses'/(key+'.md')).read_bytes()
    with t.bridge() as request:
        dest,_,_=snapshot(request,t.publisher.KEY.fullmatch(key)["page"])
    require(dest[0]==doc,'wrong destination')
    _,_,packet=t.prepare(key,text,dest,any_page=True)
    packet['nonce']=secrets.token_hex(12)
    t.notify(dict(packet,mode='offer'))
    print('Waiting for preview approval.',flush=True)
    for _ in range(60):
        time.sleep(2)
        if any(d==doc and k>key for k,d in t.publisher.ready(root)):
            return
        action=event('approve combined',packet['nonce'],'add|replace')
        if action:
            try:
                with t.bridge() as request:
                    result=process(request,root,dest,key,text,action)
                result['nonce']=packet['nonce']
                t.notify(result)
                if action=='replace':
                    authorize_removal(root,key,result)
            except Exception:
                t.notify(dict(packet,mode='failed',action=action))
                raise
            print('Verified approved reply and sent insertion request.',flush=True)
            return
    raise TimeoutError('no preview approval')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--watch',action='store_true')
    args=parser.parse_args()
    with t.bridge() as request:
        dest,archive,page=snapshot(request)
    doc,ids=dest
    if not args.watch:
        print('Verified disposable destination with',len(ids),'pages.')
        return
    existing={p.stem for p in t.ROOT.glob('ib-*.json')}
    seen=set(t.publisher.ready(t.ROOT))
    print('Watching new replies in the disposable notebook.',flush=True)
    while True:
        for key,d in sorted(set(t.publisher.ready(t.ROOT))-seen):
            seen.add((key,d))
            if key in existing or d!=doc:
                continue
            try:
                handle(t.ROOT,doc,key)
            except Exception as exc:
                print('Combined reply stopped:',type(exc).__name__,str(exc)[:80] if isinstance(exc,ValueError) else '',flush=True)
        time.sleep(2)


if __name__=='__main__':
    main()
