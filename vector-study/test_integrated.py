from reconstruct import preserved
import json
import io
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile
import integrated_trial as it
import native_trial as t


class Integration(unittest.TestCase):
    @patch('integrated_trial.t.subprocess.run')
    def test_journal_events(self,run):
        token='a'*24
        run.return_value.returncode=0
        for label,function,value,pattern in (
                ('approve combined','ibApproveCombined','replace','add|replace'),
                ('approve combined','ibApproveCombined','add','add|replace'),
                ('replacement ready','ibCombinedStep',str(uuid4()),'[a-f0-9-]{36}')):
            line=(f'08:13:34.522 \x1b[02;32mqml  InkBridge {label} {token} {value}'
                  f'\x1b[0;37m ({function} qrc:/qml/device/view/main/MainView.qml:927)\x1b[0m\n').encode()
            run.return_value.stdout=line
            self.assertEqual(it.event(label,token,pattern),value)
            self.assertIsNone(it.event(label,'b'*24,pattern))
            for bad in (line+line,line.replace(value.encode(),value.encode()+b'extra'),
                        line.replace(function.encode(),b'unexpected')):
                run.return_value.stdout=bad
                self.assertIsNone(it.event(label,token,pattern))

    def test_roundtrip(self):
        for index in range(5):
            with self.subTest(index=index):
                self.roundtrip(index)

    @patch('integrated_trial.time.sleep')
    def roundtrip(self,index,sleep):
        doc=str(uuid4())
        ids=[str(uuid4()) for _ in range(5)]
        key=f'ib-1234567890123-d{doc}-p{ids[index]}-P-50_200_1280_300'
        page=t.single_page(t.build('A question'))
        arc=io.BytesIO()
        rows=[dict(id=v,idx=dict(value=str(i)),template=dict(value='Blank')) for i,v in enumerate(ids)]
        content=dict(pageTags=[],coverPageNumber=-1,fileType='notebook',orientation='portrait',customZoomScale=1,customZoomCenterX=0,
                     customZoomCenterY=936,customZoomPageWidth=1404,customZoomPageHeight=1872,
                     cPages=dict(pages=rows,uuids=[dict(second=1),dict(second=2)]))
        with ZipFile(arc,'w') as z:
            z.writestr(doc+'.content',json.dumps(content))
            z.writestr(doc+'/'+ids[index]+'.rm',page)
        for mode in ('ok','replace','changed','bad_import','ambiguous'):
            stage=[]
            source=str(uuid4())
            def request(path,payload=None):
                if payload:
                    stage.append(payload)
                    return
                if path=='/documents/':
                    items=[dict(ID=doc,VisibleName=t.TARGET,fileType='notebook')]
                    if mode=='ambiguous':items*=2
                    if stage:items.append(dict(ID=source,VisibleName=stage[0][0],fileType='notebook'))
                    return json.dumps(items)
                if source in path:return t.build('wrong') if mode=='bad_import' else stage[0][1]
                if mode=='changed' and stage:
                    changed=io.BytesIO()
                    with ZipFile(changed,'w') as z:
                        z.writestr(doc+'.content',json.dumps(content))
                        z.writestr(doc+'/'+ids[index]+'.rm',page+b'new')
                    return changed.getvalue()
                return arc.getvalue()
            with TemporaryDirectory() as tmp:
                root=Path(tmp)
                (root/'documents'/doc).mkdir(parents=True)
                def run():return it.process(request,root,(doc,ids),key,b'**42**','replace' if mode=='replace' else 'add')
                if mode in ('ok','replace'):
                    packet=run()
                    self.assertEqual(packet['source'],source)
                    self.assertTrue(preserved(page,t.single_page(stage[0][1])))
                    if mode=='replace':
                        claim=it.claim_path(root,doc,key)
                        inserted=str(uuid4())
                        rows.append(dict(id=inserted,idx=dict(value=str(index)+'a'),template=dict(value='Blank')))
                        def check(original=page,merged=t.single_page(stage[0][1])):
                            out=io.BytesIO()
                            with ZipFile(out,'w') as z:
                                z.writestr(doc+'.content',json.dumps(content))
                                z.writestr(doc+'/'+ids[index]+'.rm',original)
                                z.writestr(doc+'/'+inserted+'.rm',merged)
                            return it.verify(lambda path:request(path) if path=='/documents/' else out.getvalue(),
                                             claim,packet,inserted)
                        with self.assertRaises(ValueError):check(original=b'changed')
                        with self.assertRaises(ValueError):check(merged=b'changed')
                        backup=claim/it.BACKUP
                        backup.write_bytes(b'changed')
                        with self.assertRaises(ValueError):check()
                        backup.write_bytes(arc.getvalue())
                        rows[-1]['idx']['value']='-1'
                        with self.assertRaises(ValueError):check()
                        rows[-1]['idx']['value']=str(index)+'a'
                        content['coverPageNumber']=index
                        with self.assertRaises(ValueError):check()
                        content['coverPageNumber']=-1
                        self.assertEqual(check()['mode'],'verified')
                        with self.assertRaises(FileExistsError):check()
                        rows.pop()
                else:
                    with self.assertRaises(ValueError):run()
                with self.assertRaises((ValueError,FileExistsError)):run()
                self.assertEqual(len(stage),int(mode!='ambiguous'))

if __name__=='__main__':unittest.main()
