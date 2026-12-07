import unittest,json
from pathlib import Path
from crystal_realtime import classify_codec,evaluate
from ara_feedback import validate
idx=json.loads((Path(__file__).parent/'APE-Fusion-Premium-OTT-API.json').read_bytes())['_meta']['ott_navigator_api']['runtime_contract']['profile_index']
class Tests(unittest.TestCase):
 def test_all_12(self):
  for pid in idx:
   r,_=evaluate(idx,pid,{'source_codec':'hvc1.2.4.L153.B0'},None,0,0)
   p=r['codec_policy'];self.assertEqual(p['classification'],'hvc1_main10');self.assertEqual(p['preferred_order'][0],'hvc1_main10');self.assertFalse(p['change_active_source']);self.assertTrue(p['no_reencode'])
 def test_native_preserved(self):
  for value,expected in [('hvc1.1.6.L153.B0','hevc_other'),('hev1.2.4.H153.B0','hev1_main10'),('av01.0.08M.10','av1_10bit'),('avc1.640029','avc'),('dvh1.05.06','dolby_vision_preserve'),(None,'unknown')]:
   self.assertEqual(classify_codec(value),expected)
 def test_no_credentials_in_codec(self):
  x={'session_id':'00000000-0000-4000-8000-000000000001','seq':1,'phase':'native','profile_id':'P1','observations':{'source_codec':'https://not-allowed'},'ack':None}
  with self.assertRaises(ValueError):validate(x,idx)
if __name__=='__main__':unittest.main(verbosity=2)
