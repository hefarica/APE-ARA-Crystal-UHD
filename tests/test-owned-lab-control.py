import base64,hashlib,importlib.util,json,sys,types,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
# Unix-only maintenance tool; pure rendering tests do not use grp on Windows.
fake=sys.platform=="win32"
if fake:sys.modules["grp"]=types.ModuleType("grp")
try:
 spec=importlib.util.spec_from_file_location("owned_control",ROOT/"tools/lab/owned-control-nginx.py")
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
finally:
 if fake:sys.modules.pop("grp",None)
class OwnedControl(unittest.TestCase):
 def setUp(self):self.g={"expires":1796777595,"secret":"a"*64}
 def test_signed_scope(self):
  a=m.path_for(self.g,"control.otv");b=m.path_for(self.g,"marker.mp4")
  self.assertNotEqual(a.split("/")[-2],b.split("/")[-2])
  expected=base64.urlsafe_b64encode(hashlib.md5(b"1796777595|marker.mp4|"+b"a"*64).digest()).decode().rstrip("=")
  self.assertEqual(b.split("/")[-2],expected)
  self.assertNotEqual(b,m.path_for(dict(self.g,expires=self.g["expires"]+1),"marker.mp4"))
 def test_unknown_object_and_malformed_grant(self):
  with self.assertRaises(m.Gate):m.path_for(self.g,"../anything")
  with self.assertRaises(m.Gate):m.locations([{"expires":0,"secret":"x"}])
 def test_two_objects_and_closed_prefix(self):
  s=m.locations([self.g]).decode()
  self.assertEqual(s.count("alias "),2)
  self.assertIn("alias "+str(m.CLIP)+";",s);self.assertIn("alias "+str(m.INDEX)+";",s)
  self.assertEqual(s.count("limit_except GET"),2)
  self.assertEqual(s.count("secure_link_md5"),2)
  self.assertEqual(s.count('if ($secure_link = "0")'),2)
  self.assertEqual(s.count("access_log off"),4)
  self.assertIn("location ^~ "+m.PREFIX+"/",s)
  self.assertNotIn("proxy_pass",s);self.assertNotIn("autoindex on",s)
  self.assertIn("private, no-store",s)
 def test_receipt_not_actuation(self):
  q=json.loads((ROOT/"docs/ape-cycle04-receipt.json").read_bytes())
  self.assertTrue(all(q["vps"]["stage"]["checks"].values()))
  self.assertTrue(all(q["vps"]["https"]["checks"].values()))
  self.assertEqual(len(q["vps"]["stage"]["checks"]),19)
  self.assertEqual(len(q["vps"]["https"]["checks"]),18)
  self.assertTrue(q["vps"]["revocation"]["old_urls_404"])
  self.assertEqual([w["server"]["observations"]["scot_state"] for w in q["vod"]["windows"]],[6,6,6])
  self.assertFalse(q["scope"]["scot_owned_video_verified"])
  self.assertFalse(q["scope"]["content_marker_match_verified"])
  self.assertFalse(q["scope"]["live_filter_execution_verified"])
  self.assertEqual(q["cleanup"]["pc_port_listeners"],0)
  self.assertEqual(q["cleanup"]["otv_source_count"],0)
 def test_fixture_identity_and_ttl(self):
  q=json.loads((ROOT/"docs/ape-cycle04-receipt.json").read_bytes())
  self.assertEqual(m.EXPECTED_SHA,q["vps"]["https"]["clip_sha256"])
  self.assertEqual(m.EXPECTED_BYTES,q["vps"]["https"]["bytes"])
  self.assertEqual(m.TTL,900)
if __name__=="__main__":unittest.main(verbosity=2)
