"""Read-only crystal recipe selection from the APE master.
Receipts refer to reference FFmpeg, never to the OTT renderer."""
import json,hashlib,math
from pathlib import Path
MASTER='APE-Fusion-Premium-OTT-API.json'
def load(path=None):
 p=Path(path) if path else Path(__file__).with_name(MASTER)
 c=json.loads(p.read_bytes())['_meta']['ott_navigator_api']['crystal_fidelity_contract']
 assert c['schema']=='ape.canary.crystal-fidelity/1'
 assert c['preservation']['live_effects_enabled'] is False
 assert c['preservation']['no_reencode'] is True
 assert all(r['live_enabled'] is False for r in c['recipes'].values())
 c=dict(c)
 c['catalog_sha256']=hashlib.sha256(json.dumps(c,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
 return c
def _resolve_original(c,o,scot):
 # A SCOT screen image is not the source stream's geometry or codec.
 fresh=0<=o.get('sample_age_ms',120000)<=c['admission']['max_observation_age_ms']
 h=o.get('source_height') if fresh else None
 w=o.get('source_width') if fresh else None
 ids=[k for k in c['resolution_candidates'].get(str(int(h)),[]) if c['recipes'][k]['input_px']==[w,h]] if type(h) in (int,float) and math.isfinite(h) and int(h)==h else []
 state=scot.get('state','none')
 reasons=[]
 if state not in ('active','degraded'):reasons.append('scot_video_plane_not_established')
 if not ids:reasons.append('source_geometry_unconfirmed_or_outside_reference')
 if o.get('hdr') is not False or o.get('protected') is not False:reasons.append('source_color_or_protection_unconfirmed')
 # Luma/edge stats cannot diagnose a codec artifact without a matched reference.
 reasons+=['artifact_class_not_verified','no_verified_live_filter_actuator']
 return {'schema':'ape.crystal-fidelity.advice/1','revision':c['revision'],'catalog_sha256':c['catalog_sha256'],'available_filter_count':len(c['filters']),'reference_recipe_count':len(c['recipes']),'observed_scot_state':state,'source_geometry':[w,h] if w and h else None,'reference_candidates':ids,'selected_live_recipe':None,'action':'hold_native','applied_filters':[],'live_processing_verified':False,'reasons':reasons,'source_locked':True,'no_reencode':True,'native_ott_control':False}


# Static SDR laboratory references; never an OTT renderer command.
def _load_refined_presets():
 cfg=json.loads(Path(__file__).with_name('Crystal-UHD-Visual-API.json').read_bytes())
 assert cfg['schema']=='ape.crystal.uhd.visual/1'
 assert cfg['device_policy']['apply_authorized'] is False
 return {tuple(x['input_px']):(x['cas_luma'],x['contour_strength']) for x in cfg['presets']}
CRYSTAL_REFINED_PRESETS=_load_refined_presets()
def resolve(c,o,scot):
 result=_resolve_original(c,o,scot)
 geometry=(o.get('source_width'),o.get('source_height'))
 h=geometry[1]
 valid=(o.get('playing') is True and o.get('ready') is True
        and o.get('hdr') is False and o.get('protected') is False
        and o.get('local_protection') is False and o.get('source_error') is False
        and 0<=o.get('sample_age_ms',120000)<=2000
        and scot.get('state')=='active'
        and (scot.get('received_frame_age_ms') is not None)
        and 0<=scot['received_frame_age_ms']<=500)
 reason='reference_only' if valid and geometry in CRYSTAL_REFINED_PRESETS else 'await_valid_source_and_sample'
 if isinstance(h,(int,float)) and h>=2160: reason='native_uhd'
 elif valid and geometry not in CRYSTAL_REFINED_PRESETS: reason='unsupported_geometry'
 values=CRYSTAL_REFINED_PRESETS.get(geometry) if reason=='reference_only' else None
 result['crystal_refined_reference']={
  'schema':'ape.crystal.refined.advice/1','status':reason,
  'reference':'Canary Visual SSOT V1.2',
  'trigger':'each_fresh_observation','target_post_zap_ms':10000,
  'zap_detection_verified':False,'preset_count':len(CRYSTAL_REFINED_PRESETS),
  'input_px':list(geometry) if values else None,
  'output_px':[3840,2160] if values else None,
  'parameters':{'cas_luma':values[0],'cas_chroma':0,
   'contour_strength':values[1],'local_envelope':'2x2 source plane bounds',
   'ramp_guard':'local low contrast bilinear blend',
   'output_format':'yuv420p10le'} if values else None,
  'reference_scope':'synthetic SDR progressive static lab',
  'action':'hold_native','apply_authorized':False,
  'live_calibration_verified':False,'pixels_uploaded':False,
  'source_locked':True,'no_reencode':True}
 return result
