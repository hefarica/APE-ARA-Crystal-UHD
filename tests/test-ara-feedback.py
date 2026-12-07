import unittest,tempfile,json
from pathlib import Path
from ara_feedback import Feedback
I=json.loads((Path(__file__).parent/'APE-Fusion-Premium-OTT-API.json').read_bytes())['_meta']['ott_navigator_api']['runtime_contract']['profile_index']
def sample(seq=1,phase='native',**o):
 s=dict(playing=True,ready=True,buffer_ms=18000,available_ram_mib=700,thermal_status=0,frames_delta=60,dropped_delta=0,hardware_decoder_observed=True,hdr=False,protected=False,local_protection=False,source_error=False,sample_age_ms=0,source_width=854,source_height=480,display_height=2160,fixture=True)
 s.update(o)
 return {'session_id':'00000000-0000-4000-8000-000000000001','seq':seq,'phase':phase,'profile_id':'P5.5','observations':s,'ack':None}
class Tests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.now=0;self.path=Path(self.tmp.name)/'s.json';self.g=Feedback(I,self.path,lambda:self.now)
 def test_pilot_ack_and_risk(self):
  for seq in range(1,5):
   self.now+=1;q=self.g.ingest(sample(seq))
  self.assertEqual(q['action'],'pilot_spatial')
  a=sample(5,'trial',buffer_ms=1000);a['ack']={'seq':4,'action':'pilot_spatial','result':'pending'}
  self.assertEqual(self.g.ingest(a)['action'],'reduce_shader')
  a=sample(6,'bypass');a['ack']={'seq':5,'action':'reduce_shader','result':'applied'}
  self.assertEqual(self.g.ingest(a)['action'],'hold_bypass')
  self.assertEqual(self.g.summary()['counts']['acks_applied'],1)
 def test_reject_sensitive_unknown_and_stale(self):
  self.g.ingest(sample())
  with self.assertRaises(RuntimeError):self.g.ingest(sample())
  with self.assertRaises(ValueError):self.g.ingest(sample(2,url='secret'))
  with self.assertRaises(ValueError):self.g.ingest(sample(2,fixture=False))
 def test_bad_ack(self):
  self.g.ingest(sample())
  a=sample(2);a['ack']={'seq':1,'action':'pilot_spatial','result':'applied'}
  with self.assertRaises(ValueError):self.g.ingest(a)
 def test_fixture_separate_persistence(self):
  self.g.ingest(sample())
  a=sample(2,'ended');self.g.ingest(a)
  self.assertEqual(self.g.summary()['counts']['live_samples'],0)
  h=Feedback(I,self.path,lambda:self.now)
  self.assertEqual(h.summary()['counts']['fixture_samples'],2)
  self.assertEqual(h.summary()['active_sessions'],0)
 def test_unknown_risk(self):
  for seq in range(1,6):q=self.g.ingest(sample(seq,hardware_decoder_observed=False))
  self.assertEqual(q['action'],'hold_native')
 def test_failed_directive_adapts_without_loop(self):
  for n in range(1,5):q=self.g.ingest(sample(n))
  self.assertEqual(q['action'],'pilot_spatial')
  a=sample(5,'trial');a['ack']={'seq':4,'action':'pilot_spatial','result':'rejected'}
  self.assertEqual(self.g.ingest(a)['action'],'reduce_shader')
  a=sample(6,'trial');a['ack']={'seq':5,'action':'reduce_shader','result':'rejected'}
  self.assertEqual(self.g.ingest(a)['action'],'hold_bypass')
  a=sample(7,'bypass');a['ack']={'seq':6,'action':'hold_bypass','result':'adapted'}
  self.assertEqual(self.g.ingest(a)['action'],'hold_bypass')
  self.assertEqual(self.g.summary()['counts']['fallbacks'],2)
  self.assertEqual(self.g.summary()['counts']['acks_adapted'],1)
 def test_all_profiles(self):
  for pid in I:
   g=Feedback(I,self.path,lambda:self.now)
   a=sample();a['profile_id']=pid;q=g.ingest(a)
   self.assertFalse(q['reencode']);self.assertTrue(q['source_locked'])
if __name__=='__main__':unittest.main(verbosity=2)
