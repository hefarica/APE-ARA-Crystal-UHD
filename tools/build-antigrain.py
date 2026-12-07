"""Create isolated, additive AntiGrain 12-profile policy from the pinned master.
No changes to master, Canary, nginx, playback or transport.
"""
from pathlib import Path
import hashlib,json,os
ROOT=Path(__file__).resolve().parents[1]
D=ROOT/'server'/'antigrain'
MASTER=Path(os.environ.get('APE_ANTIGRAIN_MASTER',str(ROOT/'server'/'APE-Fusion-Premium-OTT-API.json')))
CANARY=ROOT/'server'/'Canary-Visual-SSOT-v1.2.json'
MSHA='e2d79683ff1c87ba3ab1e69a46835c51599ce86035f2e8e1d201e863d017b1d0'
CSHA='dc2d27b42685b3fa1bf40ecb529e08e9825971bc098d709793f86579c57f0878'
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(o):return json.dumps(o,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def save(p,o):p.write_bytes(json.dumps(o,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()+b'\n')
raw=MASTER.read_bytes()
assert sha(raw)==MSHA and sha(CANARY.read_bytes())==CSHA
base=json.loads(raw)['profiles']
assert set(base)=={f'P{i}{s}' for i in range(6) for s in ('','.5')}
# These are numerical trial ceilings, not measured live treatment strength.
# FFmpeg hqdn3d strengths, ordered spatial/temporal luma/chroma.
bands={
 'sd':[(1.8,1.2,2.6,1.8),(2.8,2,4,3),(4,3,5.8,4.2)],
 'hd':[(1.6,1.2,2.4,1.8),(2.6,1.8,3.8,2.8),(3.8,2.6,5.5,4)],
 'fhd':[(1.2,.9,1.8,1.4),(2,1.4,3,2.2),(3,2.1,4.4,3.2)],
 'uhd':[(.9,.7,1.4,1),(1.6,1.2,2.4,1.8),(2.5,1.8,3.8,2.8)],
 '8k':[(.7,.5,1.1,.8),(1.2,.9,1.8,1.4),(1.8,1.4,2.8,2)]}
def band(h):return 'sd' if h<=576 else 'hd' if h<=720 else 'fhd' if h<=1080 else 'uhd' if h<=2160 else '8k'
def recipes(b):
    out={'0':'null'}
    for i,p in enumerate(bands[b],1):out[str(i)]='hqdn3d='+':'.join(format(x,'g') for x in p)
    # Edge-preserving alternative: moderate temporal cleaner + bilateral spatial pass.
    out['4']=out['2']+',bilateral=sigmaS=0.7:sigmaR=0.025:planes=1'
    return out
def entry(pid,b,geometry,fps,basehash):
    return {'schema':'ape.crystal.antigrain.profile/1','profile_id':pid,'master_sha256':MSHA,'canary_sha256':CSHA,'base_profile_sha256':basehash,
        'reference_source_px':geometry,'reference_fps':fps,'geometry_is_measured':False,'band':b,'levels':recipes(b),
        'preserve_native_raster':True,'preserve_pixel_format':True,'preserve_cadence':True,'grain_synthesis':False,
        'decoder_loop_filter':'default','external_deblock':'only_separately_verified','sharpen_during_noise_cleanup':False,
        'hdr_policy':'bypass_unvalidated_hdr_dv','reference_only':True,'live_authorized':False}
profiles={}
for pid,o in base.items():
    geom=o['output_scale']['real_source_px'];fps=o['source_truth']['declared_fps']
    assert len(geom)==2 and all(type(v)==int and v>0 for v in geom)
    e=entry(pid,band(geom[1]),geom,fps,sha(canon(o)))
    profiles[pid]=e;save(D/'profiles'/(pid+'.json'),e)
fallback={str(h):entry(None,band(h),[w,h],None,None) for w,h in [(640,360),(1024,576)]}
policy={'schema':'ape.crystal.antigrain/1','revision':'1.0.0','master_sha256':MSHA,'canary_sha256':CSHA,
        'profiles':profiles,'unassigned_geometry_references':fallback,'bands':{b:recipes(b) for b in bands},
        'historical_provenance':{'repository':'hefarica/IPTV_Navigator_PRO_v5.4_MAX_AGGRESSION','commit':'4c0c7a5910adb34f94d6d9e89d79ba27c1e18965',
        'resolver_sha':'585d46f2b68d23407f3ae2169cf89445986619c4','science_safe_resolver_sha':'67df8ff2eeb743f34641ee9dbc3fa1d4718b9343',
        'canary_script_sha':'c4aadcff67774a20a72b7d2071ef3fdef952092e','vlc_script_sha':'a816af5d14e85dd7d0de7a9f05b7d52b2ec63c00'},
        'activation':'explicit_qualified_renderer_and_user_approval_required','runtime':'standalone_lua51_and_ffmpeg','live_authorized':False}
save(D/'policy.json',policy)
# Lua source generated from the same JSON: pure data, no cjson/OpenResty dependency.
def lua(v):
    if isinstance(v,str):return json.dumps(v,ensure_ascii=True)
    if v is None:return 'nil'
    if isinstance(v,bool):return str(v).lower()
    if isinstance(v,(float,int)):return str(v)
    if isinstance(v,list):return '{'+','.join(lua(x) for x in v)+'}'
    return '{'+','.join('['+lua(k)+']='+lua(x) for k,x in sorted(v.items()))+'}'
data={'profiles':{k:{x:v[x] for x in ('reference_source_px','reference_fps','band','levels')} for k,v in profiles.items()},'bands':policy['bands']}
(D/'profiles-data.lua').write_text('-- Generated from policy.json; immutable profile data.\nreturn '+lua(data)+'\n',encoding='utf-8')
print('POLICY_GENERATED',len(profiles),sha((D/'policy.json').read_bytes()))
