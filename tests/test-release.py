import unittest, json, pathlib, sys, tempfile, os, subprocess, socket, time, urllib.request, uuid
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'server'))
from crystal_fidelity import load,resolve,CRYSTAL_REFINED_PRESETS
from scot_observation import summarize
class Tests(unittest.TestCase):
 def test_presets(self):
  c=load();base={'playing':True,'ready':True,'hdr':False,'protected':False,'local_protection':False,'source_error':False,'sample_age_ms':10}
  for (w,h),v in CRYSTAL_REFINED_PRESETS.items():
   r=resolve(c,dict(base,source_width=w,source_height=h),{'state':'active','received_frame_age_ms':12})
   self.assertEqual(r['crystal_refined_reference']['parameters']['cas_luma'],v[0])
   self.assertFalse(r['crystal_refined_reference']['apply_authorized'])
   self.assertEqual(r['action'],'hold_native')
 def test_dark(self):
  base={'scot_state':2,'scot_frames':30,'scot_fps':30,'scot_age_ms':21,'sample_age_ms':0,'scot_dark_pct':0}
  self.assertEqual(summarize(dict(base,scot_luma_mean=16,scot_luma_sd=0))['state'],'dark_or_unavailable')
  self.assertEqual(summarize(dict(base,scot_luma_mean=10,scot_luma_sd=8))['state'],'active')
 def test_cascade(self):
  cfg=json.loads((ROOT/'config/Crystal-UHD-Visual-API.json').read_bytes())
  rows=cfg['codec_policy']['requested_cascade']
  self.assertEqual(len(rows),15)
  self.assertEqual(rows[9]['hvc1'],'hvc1.2.4.L120.B0')
  self.assertTrue(all(not x['eligible'] for x in rows))
  self.assertEqual(cfg,json.loads((ROOT/'server/Crystal-UHD-Visual-API.json').read_bytes()))
 def test_http(self):
  with tempfile.TemporaryDirectory() as d:
   with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
   tok=pathlib.Path(d)/'ara.token';tok.write_text('d'*48)
   env=dict(os.environ,APE_PORT=str(port),APE_STORE=d,APE_WRITE_TOKEN='w'*48,APE_READ_TOKEN='r'*48,APE_AGENT_TOKEN='a'*48,APE_ARA_TOKEN_FILE=str(tok),APE_MIN_FREE_BYTES='0')
   p=subprocess.Popen([sys.executable,str(ROOT/'server/server.py')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
   try:
    base='http://127.0.0.1:'+str(port)+'/ape/ott/'
    for i in range(40):
     try:
      with urllib.request.urlopen(base+'osd-health',timeout=1) as r:self.assertTrue(json.load(r)['ready'])
      break
     except OSError:
      if p.poll() is not None:self.fail(p.stderr.read().decode(errors='replace'))
      time.sleep(.1)
    else:self.fail('HTTP not ready')
    for route in ('config','profiles','visual-config','ara-summary'):
     with urllib.request.urlopen(base+route+'/'+'r'*48,timeout=3) as r:
      self.assertEqual(r.status,200)
      data=json.load(r)
      if route=='visual-config':
       self.assertEqual(data['revision'],'2026-12-06.2')
       self.assertEqual(len(data['integrated_contract']['profiles']),12)
       self.assertFalse(data['integrated_contract']['live_video_processing_authorized'])
      if route=='profiles':self.assertEqual(len(data['profiles']),12)
    ref=dict(source_id='fixture',active=False,width=1920,height=1080,fps=30,bitrate_mbps=4,dynamic_range='SDR')
    v=dict(ref);v.pop('active');v.update(id='candidate',codec='H.265',profile_idc=2,profile_verified=True,offered_native=True,metadata_verified=True,hardware_compatible=True,sustainable=True)
    req=urllib.request.Request(base+'codec-plan/'+'a'*48,data=json.dumps({'reference':ref,'variants':[v]}).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=3) as r:
     plan=json.load(r);self.assertEqual(plan['recommended_variant_id'],'candidate');self.assertFalse(plan['actual_variant_selected'])
    sid=str(uuid.uuid4())
    obs={'playing':True,'ready':True,'hdr':False,'protected':False,'local_protection':False,'source_error':False,'sample_age_ms':10,'source_width':1280,'source_height':720,'scot_state':2,'scot_frames':30,'scot_fps':30,'scot_age_ms':12,'scot_luma_mean':95,'scot_luma_sd':22,'scot_dark_pct':0}
    def post(seq,observations,ack=None):
     body={'session_id':sid,'seq':seq,'phase':'native','profile_id':'P0','observations':observations,'ack':ack}
     req=urllib.request.Request(base+'ara-feedback',data=json.dumps(body).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+'d'*48})
     with urllib.request.urlopen(req,timeout=3) as r:return json.load(r)
    result=post(1,obs)
    self.assertEqual(result['action'],'hold_native')
    reference=result['effective_policy']['crystal_fidelity']['crystal_refined_reference']
    self.assertEqual(reference['parameters']['cas_luma'],.14)
    self.assertFalse(reference['apply_authorized'])
    equivalent=result['effective_policy']['equivalent_uhd']
    self.assertEqual(equivalent['reference']['active_reference_px'],[3840,2160])
    self.assertEqual(equivalent['status'],'square_pixel_reference_only_sar_unknown')
    self.assertFalse(equivalent['apply_authorized'])
    adapt=result['effective_policy']['adaptive_quality']
    self.assertEqual(adapt['revision'],'4.2.2')
    self.assertFalse(adapt['apply_authorized'])
    self.assertFalse(result['effective_policy']['neural']['live_authorized'])
    self.assertFalse(result['effective_policy']['native_perceptual_4k']['live_authorized'])
    self.assertIsNone(result['effective_policy']['source_intelligence']['hud'])
    self.assertEqual(adapt['visual_artifacts'],'NOT_VERIFIABLE')
    dark=post(2,dict(obs,scot_luma_mean=16,scot_luma_sd=0),{'seq':1,'action':'hold_native','result':'observed'})
    self.assertIsNone(dark['effective_policy']['crystal_fidelity']['crystal_refined_reference']['parameters'])
    for seq in (3,4):
     dark=post(seq,dict(obs,scot_luma_mean=16,scot_luma_sd=0),{'seq':seq-1,'action':'hold_native','result':'observed'})
    self.assertEqual(dark['effective_policy']['adaptive_quality']['observer_control']['poll_ms'],2000)
    time.sleep(2)
    result=post(5,dict(obs,ara_observer_seq=4,ara_observer_interval_ms=2000,ara_observer_gap_ms=2000),{'seq':4,'action':'hold_native','result':'observed'})
    self.assertEqual(result['effective_policy']['adaptive_quality']['observer_receipt']['status'],'client_reported_schedule_consistent')
    self.assertEqual(result['effective_policy']['adaptive_quality']['observer_control']['poll_ms'],1000)
    self.assertFalse(result['effective_policy']['adaptive_quality']['apply_authorized'])

   finally:
    p.terminate();p.wait(timeout=5);p.stderr.close()
if __name__=='__main__':unittest.main(verbosity=2)