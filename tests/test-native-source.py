import json,unittest,copy
from pathlib import Path
from native_source import plan,HEADER_POLICY,estimate
from importlib.machinery import SourceFileLoader
base=Path(__file__).parent
doc=json.loads((base/'APE-Fusion-Premium-OTT-API.json').read_bytes())
idx=doc['_meta']['ott_navigator_api']['runtime_contract']['profile_index']
def request(pid='P5.5'):
 return {'profile_id':pid,'source':{'width':854,'height':480,'fps':30,'bitrate_mbps':1.8,'hdr':False,'protected':False,'lossless_verified':False},'device':{'display_width':3840,'display_height':2160,'display_hz':60,'available_ram_mib':4000,'max_texture':16384,'max_viewport_width':16384,'max_viewport_height':16384,'highp':True,'decoder_verified':True,'supersampling_opt_in':True},'load':{'buffer_s':35,'coverage':3,'thermal_status':0,'drop_pct':0,'stable_s':60,'age_ms':0,'gpu_p95_ms':.5,'gpu_width':3840,'gpu_height':2160}}
class Native(unittest.TestCase):
 def test_all_profiles(self):
  for p in idx:
   q=plan(request(p),idx)
   self.assertFalse(q['reencode']);self.assertFalse(q['transcode']);self.assertFalse(q['output_verified']);self.assertEqual(q['extra_media_bitrate_mbps'],0);self.assertEqual(q['media_headers']['Accept-Encoding'],'identity')
   self.assertNotIn('X-Compression-Level',q['media_headers'])
 def test_8k_and_no_fake(self):
  q=plan(request(),idx)
  self.assertEqual(q['candidate']['height'],4320);self.assertTrue(q['simulation'])
  self.assertFalse(q['output_verified'])
  a=request();a['device']['supersampling_opt_in']=False
  self.assertLessEqual(plan(a,idx)['candidate']['height'],2160)
 def test_risk_hdr_memory_and_no_measurement(self):
  for section,key,value in [('source','hdr',True),('source','protected',True),('load','coverage',.8),('load','age_ms',5000),('device','available_ram_mib',200),('load','thermal_status',4)]:
   a=request();a[section][key]=value;self.assertEqual(plan(a,idx)['mode'],'NATIVE_PASSTHROUGH')
  a=request();a['load'].pop('gpu_p95_ms');self.assertLessEqual(plan(a,idx)['candidate']['height'],1080)
 def test_geometry(self):
  for w,h in [(320,180),(640,360),(854,480),(720,1280),(1920,1080),(3840,2160)]:
   a=request();a['source'].update(width=w,height=h)
   for ram in (200,500,1024,2048,4000):
    a['device']['available_ram_mib']=ram;q=plan(a,idx);out=q['candidate']
    self.assertGreaterEqual(out['width'],w);self.assertGreaterEqual(out['height'],h)
    if q['mode']!='NATIVE_PASSTHROUGH':self.assertLessEqual(q['estimated_texture_bytes'],q['gpu_budget_bytes'])
 def test_invalid(self):
  a=request();a['device']['highp']=1
  with self.assertRaises(ValueError):plan(a,idx)
  a=request();a['source']['url']='not-accepted'
  with self.assertRaises(ValueError):plan(a,idx)
 def test_original_preserved(self):
  old=json.loads((base/'APE-Fusion-Premium-OTT-API.json.original').read_bytes())
  self.assertEqual(old['profiles'],doc['profiles'])
  self.assertNotIn('Accept-Encoding',HEADER_POLICY['catalog'])
if __name__=='__main__':unittest.main(verbosity=2)
