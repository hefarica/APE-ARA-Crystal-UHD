"""Native media policy and advisory post-decode visual geometry.
No provider access, no URL rewriting, no encoder, no media data in this module.
"""
import math
MIB=1048576
TIERS=(480,720,1080,1440,2160,3240,4320)
HEADER_POLICY={
 'schema':'ape.native-source.headers/1',
 'catalog':{'Cache-Control':'no-transform'},
 'manifest':{'Cache-Control':'no-transform','Priority':'u=1'},
 'media':{'Accept-Encoding':'identity','Cache-Control':'no-transform','Priority':'u=0'},
 'optional_background':{'Priority':'u=7'},
 'provider_custom_headers':'only independently documented and explicitly authorized for that provider',
 'http_identity_is_not_video_lossless':True,
 'prefer_original_or_verified_lossless':True,
 'no_reencode_audio_or_video':True,
 'never_invent_variant':True,
 'router_qos_not_implied':True,
 'advisory_only':True}
def num(v,lo,hi,integer=False):
 if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi or integer and int(v)!=v:raise ValueError('Invalid measurement')
 return v
def flag(v):
 if type(v) is not bool:raise ValueError('Invalid flag')
 return v
def keys(obj,required,optional=()):
 if not isinstance(obj,dict) or set(required)-set(obj) or set(obj)-set(required)-set(optional):raise ValueError('Unexpected fields')
def estimate(w,h,ow,oh):
 return math.ceil((w*h+2*ow*oh)*4*1.125)+16*MIB
def plan(req,index):
 keys(req,('profile_id','source','device','load'))
 pid=req['profile_id']
 if not isinstance(pid,str) or pid not in index:raise ValueError('Unknown profile')
 s,d,l=req['source'],req['device'],req['load']
 keys(s,('width','height','fps','bitrate_mbps','hdr','protected','lossless_verified'))
 keys(d,('display_width','display_height','display_hz','available_ram_mib','max_texture','max_viewport_width','max_viewport_height','highp','decoder_verified','supersampling_opt_in'))
 keys(l,('buffer_s','coverage','thermal_status','drop_pct','stable_s','age_ms'),('gpu_p95_ms','gpu_width','gpu_height'))
 w,h=[int(num(s[k],1,16384,True)) for k in ('width','height')]
 fps=num(s['fps'],1,240);br=num(s['bitrate_mbps'],.01,10000)
 hdr,protected,lossless=[flag(s[k]) for k in ('hdr','protected','lossless_verified')]
 dw,dh=[int(num(d[k],1,16384,True)) for k in ('display_width','display_height')]
 hz=num(d['display_hz'],1,1000);ram=num(d['available_ram_mib'],0,1048576)
 tex,vw,vh=[num(d[k],0,32768,True) for k in ('max_texture','max_viewport_width','max_viewport_height')]
 hp,decoder,superopt=[flag(d[k]) for k in ('highp','decoder_verified','supersampling_opt_in')]
 b=num(l['buffer_s'],0,900);cov=num(l['coverage'],0,10000);thermal=num(l['thermal_status'],-1,6,True)
 drops=num(l['drop_pct'],0,100);stable=num(l['stable_s'],0,86400);age=num(l['age_ms'],0,120000)
 gpu=l.get('gpu_p95_ms');gw=l.get('gpu_width');gh=l.get('gpu_height')
 if gpu is not None:gpu=num(gpu,.001,10000)
 if gw is not None:gw=num(gw,1,16384,True)
 if gh is not None:gh=num(gh,1,16384,True)
 measured=gpu is not None and gw is not None and gh is not None
 p=index[pid]['continuity_policy']
 budget=int(min(448,max(0,(ram-192)*.35))*MIB)
 r={'schema':'ape.native-source.visual-plan/1','profile_id':pid,'source':{'width':w,'height':h,'fps':fps,'bitrate_mbps':br,'lossless_verified':lossless},'display':{'width':dw,'height':dh,'hz':hz},'candidate':{'width':w,'height':h},'mode':'NATIVE_PASSTHROUGH','reason':'risk_or_unknown_capability','media_headers':dict(HEADER_POLICY['media']),'reencode':False,'transcode':False,'extra_media_bitrate_mbps':0,'source_locked':True,'frame_interpolation':False,'output_verified':False,'advisory_only':True,'native_ott_control':False,'simulation':False,'gpu_budget_bytes':budget,'filters':{},'ttl_ms':2500}
 if hdr or protected:r['reason']='preserve_hdr_or_protected_source';return r
 if not hp or not decoder or min(tex,vw,vh)<=0 or hz+.5<fps:return r
 if age>2000 or thermal not in (0,1,2) or drops>.5 or stable<8 or b<min(p['warn_s'],max(2,p['target_s']*.35)) or cov<p['risk_coverage']:return r
 maxshort=min(4320,min(dw,dh))
 # Only opt-in and sustained geometry-specific GPU completion evidence can qualify an above-panel canvas.
 if superopt and measured and stable>=40 and thermal<=1 and drops==0 and cov>=p['recover_coverage'] and gpu<=.5*1000/fps:maxshort=4320
 if not measured:maxshort=min(maxshort,1080)
 for short in sorted({min(w,h)}|{x for x in TIERS if min(w,h)<x<=maxshort},reverse=True):
  scale=short/min(w,h);ow=max(w,int(w*scale));oh=max(h,int(h*scale))
  if max(ow,oh)>tex or ow>vw or oh>vh or estimate(w,h,ow,oh)>budget:continue
  # An area-scaled estimate is conservative guidance, NOT measured target GPU time.
  if measured and gpu*max(1,ow*oh/(gw*gh))>.65*1000/fps:continue
  nr,sharp=(.32,.34) if min(w,h)<=576 else (.23,.37) if min(w,h)<=720 else (.14,.32) if min(w,h)<2160 else (.06,.16)
  r.update(candidate={'width':ow,'height':oh},mode='SPATIAL_CANDIDATE' if measured else 'SPATIAL_PILOT',reason='bounded_post_decode_gpu',simulation=ow>w or oh>h,filters={'denoise':nr,'sharpen':sharp,'vibrance':.035,'contrast':.045,'shader_quality':1 if measured else 0},estimated_texture_bytes=estimate(w,h,ow,oh),requires_local_validation=True)
  return r
 r['reason']='texture_or_memory_limit';return r
