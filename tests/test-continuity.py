import json, unittest, time, hashlib
from pathlib import Path
from runtime import Runtime
from continuity import signals,decision,resume_gate,buffer_plan
M=Path(__file__).parent
DOC=json.loads((M/'APE-Fusion-Premium-OTT-API.json').read_bytes())
I=DOC['_meta']['ott_navigator_api']
IDX=I['runtime_contract']['profile_index']
def sample(pid,seq=1,gen=1,rate=32,bitrate=10,b=20,**sig):
 return {'session_id':'00000000-0000-4000-8000-000000000002','profile_id':pid,'generation':gen,'seq':seq,'download_bytes':int(rate*125000),'download_ms':1000,'source_bitrate_mbps':bitrate,'buffer_s':b,'render_p95_ms':3,'presented_fps':50,'signals':sig}
class ContinuityTests(unittest.TestCase):
 def setUp(self):self.now=0;self.g=Runtime(IDX,I['live_governor'],lambda:self.now)
 def call(self,*a,**kw):
  self.now+=.25
  return self.g.ingest(sample(*a,**kw))['continuity']
 def test_each_profile(self):
  for p in IDX:
   g=Runtime(IDX,I['live_governor'],lambda:self.now)
   q=g.ingest(sample(p,rate=0,b=4,network_connected=False,available_ram_mib=500))['continuity']
   self.assertEqual(q['state'],'NETWORK_DOWN')
   self.assertEqual(q['retry_action'],'wait_for_network_callback')
   self.assertTrue(q['native_source_lock'])
   self.assertEqual(q['max_provider_sessions'],1)
 def test_early_warning(self):
  for p in IDX:
   g=Runtime(IDX,I['live_governor'],lambda:self.now)
   self.now+=.25
   g.ingest(sample(p,b=12,rate=30))
   self.now+=.25
   q=g.ingest(sample(p,2,b=11.8,rate=4,request_failed=True))['continuity']
   self.assertIn(q['state'],('PRE_FREEZE','CRITICAL'))
   self.assertTrue(q['pause_optional_prefetch'])
   self.assertEqual(q['retry_delay_ms'],250)
   self.assertTrue(q['retain_playable_data'])
 def test_authorization_and_rate_limit(self):
  for seq,status,action in [(1,401,'do_not_retry'),(2,403,'do_not_retry'),(3,407,'do_not_retry'),(4,404,'do_not_retry'),(5,429,'respect_retry_after')]:
   q=self.call('P1',seq,http_status=status,request_failed=True,retry_after_ms=6000 if status==429 else 0)
   self.assertEqual(q['retry_action'],action)
   if status==429:self.assertEqual(q['retry_delay_ms'],6000)
 def test_bounded_retry(self):
  for seq in range(1,8):
   q=self.call('P1',seq,request_failed=True,retry_attempt=seq-1)
   self.assertTrue(q['protection_active'])
   if seq<=5:self.assertEqual(q['retry_delay_ms'],250*2**(seq-1))
   else:self.assertIsNone(q['retry_delay_ms'])
 def test_memory(self):
  q=self.call('P1',available_ram_mib=220,buffered_bytes=0,bitrate=40,b=2)
  self.assertLessEqual(q['payload_budget_mib'],8.401)
  self.assertLess(q['buffer_target_s'],2)
  q=self.call('P1',2,available_ram_mib=150,buffered_bytes=16*1048576)
  self.assertTrue(q['memory_pressure']);self.assertTrue(q['retain_playable_data'])
  self.assertEqual(q['payload_budget_mib'],16)
 def test_device_capability_and_hysteresis(self):
  sig=dict(source_width=3840,source_height=2160,device_max_width=3840,device_max_height=2160,source_fps=50,display_hz=60,decoder_verified=True,effects_verified=True,available_ram_mib=800)
  for n in (1,2,3):q=self.call('P1',n,b=30,**sig)
  self.assertFalse(q['defer_optional_effects']);self.assertTrue(q['device_fit_verified'])
  q=self.call('P1',4,b=30,**(sig|{'device_max_width':1920}))
  self.assertTrue(q['defer_optional_effects'])
 def test_stale_and_generation(self):
  q=self.call('P0',sample_age_ms=3000)
  self.assertEqual(q['state'],'STALE_TELEMETRY')
  with self.assertRaises(RuntimeError):self.call('P0',1)
  q=self.call('P1',1,2)
  self.assertIsNone(q['buffer_slope_s_per_s'])
 def test_invalid_signals(self):
  for sig in ({'loss_pct':101},{'available_ram_mib':float('nan')},{'decoder_verified':1},{'unknown':True},{'last_presented_end_us':1.5}):
   with self.assertRaises(ValueError):signals(sig)
 def test_resume_gate(self):
  s={'cursor_verified':True,'same_timeline_epoch':True,'last_presented_end_us':10000,'candidate_start_us':10000}
  self.assertEqual(resume_gate(s),'CONTIGUOUS_CANDIDATE')
  self.assertEqual(resume_gate(s|{'candidate_start_us':9000}),'SUPPRESS_ALREADY_PRESENTED_FRAMES')
  self.assertEqual(resume_gate(s|{'candidate_start_us':11000}),'GAP_DETECTED_NO_SEAMLESS_CLAIM')
  self.assertEqual(resume_gate(s|{'same_timeline_epoch':False}),'UNVERIFIED_TIMELINE')
 def test_preserved_profiles(self):
  a=json.loads((M/'APE-Fusion-Premium-OTT-API.json.original').read_bytes())
  self.assertEqual(a['profiles'],DOC['profiles'])
  self.assertEqual(len(IDX),12)
  for name,p in IDX.items():
   self.assertTrue(p['continuity_policy']['source_profile_locked'])
   self.assertFalse(p['runtime_verified'])
if __name__=='__main__':unittest.main(verbosity=2)
