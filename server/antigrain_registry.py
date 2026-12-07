"""Additive AntiGrain reference catalog. No media writes from the API."""
from pathlib import Path
import hashlib,json,math
ROOT=Path(__file__).resolve().parent/'antigrain'
POLICY_SHA='2db1b4ce2706df68573c87374047756b6b3a9258b9edf0ae2d652f75b538df28'
LAB_SHA='4a1d61827e83e189a73715004b543ee06038d489e12aef072ff29221c82f33e9'
VALID_SHA='bb2a27bc7239e3a8e66be7bb813ed3d1bde42be6085df81975cc44cfb191f5da'
def load(n,sha):
    b=(ROOT/n).read_bytes()
    if hashlib.sha256(b).hexdigest()!=sha:raise ValueError('AntiGrain evidence integrity')
    return json.loads(b)
P=load('policy.json',POLICY_SHA)
L=load('lab-evidence.json',LAB_SHA)
V=load('independent-validation.json',VALID_SHA)
assert set(P['profiles'])=={f'P{i}{s}' for i in range(6) for s in ('','.5')}
assert L['policy_sha256']==POLICY_SHA and V['lab_sha256']==LAB_SHA
assert P['live_authorized'] is False and L['live_authorized'] is False and V['live_authorized'] is False
assert V['record']['rows'][0]['level']==3 and V['record']['rows'][0]['quality_gate_lab'] is True
assert V['clean_reference']['luma_mse_native']==0 and V['clean_reference']['luma_mse_filtered']>0
for pid,row in P['profiles'].items():
    assert json.loads((ROOT/'profiles'/(pid+'.json')).read_bytes())==row
def sample(r):
    return {k:r[k] for k in ('level','filtergraph','luma_mse_reduction_pct','flat_mse_reduction_pct','texture_mse_reduction_pct','temporal_residual_mse_reduction_pct','throughput_fps','protected_pixel_changes','quality_gate_lab','pixel_format','output_px')}
def summary(master_sha):
    return {'schema':'ape.crystal.antigrain.registry/1','revision':P['revision'],'policy_sha256':POLICY_SHA,
      'reference_master_sha256':P['master_sha256'],'active_master_matches':master_sha==P['master_sha256'],
      'canary_sha256':P['canary_sha256'],'profile_count':12,'profile_overlays':P['profiles'],
      'unassigned_geometry_references':P['unassigned_geometry_references'],
      'level3_hd720_independent':sample(V['record']['rows'][0]),
      'lab_results':[{'tag':r['tag'],'geometry':r['geometry'],'fps':r['fps'],'bits':r['bits'],'encoding_fixture':r['encoding_fixture'],
       'selected_lab_level':r['selected_lab_level'],'candidate':sample(next(x for x in r['rows'] if x['level']==r['selected_lab_level'])) if r['selected_lab_level'] else None} for r in L['records']],
      'lab_scope':L['scope'],'eight_k_execution_tested':False,'automatic_graphics_mask_verified':False,
      'clean_input_policy':'bypass_if_no_noise_evidence','no_added_grain':True,'preserve_decoder_loop_filter':True,
      'live_authorized':False,'live_renderer_verified':False,'applied_filters':[],'action':'hold_native'}
def num(x):return type(x) in (float,int) and math.isfinite(x)
def advice(o,source,effective):
    age=o.get('sample_age_ms');fresh=num(age) and 0<=age<=2000
    w,h,fps=(o.get(k) for k in ('source_width','source_height','source_fps'))
    geometry=bool(fresh and all(num(x) and x>0 for x in (w,h,fps)) and w==int(w) and h==int(h) and w<=7680 and h<=4320)
    hud=source.get('hud') or {}
    label=hud.get('height_label') if hud.get('interlaced_label') is False else None
    height=int(h) if geometry else label if num(label) and 100<=label<=4320 else None
    pid=effective.get('profile_id') if effective.get('profile_assigned') is True else None
    p=P['profiles'].get(pid)
    match=bool(geometry and p and p['reference_source_px']==[w,h] and abs(fps-p['reference_fps'])<=.061)
    band=None
    if height is not None:band='sd' if height<=576 else 'hd' if height<=720 else 'fhd' if height<=1080 else 'uhd' if height<=2160 else '8k'
    level=3 if band in ('sd','hd','fhd','uhd') else None
    return {'schema':'ape.crystal.antigrain.advice/1','revision':P['revision'],
      'status':'reference_only' if band else 'await_source_metadata',
      'source_scope':'reported_geometry_not_decoder_attested' if geometry else 'height_only_hud' if band else 'unknown',
      'profile_reference':pid if match else None,'reference_band':band,'candidate_level':level,
      'candidate_filtergraph':P['bands'][band][str(level)] if level is not None else None,
      'clean_input_bypass_required':True,'noise_evidence_verified':False,'preserve_native_raster':True,
      'grain_synthesis':False,'decoder_loop_filter':'default','hdr_dv_bypass_required':True,
      'live_renderer_verified':False,'live_authorized':False,'applied_filters':[],'action':'hold_native'}
