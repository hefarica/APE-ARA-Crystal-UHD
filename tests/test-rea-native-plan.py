import unittest,json,tempfile,hashlib
from pathlib import Path
from rea_native_plan import evaluate_rea,classify,TIERS,RECIPES
from ara_feedback import Feedback
BASE=Path(__file__).parent
M=BASE/'APE-Fusion-Premium-OTT-API.json'
I=json.loads(M.read_bytes())['_meta']['ott_navigator_api']['runtime_contract']['profile_index']
def sample(**kw):
 o={'fixture':False,'sample_age_ms':0,'source_width':1280,'source_height':720,'source_fps':50,'source_bitrate_mbps':13.7,'display_width':3840,'display_height':2160,'display_hz':50,'available_ram_mib':600,'buffer_ms':8000,'thermal_status':0}
 o.update(kw);return o
def plan(**kw):return evaluate_rea(None,sample(**kw),{'protect':False})
class Tests(unittest.TestCase):
 def test_catalog_ten_distinct_tiers(self):
  self.assertEqual(len(TIERS),10)
  self.assertEqual(classify(7680,4320),['T0','T1'])
  self.assertEqual(classify(5760,3240),['T1.5_6K'])
  self.assertEqual(classify(3840,2160),['T2','T3'])
  self.assertEqual(classify(1920,1080),['T5','T6'])
  self.assertEqual(classify(2560,1440),['T4'])
  self.assertEqual(classify(1280,720),['T7'])
 def test_unknown_does_not_infer_profile(self):
  q=evaluate_rea(None,{'sample_age_ms':0,'display_hz':50}, {})
  self.assertIsNone(q['profile_id']);self.assertEqual(q['source_tier_candidates'],[])
  self.assertIsNone(q['selected_tier']);self.assertIsNone(q['content_recipe'])
  self.assertEqual(q['source_observation']['evidence'],'stale_or_missing')
 def test_stale_input_cannot_authorize(self):
  q=plan(sample_age_ms=2100)
  self.assertIsNone(q['source_observation']['dimensions_px'])
  self.assertIsNone(q['presentation_observation']['refresh_hz'])
  self.assertTrue(q['budget']['protection'])
 def test_exact_multiple_and_velocity(self):
  q=plan()
  self.assertEqual(q['presentation_observation']['cadence_relation'],'integer_multiple')
  self.assertTrue(q['temporal']['velocity_50_compatible'])
  self.assertFalse(q['temporal']['scan_verified'])
  self.assertFalse(q['temporal']['interpolation'])
 def test_25fps50hz(self):
  q=plan(source_fps=25)
  self.assertEqual(q['presentation_observation']['cadence_relation'],'integer_multiple')
  self.assertEqual(q['budget']['optional_frame_budget_ms'],32)
  self.assertFalse(q['temporal']['force_cfr'])
 def test_50fps60hz_not_matching(self):
  self.assertEqual(plan(display_hz=59.94)['presentation_observation']['cadence_relation'],'noninteger')
 def test_8k_preserved(self):
  q=plan(source_width=7680,source_height=4320)
  self.assertEqual(q['spatial']['reference_intent'],'source_preserve')
  self.assertIsNone(q['spatial']['intermediate_px'])
  self.assertTrue(q['spatial']['no_source_downscale'])
  self.assertTrue(q['source_locked'])
 def test_2160p_clean_preserved(self):
  self.assertEqual(plan(source_width=3840,source_height=2160)['spatial']['reference_intent'],'source_preserve')
 def test_ram_and_thermal(self):
  self.assertTrue(plan(available_ram_mib=287)['budget']['protection'])
  self.assertTrue(plan(thermal_status=3)['budget']['protection'])
 def test_budget_math(self):
  q=plan(source_fps=60)
  self.assertAlmostEqual(q['budget']['optional_frame_budget_ms'],13.3333)
  self.assertAlmostEqual(q['transport']['estimated_reference_buffer_mb']['AXN_D1'],13.7)
  self.assertEqual(q['transport']['additional_provider_connections'],0)
 def test_no_filters_live_even_fully_known(self):
  q=plan(hdr=False,protected=False,hardware_decoder_observed=True)
  self.assertEqual(q['spatial']['applied_filters'],[])
  self.assertFalse(q['native_ott_control']);self.assertTrue(q['no_reencode'])
  self.assertEqual(q['receipt']['status'],'observed_only')
 def test_no_hdr_invention(self):
  q=plan(hdr=None,protected=None)
  self.assertIsNone(q['source_observation']['hdr'])
  self.assertIsNone(q['source_observation']['protected'])
 def test_all_profiles_preserved(self):
  a=json.loads(M.read_bytes());b=json.loads(Path(str(M)+'.original').read_bytes())
  self.assertEqual(a['profiles'],b['profiles'])
  self.assertEqual(len(a['profiles']),12)
  self.assertEqual(a['_meta']['ott_navigator_api']['runtime_contract'],b['_meta']['ott_navigator_api']['runtime_contract'])
 def test_feedback_contract(self):
  with tempfile.TemporaryDirectory() as td:
   f=Feedback(I,Path(td)/'state.json')
   obj={'session_id':'00000000-0000-4000-8000-000000000001','seq':1,'phase':'native','profile_id':None,'observations':sample(),'ack':None}
   r=f.ingest(obj)
   self.assertEqual(r['action'],'hold_native')
   self.assertFalse(r['native_ott_control'])
   self.assertEqual(r['effective_policy']['rea_plan']['source_tier_candidates'],['T7'])
   self.assertEqual(r['effective_policy']['rea_plan']['spatial']['applied_filters'],[])
   self.assertLess(len(json.dumps(r)),32768)
   obj['seq']=2;obj['ack']={'seq':1,'action':'hold_native','result':'observed'}
   self.assertEqual(f.ingest(obj)['action'],'hold_native')
   self.assertEqual(f.summary()['counts']['acks_observed'],1)
if __name__=='__main__':unittest.main(verbosity=2)
