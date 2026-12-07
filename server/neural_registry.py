"""Pinned lab evidence and policy; no model inference on the streaming/API path."""
import hashlib,json
from pathlib import Path
from source_intelligence import REVISION as SOURCE_REVISION
from codec_hardware import preference as codec_hardware_preference
from native_perceptual import summary as native_perceptual_summary
from antigrain_registry import summary as antigrain_summary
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
HYBRID_SHA='bb5dd60db7eead1e425f045ec9a45cbf12a08a71f865e7d2ecc384c3694c2448'
def hybrid_summary():
    raw=(ROOT/'Neural-Hybrid-Lab.json').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=HYBRID_SHA:raise ValueError('Hybrid evidence digest')
    m=json.loads(raw);r=m['rows'];x=m['means']
    if m['model_sha256']!=MODEL_SHA or m['live_authorized'] is not False or len(r)!=250 or m['frames']!=250:
        raise ValueError('Hybrid evidence identity')
    if m['max_protected_pixel_changes']!=0 or m['min_roi_coverage']!=1.0 or any(row['protected_pixel_changes']!=0 or row['known_roi_coverage']!=1.0 for row in r):
        raise ValueError('Hybrid protection evidence')
    def reduction(a,b):return round(100*(a-b)/a,4) if a>0 else None
    return {'schema':'ape.neural.hybrid.evidence/1','evidence_sha256':HYBRID_SHA,'scope':m['scope'],
            'frames':250,'duration_s':10,'explicit_roi_coverage':m['min_roi_coverage'],
            'heuristic_roi_recall':x['hint_recall_known_roi'],'protected_pixel_changes':m['max_protected_pixel_changes'],
            'mse_reduction_vs_classic_pct':reduction(x['mse_classic'],x['mse_hybrid']),
            'temporal_residual_mse_reduction_pct':reduction(x['temporal_delta_mse_classic'],x['temporal_delta_mse_hybrid']),
            'inference_and_composition_fps':m['inference_and_composition_fps'],
            'runtime_required_fps':m['runtime_required_fps'],'automatic_semantic_mask_verified':False,
            'runtime_qualified':False,'live_authorized':False}
HYBRID=hybrid_summary()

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
      'hybrid_lab':HYBRID,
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
        'source_intelligence_revision':SOURCE_REVISION,'live_video_processing_authorized':False,
        'codec_hardware_preference':codec_hardware_preference(),
        'native_perceptual_4k':native_perceptual_summary(),
        'antigrain':antigrain_summary(master_sha),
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
