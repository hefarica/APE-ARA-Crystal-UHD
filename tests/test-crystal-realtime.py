import unittest,json,copy
from pathlib import Path
from crystal_realtime import evaluate
m=json.loads((Path(__file__).parent/'APE-Fusion-Premium-OTT-API.json').read_bytes())
idx=m['_meta']['ott_navigator_api']['runtime_contract']['profile_index']
def obs():
 return {'buffer_ms':18000,'available_ram_mib':700,'source_width':854,'source_height':480,'source_bitrate_mbps':1.8,'transfer_bytes':1000000,'transfer_ms':1000,'thermal_status':0,'sample_age_ms':0,'local_protection':False,'source_error':False,'hdr':False,'protected':False,'hardware_decoder_observed':True,'ready':True,'playing':True,'frames_delta':50,'dropped_delta':0}
class Tests(unittest.TestCase):
 def test_profiles_and_real_policy_effect(self):
  for pid in idx:
   r,_=evaluate(idx,pid,obs(),None,1,5)
   self.assertEqual(r['profile_id'],pid);self.assertTrue(r['allow_spatial_pilot']);self.assertTrue(r['no_reencode'])
  changed=copy.deepcopy(idx);changed['P5']['crystal_realtime_policy']['bands'][1]['denoise']=.18
  a,_=evaluate(idx,'P5',obs(),None,1,5);b,_=evaluate(changed,'P5',obs(),None,1,5)
  self.assertNotEqual(a['policy_sha256'],b['policy_sha256']);self.assertEqual(b['filters']['denoise'],.18)
 def test_falling_buffer(self):
  a=obs();a['buffer_ms']=5000
  r,_=evaluate(idx,'P1',a,{'measurement':{'buffer_ms':6000,'monotonic':1}},2,5)
  self.assertEqual(r['time_to_empty_s'],5);self.assertTrue(r['protect'])
 def test_unknowns_are_not_invented(self):
  r,_=evaluate(idx,None,{},None,1,10)
  self.assertTrue(r['protect']);self.assertIsNone(r['delivered_mbps']);self.assertIsNone(r['buffer_target_s']);self.assertFalse(r['allow_spatial_pilot'])
 def test_stale_and_protected(self):
  for k,v in [('sample_age_ms',3000),('protected',True),('hdr',True),('available_ram_mib',100),('dropped_delta',4)]:
   a=obs();a[k]=v;r,_=evaluate(idx,'P5',a,None,1,6);self.assertTrue(r['protect']);self.assertEqual(r['filters']['sharpen'],0)
if __name__=='__main__':unittest.main(verbosity=2)
