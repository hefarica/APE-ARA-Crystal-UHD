"""Regression tests: ADB recognition never enables OTA or bypasses verified-artifact integration."""
import copy,json,pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"server"))
from aure_core import policy,plan
from aure_api import API
P=json.loads((ROOT/"config/APE-System-Policy.json").read_bytes())
M={"commit":"a"*40,"content_id":"b"*64,"policy":P}
L=P["local_adb_candidate"]["target"]
OK={k:True for k in P["packages"]}
def installed(t):
    return {"state":"installed","version_code":t["version_code"],"sha256":t["sha256"],"signer_sha256":t["signer_sha256"],"splits":0}
def inv(t=L):
    q={"schema":"ape.aure.inventory/1","device_id":"a"*32,"sdk":34,"abis":["armeabi-v7a"],"players":["ott"],"packages":{k:installed(t) for k,t in P["packages"].items()},"include_preview":True}
    q["packages"]["unified"]=installed(t)
    return q
def row(q,available=OK,m=M):
    r=plan(m,q,available)
    return next(x for x in r["packages"] if x["id"]=="unified"),r
class LocalADB(unittest.TestCase):
    def test_exact_only(self):
        x,r=row(inv())
        self.assertEqual(x["action"],"NOOP_LOCAL_ADB")
        self.assertEqual(x["desired"],L)
        self.assertTrue(r["local_adb_exact_match"])
        self.assertFalse(r["integrated_apk_verified"])
        self.assertFalse(r["integrated_candidate_selected"])
        self.assertEqual({v["id"]:v["action"] for v in r["packages"] if v["id"]!="unified"},{"osd":"NOOP","aure":"NOOP","omega":"NOOP"})
    def test_no_artifact_gate_bypass(self):
        x,r=row(inv(),{})
        self.assertEqual(x["action"],"NOOP_LOCAL_ADB")
        self.assertFalse(r["integrated_apk_verified"])
        self.assertTrue(r["local_adb_is_device_report_not_vps_artifact_attestation"])
    def test_wrong_hash_not_accepted(self):
        q=inv();q["packages"]["unified"]["sha256"]="1"*64
        self.assertEqual(row(q)[0]["action"],"BLOCKED_NEWER")
    def test_wrong_signer_blocked(self):
        q=inv();q["packages"]["unified"]["signer_sha256"]="1"*64
        self.assertEqual(row(q)[0]["action"],"BLOCKED_SIGNER")
    def test_split_not_accepted(self):
        q=inv();q["packages"]["unified"]["splits"]=1
        self.assertFalse(row(q)[1]["local_adb_exact_match"])
    def test_sdk_and_abi(self):
        q=inv();q["sdk"]=23;self.assertFalse(row(q)[1]["local_adb_exact_match"])
        q=inv();q["abis"]=["riscv64"];self.assertFalse(row(q)[1]["local_adb_exact_match"])
    def test_unknown_future_blocked(self):
        q=inv();q["packages"]["unified"]["version_code"]+=1
        self.assertEqual(row(q)[0]["action"],"BLOCKED_NEWER")
    def test_missing_gets_only_stable(self):
        q=inv();q["packages"]["unified"]={"state":"missing"}
        x,r=row(q)
        self.assertEqual(x["action"],"INSTALL")
        self.assertEqual(x["desired"],P["packages"]["unified"])
        self.assertFalse(r["local_adb_exact_match"])
    def test_original_preview_gate_preserved(self):
        q=inv(P["integration_candidate"]["target"])
        self.assertFalse(row(q)[1]["integrated_apk_verified"])
        x,r=row(q,dict(OK,unified_candidate=True))
        self.assertTrue(r["integrated_apk_verified"])
        self.assertFalse(r["local_adb_exact_match"])
        self.assertEqual(x["action"],"NOOP")
    def test_unsafe_publication_and_signer_rejected(self):
        for field,value in (("publication","pinned"),("signer_sha256","1"*64),("version_code",689),("sha256","bad"),("package","com.other")):
            p=copy.deepcopy(P);p["local_adb_candidate"]["target"][field]=value
            with self.assertRaises(ValueError):policy(p)
    def test_no_queue_for_exact_match(self):
        # The API settles NOOP_LOCAL_ADB without invoking deployment; delivery
        # continues to use only policy.packages, not recognition-only targets.
        source=(ROOT/"server/aure_api.py").read_text()
        self.assertIn('"NOOP","NOOP_LOCAL_ADB","OPT_IN_PREVIEW"',source)
        self.assertIn('a=m["policy"]["packages"][p[1]]',source)
if __name__=="__main__":unittest.main(verbosity=2)
