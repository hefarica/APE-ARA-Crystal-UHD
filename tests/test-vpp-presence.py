from pathlib import Path
import json, sys, unittest, tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
from ara_feedback import validate, Feedback

class VppProbe(unittest.TestCase):
 def setUp(self):
  self.report={"session_id":"87503689-070b-4026-b94f-ec68ef9657d4","seq":1,"phase":"native","profile_id":None,"ack":None,"observations":{"fixture":False}}
  self.caps={"vpp_global_mask":16,"vpp_system_mask":0,"vpp_secure_mask":0,"vpp_uncertain_mask":32,"vpp_secure_permission":False}
 def test_old_client_unchanged(self):
  validate(self.report,{})
 def test_valid_full_report(self):
  self.report["observations"].update(self.caps)
  self.assertEqual(16,validate(self.report,{})[4]["vpp_global_mask"])
 def test_rejects_partial(self):
  self.report["observations"]["vpp_global_mask"]=0
  with self.assertRaises(ValueError):validate(self.report,{})
 def test_bad_types_ranges_and_fixture(self):
  for k,v in [("vpp_system_mask",True),("vpp_system_mask",1.5),("vpp_system_mask",8192),("vpp_secure_permission",0),("fixture",True)]:
   self.report["observations"]={"fixture":False,**self.caps,k:v}
   with self.assertRaises(ValueError):validate(self.report,{})
 def test_decoded_presence_is_not_effect(self):
  self.report["observations"].update(self.caps)
  with tempfile.TemporaryDirectory() as t:
   index=json.loads((Path(__file__).resolve().parents[1]/"server/APE-Fusion-Premium-OTT-API.json").read_bytes())["_meta"]["ott_navigator_api"]["runtime_contract"]["profile_index"]
   f=Feedback(index,Path(t)/"out.json")
   resp=f.ingest(self.report)
   self.assertEqual("hold_native",resp["action"])
   self.assertFalse(resp["effective_policy"]["vpp_presence"]["effect_verified"])
   self.assertEqual(["pq_sharpness_enable"],resp["effective_policy"]["vpp_presence"]["namespaces"]["global"])
   self.assertEqual(0,f.counts["acks_applied"])

if __name__=="__main__":unittest.main()
