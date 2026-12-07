import unittest,json,itertools
from pathlib import Path
from frame_pacing import evaluate
from crystal_realtime import evaluate as runtime
from ara_feedback import validate
I=json.loads((Path(__file__).parent/'APE-Fusion-Premium-OTT-API.json').read_bytes())['_meta']['ott_navigator_api']['runtime_contract']['profile_index']
P=I['P1']['frame_pacing_policy']
class Tests(unittest.TestCase):
 def test_exact_and_fractional(self):
  for fps,hz in [(25,50),(50,100),(30,60),(60,120),(29.97003,59.94006),(23.976,119.88),(120,120)]:
   self.assertEqual(evaluate(P,{'source_fps':fps,'display_hz':hz})['cadence'],'INTEGER_MULTIPLE')
  for fps,hz in [(50,59.94006),(30,59.94006),(24,60)]:
   r=evaluate(P,{'source_fps':fps,'display_hz':hz})
   self.assertEqual(r['cadence'],'NONINTEGER_CADENCE');self.assertTrue(r['request_seamless_match']);self.assertFalse(r['restart_for_display_mismatch'])
 def test_evidence(self):
  self.assertEqual(evaluate(P,{})['cadence'],'UNKNOWN')
  r=evaluate(P,{'source_fps':50,'display_hz':50,'frames_delta':49,'dropped_delta':1,'schedule_samples':120,'schedule_error_p95_ms':10,'pts_median_fps':50})
  self.assertTrue(r['decoder_pressure']);self.assertTrue(r['protect_optional_effects']);self.assertTrue(r['schedule_irregularity'])
  self.assertFalse(r['physical_presentation_verified'])
  r=evaluate(P,{'source_fps':50,'display_hz':50,'schedule_samples':2,'schedule_error_p95_ms':15,'pts_median_fps':50})
  self.assertFalse(r['schedule_irregularity']);self.assertIsNone(r['schedule_error_p95_ms'])
 def test_every_profile(self):
  for pid in I:
   r,_=runtime(I,pid,{'source_fps':50,'display_hz':59.94006},None,1,0)
   q=r['frame_pacing'];self.assertTrue(q['source_locked']);self.assertFalse(q['force_mode_switch_during_playback'])
   self.assertFalse(q['interpolation'])
 def test_matrix(self):
  n=0
  for pid,fps,hz,frames,drops,samples,err in itertools.product(I,(23.976,24,25,29.97,30,50,59.94,60,120),(23.976,24,25,29.97,30,50,59.94,60,100,120),(0,50),(0,1,5),(0,20,120),(0,3,15,40)):
   q=evaluate(I[pid]['frame_pacing_policy'],{'source_fps':fps,'display_hz':hz,'frames_delta':frames,'dropped_delta':drops,'schedule_samples':samples,'schedule_error_p95_ms':err,'pts_median_fps':fps})
   assert q['source_locked'] and q['no_reencode'] and not q['restart_for_display_mismatch'] and not q['force_mode_switch_during_playback']
   n+=1
  print('Synthetic cadence combinations:',n,flush=True)
if __name__=='__main__':unittest.main(verbosity=2)
