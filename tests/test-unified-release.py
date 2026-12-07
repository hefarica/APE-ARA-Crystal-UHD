import hashlib,json,pathlib,sys,tempfile,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'server'))
import release_bridge as r
class Dummy:
    def __init__(self,auth=""):self.headers={"Authorization":auth};self.code=None;self.body=None
    def reply(self,code,body):self.code=code;self.body=body
    def json(self,code,body):self.code=code;self.body=body
class Tests(unittest.TestCase):
    def test_private_manifest_and_backup_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)/'unified-release';root.mkdir()
            ticket="d"*43;token="a"*48
            (root/'delivery.ticket').write_text(ticket)
            v=root/'687-abcdefabcdef';v.mkdir()
            (root/'current').write_text(v.name)
            m={"schema":"ape.unified.release/1","package_name":r.PACKAGE,"signer_sha256":r.SIGNER,"version_code":687,"version_name":"3.13.0-unified-687"}
            for prefix,name in (("apk","APE Unified.apk"),("zip","APE Unified Software.zip")):
                b=b"fixture-"+prefix.encode();(v/name).write_bytes(b)
                m[prefix+"_bytes"]=len(b);m[prefix+"_sha256"]=hashlib.sha256(b).hexdigest()
            (v/'manifest.json').write_text(json.dumps(m))
            h=Dummy("Bearer "+token);self.assertTrue(r.handle(h,["unified-manifest"],tmp,token));self.assertEqual(h.body,m)
            h=Dummy();self.assertTrue(r.handle(h,["unified-manifest",ticket],tmp,token));self.assertEqual(h.code,200)
            h=Dummy("Bearer wrong");r.handle(h,["unified-manifest"],tmp,token);self.assertEqual(h.code,404)
            self.assertFalse(r.handle(h,["restore","token"],tmp,token))
            self.assertFalse(r.handle(h,["backup","token"],tmp,token))
            (v/'APE Unified.apk').write_bytes(b"changed-length")
            h=Dummy("Bearer "+token);r.handle(h,["unified-manifest"],tmp,token);self.assertEqual(h.code,503)
    def test_absent_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            h=Dummy("Bearer "+'a'*48);self.assertTrue(r.handle(h,["unified-manifest"],tmp,'a'*48));self.assertEqual(h.code,503)
if __name__=="__main__":unittest.main(verbosity=2)
