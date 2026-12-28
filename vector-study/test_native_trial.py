import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import native_trial as t
from uuid import uuid4

class Trials(unittest.TestCase):
    def test_tombstones(self):
        ids=[str(uuid4()) for _ in range(3)]
        rows=[dict(id=v,idx=dict(value=i)) for v,i in zip(ids,['ba','bb','bb'])]
        rows[1]['deleted']={'value':1}
        def exported(count):
            buf=t.io.BytesIO()
            with t.ZipFile(buf,'w') as z:
                z.writestr('test.content',json.dumps(dict(fileType='notebook',pageCount=count,
                                                         cPages=dict(pages=rows))))
            return t.pages(buf.getvalue())
        self.assertEqual(exported(2),[ids[0],ids[2]])
        with self.assertRaises(ValueError):exported(3)
        rows[1]['deleted']['value']='1'
        with self.assertRaises(ValueError):exported(2)
        rows[1]['deleted']['value']=1
        rows[1]['id']=ids[2]
        with self.assertRaises(ValueError):exported(2)

    def setUp(self):
        self.dest=(str(uuid4()),[str(uuid4()) for _ in range(3)])
        d,ids=self.dest
        self.key=f"ib-1234567890123-d{d}-p{ids[2]}-P-1_2_30_40"
        self.ready=t.prepare(self.key,b"The answer is $x=2$.",self.dest)

    def test_formatted_units(self):
        text = "About **385,207 km\u00b2**, or 28%.\n\nVolume **3 m\u00b3**. $2*3$"
        with patch('native_trial.build', wraps=t.build) as build:
            title, data, packet = t.prepare(self.key,text.encode(),self.dest)
            self.assertEqual(build.call_args.args[0],text.replace('**',''))
            expected=t.hashlib.sha256(self.key.encode()+b'\0'+text.encode()).hexdigest()[:24]
            self.assertEqual(packet['token'],expected)
            self.assertEqual(len(t.pages(data)),1)

    def test_bad_input(self):
        for text in [b'',b'?',b'unknown #',b'a'*500]:
            if text==b'?':
                with self.assertRaises(ValueError): t.prepare(self.key,text,(self.dest[0],list(reversed(self.dest[1]))))
            else:
                with self.assertRaises(ValueError): t.prepare(self.key,text,self.dest)

    @patch('native_trial.time.sleep')
    def test_one_upload(self,sleep):
        uid=str(uuid4())
        for result in ('ok','timeout','changed','wrong'):
            uploads=[]
            def request(path,payload=None):
                if payload:
                    uploads.append(payload)
                    if result=='timeout': raise TimeoutError()
                elif path=='/documents/':
                    return json.dumps([dict(ID=uid,VisibleName=self.ready[0],fileType='notebook')] if uploads else [])
                else:
                    return self.ready[1] if result!='wrong' else t.build('wrong')
            with tempfile.TemporaryDirectory() as tmp, patch('native_trial.target',return_value=self.dest if result!='changed' else None):
                def run():return t.stage(request,self.dest,self.ready,Path(tmp)/'claim')
                if result=='ok':
                    self.assertEqual(run()['source'],uid)
                else:
                    with self.assertRaises((TimeoutError,ValueError)):run()
                with self.assertRaises((FileExistsError,ValueError)):run()
                self.assertEqual(len(uploads),int(result!='changed'))

if __name__=='__main__':unittest.main()
