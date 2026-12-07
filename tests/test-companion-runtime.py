import unittest,json,tempfile
from pathlib import Path
from ara_feedback import Feedback
from crystal_realtime import evaluate
I=json.loads((Path(__file__).parent/'APE-Fusion-Premium-OTT-API.json').read_bytes())['_meta']['ott_navigator_api']['runtime_contract']['profile_index']
class Tests(unittest.TestCase):
 def test_unknown_profile(self):
  q,_=evaluate(I,None,{'playing':True,'display_hz':59.94006,'available_ram_mib':500},None,1,0)
  self.assertIsNone(q['profile_id']);self.assertFalse(q['profile_assigned'])
  self.assertIsNone(q['candidate_max_height']);self.assertFalse(q['allow_spatial_pilot'])
  self.assertIsNone(q['buffer_target_s']);self.assertIsNone(q['delivered_mbps'])
  self.assertEqual(q['frame_pacing']['cadence'],'UNKNOWN')
 def test_actual_companion_never_commands_shader(self):
  with tempfile.TemporaryDirectory() as tmp:
   f=Feedback(I,Path(tmp)/'summary.json')
   for pid in I:
    for seq in range(1,7):
     obj={'session_id':'00000000-0000-4000-8000-000000000001','seq':seq,'phase':'native','profile_id':pid,'observations':{'fixture':False,'sample_age_ms':0,'playing':True,'ready':True,'source_width':854,'source_height':480,'display_height':2160,'buffer_ms':50000,'available_ram_mib':2000,'thermal_status':0,'frames_delta':50,'dropped_delta':0,'hardware_decoder_observed':True,'hdr':False,'protected':False,'local_protection':False,'source_error':False},'ack':None}
     if seq>1:obj['ack']={'seq':seq-1,'action':'hold_native','result':'observed'}
     q=f.ingest(obj)
     self.assertEqual(q['action'],'hold_native');self.assertFalse(q['native_ott_control'])
     self.assertIsNone(q['max_processing_height']);self.assertFalse(q['effective_policy']['allow_spatial_pilot'])
     self.assertEqual(q['effective_policy']['control_scope'],'ott_companion_observation')
     self.assertEqual(sum(q['effective_policy']['filters'].values()),0)
    f.states.clear()
 def test_compressed_budget_distinct_from_texture(self):
  q,_=evaluate(I,'P5',{'available_ram_mib':1000,'source_bitrate_mbps':100},None,1,0)
  self.assertAlmostEqual(q['buffer_target_s'],96*1048576*8/100e6)
if __name__=='__main__':unittest.main(verbosity=2)
