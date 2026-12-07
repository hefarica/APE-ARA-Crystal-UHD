import unittest,json,tempfile
from pathlib import Path
from scot_observation import summarize
from ara_feedback import Feedback
I=json.loads((Path(__file__).parent/'APE-Fusion-Premium-OTT-API.json').read_bytes())['_meta']['ott_navigator_api']['runtime_contract']['profile_index']
class Tests(unittest.TestCase):
 def test_none(self):self.assertEqual(summarize({'sample_age_ms':0})['state'],'none')
 def test_stale(self):self.assertEqual(summarize({'sample_age_ms':0,'scot_state':2,'scot_age_ms':501})['state'],'stalled')
 def test_no_frame(self):self.assertEqual(summarize({'sample_age_ms':0,'scot_state':2,'scot_age_ms':0})['state'],'warming')
 def test_dark(self):
  q=summarize({'sample_age_ms':0,'scot_state':2,'scot_age_ms':10,'scot_frames':50,'scot_fps':50,'scot_dark_pct':99,'scot_luma_sd':1})
  self.assertEqual(q['state'],'dark_or_unavailable');self.assertFalse(q['protected_surface_access'])
 def test_active_and_budget(self):
  q=summarize({'sample_age_ms':0,'scot_state':2,'scot_age_ms':10,'scot_frames':50,'scot_fps':50,'scot_analysis_p95_ms':4})
  self.assertEqual(q['state'],'active');self.assertTrue(q['analysis_budget_met']);self.assertFalse(q['filter_actuation'])
 def test_reject_pixels(self):
  with tempfile.TemporaryDirectory() as p:
   f=Feedback(I,Path(p)/'s.json')
   x={'session_id':'00000000-0000-4000-8000-000000000001','seq':1,'phase':'native','profile_id':None,'observations':{'fixture':False,'sample_age_ms':0,'scot_state':2,'scot_frames':30,'scot_fps':30,'scot_age_ms':20,'scot_analysis_p95_ms':5},'ack':None}
   q=f.ingest(x);self.assertEqual(q['action'],'hold_native');self.assertEqual(q['effective_policy']['scot_observation']['state'],'active')
   x['seq']=2;x['observations']['pixels']='not allowed'
   with self.assertRaises(ValueError):f.ingest(x)
 def test_profiles_unchanged(self):
  p=Path(__file__).parent/'APE-Fusion-Premium-OTT-API.json'
  self.assertEqual(json.loads(p.read_bytes())['profiles'],json.loads(Path(str(p)+'.original').read_bytes())['profiles'])
if __name__=='__main__':unittest.main(verbosity=2)
