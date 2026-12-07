"""Pinned lab evidence and policy; no model inference on the streaming/API path."""
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).parent
MODEL_SHA='85f36ff88cc504a24af5e0602148bc56a8aa09a58eca8c0da2756f3e8186035e'
EVIDENCE_SHA='9e68f3822b0987c47b02ac46edd48a5e8bd798654f9d8b550e8c65d5ac128746'
FILES=('Crystal-UHD-Visual-API.json','Crystal-UHD-Equivalent-Policy.json','Live-Acceptance-Policy.json','Adaptive-Quality-Policy.json')
def load():
    p=ROOT/'Neural-Tiled-Lab.json';raw=p.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==EVIDENCE_SHA
    m=json.loads(raw)
    assert m['model_sha256']==MODEL_SHA and m['live_authorized'] is False
    assert len(m['rows'])==6 and all(x['live_authorized'] is False for x in m['rows'])
    return m
LAB=load()
def registry():
    rows=[]
    for r in LAB['rows']:
        b=r['bicubic']['mse'];v=r['guarded_neural50']['mse'];l=r['lanczos']['mse']
        rows.append({'source_px':r['source_px'],'active_output_px':r['active_output_px'],
          'inference_only_fps':r['inference_only_fps'],'mse_vs_bicubic_reduction_pct':round(100*(b-v)/b,4) if b else None,
          'mse_vs_lanczos_reduction_pct':round(100*(l-v)/l,4) if l else None,
          'lab_quality_candidate':v<b and v<l,'runtime_qualified':False,'live_authorized':False})
    return {'schema':'ape.neural.model-registry/1','revision':'6.0.0',
      'model_id':'espcn-bsd300-x3-onnx-10','trained_model':True,'model_sha256':MODEL_SHA,
      'model_source':LAB['model_url'],'reported_license':'Apache-2.0','evidence_sha256':EVIDENCE_SHA,
      'scope':LAB['scope'],'backend':LAB['provider'],'results':rows,
      'device_model_installed':False,'live_renderer_verified':False,'live_authorized':False,
      'action':'hold_native'}
def visual_config(master_sha,profile_ids):
    policies={};hashes={}
    for name in FILES:
        b=(ROOT/name).read_bytes()
        policies[name]=json.loads(b);hashes[name]=hashlib.sha256(b).hexdigest()
    out=dict(policies[FILES[0]])
    out['integrated_contract']={'schema':'ape.visual.integrated/1','revision':'6.0.0',
        'master_sha256':master_sha,'profiles':list(profile_ids),
        'policies':policies,'policy_sha256':hashes,'neural_registry':registry(),
        'source_intelligence_revision':'6.0.0','live_video_processing_authorized':False,
        'master_preserved':True}
    return out
def advice(o,source):
    h=o.get('source_height')
    w=o.get('source_width')
    row=next((r for r in LAB['rows'] if r['source_px']==[w,h]),None)
    return {'schema':'ape.neural.advice/1','revision':'6.0.0','model_id':'espcn-bsd300-x3-onnx-10',
      'model_sha256':MODEL_SHA,'evidence_sha256':EVIDENCE_SHA,
      'source_reported_only':source.get('status')=='HUD_REPORTED',
      'geometry_lab_result_available':row is not None,
      'live_authorized':False,'live_renderer_verified':False,'applied_models':[],
      'action':'hold_native','reason':'trained_model_lab_only_no_verified_ott_actuator'}
