"""ARA device observations and acknowledged, bounded directives. No media proxy or encoder."""
import json,math,time,os,re,secrets
from pathlib import Path
from collections import OrderedDict
from crystal_realtime import evaluate
from codec_hardware import valid_codec_identifier
from rea_native_plan import evaluate_rea
from scot_observation import FIELDS as SCOT_FIELDS,summarize as summarize_scot
from crystal_fidelity import load as load_fidelity,resolve as resolve_fidelity
from live_acceptance import evaluate as evaluate_live_acceptance
from live_continuity import unavailable as live_segments_unavailable
from crystal_runtime_mandate import plan as plan_crystal_upscale, hud_preview as preview_crystal_hud
from equivalent_uhd import resolve as resolve_equivalent_uhd
from adaptive_quality import detect as detect_adaptive_quality
from adaptive_observer import issue as issue_observer, receipt as observer_receipt
from source_intelligence import FIELDS as HUD_FIELDS,describe as describe_source
from neural_registry import advice as neural_advice
from native_perceptual import advice as native_perceptual_advice
FIELDS={
 'buffer_ms':(0,900000),'available_ram_mib':(0,1048576),'thermal_status':(-1,6),
 'source_width':(1,16384),'source_height':(1,16384),'source_fps':(1,240),
 'source_sar_num':(1,65535),'source_sar_den':(1,65535),
 'source_epoch':(0,2**53-1),
 'ara_observer_seq':(1,2**53-1),'ara_observer_interval_ms':(1000,2000),'ara_observer_gap_ms':(0,120000),
 'source_bitrate_mbps':(.001,10000),'transfer_bytes':(0,2**53-1),'transfer_ms':(1,3600000),
 'frames_delta':(0,100000),'dropped_delta':(0,100000),'shader_frames':(0,2**53-1),
 'processing_width':(1,16384),'processing_height':(1,16384),
 'display_width':(1,16384),'display_height':(1,16384),'display_hz':(1,1000),
 'last_pts_us':(0,2**53-1),'sample_age_ms':(0,120000),
 'schedule_samples':(0,120),'pts_median_fps':(1,240),'schedule_error_p95_ms':(0,10000)}
VPP_KEYS=('pq_ai_sr_enable', 'ai_sr_level', 'ai_pq_mode', 'aipq_enable', 'pq_sharpness_enable', 'pq_ai_dnr_enable', 'pq_dnr_enable', 'pq_nr_enable', 'pq_ai_fbc_enable', 'pq_hdr_enable', 'pq_hdr_mode', 'match_content_frame_rate', 'minimal_post_processing_allowed')
VPP_MASK_FIELDS=("vpp_global_mask","vpp_system_mask","vpp_secure_mask","vpp_uncertain_mask")
FIELDS.update({k:(0,(1<<len(VPP_KEYS))-1) for k in VPP_MASK_FIELDS})
FIELDS.update(SCOT_FIELDS)
FIELDS.update(HUD_FIELDS)
BOOLEAN={'playing','ready','hdr','hardware_decoder_observed','protected','fixture','local_protection','source_error','vpp_secure_permission'}
PHASES={'native','trial','enhanced','bypass','error','ended'}
ACTIONS={'hold_native','pilot_spatial','keep_spatial','reduce_shader','hold_bypass'}
OUTCOMES={'applied','rejected','observed','pending','adapted'}
REQ={'session_id','seq','phase','profile_id','observations','ack'}
def validate(obj,index):
 if not isinstance(obj,dict) or set(obj)!=REQ:raise ValueError('Schema')
 sid=obj['session_id'];seq=obj['seq'];phase=obj['phase'];pid=obj['profile_id']
 if not isinstance(sid,str) or not re.fullmatch(r'[a-f0-9-]{36}',sid):raise ValueError('Session')
 if type(seq) is not int or not 1<=seq<=2**53-1 or not isinstance(phase,str) or phase not in PHASES:raise ValueError('Sequence')
 if pid is not None and (not isinstance(pid,str) or pid not in index):raise ValueError('Profile')
 obs=obj['observations']
 if not isinstance(obs,dict) or set(obs)-set(FIELDS)-BOOLEAN-{'source_codec'}:raise ValueError('Observation')
 vpp_fields=set(VPP_MASK_FIELDS)|{'vpp_secure_permission'}
 if vpp_fields & set(obs) and (not vpp_fields.issubset(obs) or
     any(type(obs[k]) is not int for k in VPP_MASK_FIELDS) or
     type(obs['vpp_secure_permission']) is not bool or obs.get('fixture') is not False):
  raise ValueError('VPP presence report')
 for k,v in obs.items():
  if v is None:continue
  if k=='source_codec':
   if not valid_codec_identifier(v):raise ValueError('Codec identifier')
   continue
  if k in BOOLEAN:
   if type(v) is not bool:raise ValueError('Boolean')
  else:
   a,b=FIELDS[k]
   if type(v) not in (int,float) or not math.isfinite(v) or not a<=v<=b:raise ValueError('Number')
 ack=obj['ack']
 if ack is not None:
  if not isinstance(ack,dict) or set(ack)!={'seq','action','result'} or type(ack['seq']) is not int or not 1<=ack['seq']<seq or not isinstance(ack['action'],str) or ack['action'] not in ACTIONS or not isinstance(ack['result'],str) or ack['result'] not in OUTCOMES:raise ValueError('Ack')
 return sid,seq,phase,pid,{k:v for k,v in obs.items() if v is not None},ack
class Feedback:
 def __init__(self,index,path,clock=time.monotonic):
  self.index=index;self.path=Path(path);self.clock=clock;self.states=OrderedDict()
  self.fidelity=load_fidelity()
  self.counts={'samples':0,'fixture_samples':0,'live_samples':0,'acks_applied':0,'acks_rejected':0,'acks_observed':0,'acks_pending':0,'acks_adapted':0,'fallbacks':0,'directives':0}
  self.last_write=-100;self.persisted=None
  try:
   a=json.loads(self.path.read_bytes())
   if a.get('schema')=='ape.ara.summary/1':
    for k in self.counts:
     v=a.get('counts',{}).get(k)
     if type(v) is int and 0<=v<=2**53-1:self.counts[k]=v
    self.persisted=a.get('last_observation')
  except (OSError,ValueError,TypeError):pass
 def expire(self,now):
  for k in list(self.states):
   if now-self.states[k]['seen']>90:del self.states[k]
 def ingest(self,obj):
  sid,seq,phase,pid,o,ack=validate(obj,self.index)
  now=self.clock();self.expire(now);old=self.states.get(sid)
  if old and seq<=old['seq']:raise RuntimeError('Stale sequence')
  if old and o.get('fixture',False)!=old['fixture']:raise ValueError('Fixture scope changed')
  if ack:
   if not old or old['issued'].get(ack['seq'])!=ack['action']:raise ValueError('Unknown directive')
   if o.get('fixture') is not True and ack['result']=='applied':raise ValueError('Companion observation cannot acknowledge application')
   if ack['seq'] not in old['acked'] or old['acked'][ack['seq']]!=ack['result']:
    self.counts['acks_'+ack['result']]+=1
    old['acked'][ack['seq']]=ack['result']
  p=self.index.get(pid,{}).get('continuity_policy',{})
  minimum=min(8000,int(p.get('warn_s',8)*500))
  fresh=o.get('sample_age_ms',120000)<=2000
  ready=o.get('ready') is True and o.get('playing') is True
  safe=fresh and ready and o.get('buffer_ms',0)>=minimum and o.get('available_ram_mib',0)>=384 and 0<=o.get('thermal_status',-1)<=2 and o.get('frames_delta',0)>0 and o.get('dropped_delta',1)==0 and o.get('hardware_decoder_observed') is True and o.get('hdr') is False and o.get('local_protection') is False and o.get('source_error') is False
  stable=(old.get('stable',0)+1 if old else 1) if safe else 0
  if phase in ('trial','enhanced') and not safe:action='reduce_shader'
  elif phase in ('trial','enhanced') and safe:action='keep_spatial'
  elif phase=='bypass':action='hold_bypass'
  elif phase=='native' and safe and stable>=4 and o.get('source_width',0)>0 and 1<=o.get('source_height',0)<=1080 and o.get('display_height',0)>=720:action='pilot_spatial'
  else:action='hold_native'
  # An incompatible instruction does not terminate the control loop. Select a
  # strictly simpler alternative; never repeat a failed graph in this session.
  failed=set(old.get('failed',[])) if old else set()
  if ack and ack['result']=='rejected':
   failed.add(ack['action']);self.counts['fallbacks']+=1
  if phase in ('error','ended'):action='hold_native'
  elif ack and ack['result']=='rejected':
   if ack['action'] in ('pilot_spatial','keep_spatial') and phase in ('trial','enhanced') and 'reduce_shader' not in failed:action='reduce_shader'
   else:action='hold_bypass' if phase in ('trial','enhanced','bypass') else 'hold_native'
  elif action in failed:
   action='hold_bypass' if phase in ('trial','enhanced','bypass') else 'hold_native'
  effective,measurement=evaluate(self.index,pid,o,old,now,stable)
  if effective['protect'] and phase in ('trial','enhanced') and action not in failed:action='reduce_shader' if 'reduce_shader' not in failed else 'hold_bypass'
  elif action=='pilot_spatial' and not effective['allow_spatial_pilot']:action='hold_native'
  # Above-panel reconstruction is not auto-authorized by an unmeasured pilot.
  ceiling=1080 if o.get('source_height',0)<=720 else 1440
  if phase in ('error','ended'):action='hold_native'
  # This credential belongs to ARA Companion, NOT an owned video renderer.
  # Live requests may report evidence and receive advice, never activate shaders.
  if o.get('fixture') is not True:
   action='hold_native'
   safe=False
   effective['control_scope']='ott_companion_observation'
   effective['allow_spatial_pilot']=False
   effective['candidate_max_height']=None
   effective['filters']={k:0.0 for k in ('denoise','sharpen','vibrance','contrast')}
   effective['shader_quality']=0
   effective['protect']=True
   effective['reasons']=list(dict.fromkeys(effective['reasons']+['no_verified_ott_effect_actuator']))
  else:effective['control_scope']='synthetic_fixture'
  effective['rea_plan']=evaluate_rea(pid,o,effective)
  effective['scot_observation']=summarize_scot(o)
  if effective['control_scope']=='ott_companion_observation':
   effective['vpp_probe_contract']='ape.vpp.presence/1'
   if all(k in o for k in VPP_MASK_FIELDS):
    effective['vpp_presence']={
      'namespaces':{k[4:-5]:[name for i,name in enumerate(VPP_KEYS) if o[k] & (1<<i)] for k in VPP_MASK_FIELDS},
      'secure_settings_permission':o['vpp_secure_permission'],
      'effect_verified':False
    }
  effective['crystal_fidelity']=resolve_fidelity(self.fidelity,o,effective['scot_observation'])
  effective['live_acceptance']=evaluate_live_acceptance(o,effective['scot_observation'],effective['frame_pacing'])
  effective['live_segment_continuity']=live_segments_unavailable(effective['control_scope'])
  effective['crystal_upscale_plan']=plan_crystal_upscale(o.get('source_width'),o.get('source_height'),o.get('source_fps'),o.get('sample_age_ms'),pid,effective['control_scope'],o.get('playing') is True,o.get('hdr'))
  effective['equivalent_uhd']=resolve_equivalent_uhd(pid,o,effective['scot_observation'])
  effective['adaptive_quality'],adaptive_state=detect_adaptive_quality(pid,o,effective['scot_observation'],effective['frame_pacing'],(old or {}).get('adaptive_state'),phase)
  observer_command=issue_observer(seq,phase,o,effective['adaptive_quality'])
  effective['adaptive_quality']['observer_control']=observer_command
  effective['adaptive_quality']['observer_receipt']=observer_receipt(o,ack,old,now)
  effective['source_intelligence']=describe_source(o,self.index,self.fidelity)
  if effective['control_scope']=='ott_companion_observation':
   effective['crystal_upscale_plan']['hud_preview']=preview_crystal_hud(effective['source_intelligence'],o.get('playing') is True)
  effective['neural']=neural_advice(o,effective['source_intelligence'])
  effective['native_perceptual_4k']=native_perceptual_advice(o,effective['source_intelligence'],effective['codec_policy'])
  self.counts['samples']+=1;self.counts['fixture_samples' if o.get('fixture') is True else 'live_samples']+=1;self.counts['directives']+=1
  last={'at_unix':int(time.time()),'profile_id':pid,'phase':phase,'fixture':o.get('fixture',False),'observations':o,'directive':action,'ack':ack,'effective_policy':effective}
  issued=dict(old['issued']) if old else {};acked=dict(old['acked']) if old else {}
  issued[seq]=action
  for k in sorted(issued)[:-8]:issued.pop(k,None);acked.pop(k,None)
  self.states[sid]={'seen':now,'seq':seq,'action':action,'stable':stable,'fixture':o.get('fixture',False),'issued':issued,'acked':acked,'ended':phase=='ended','failed':sorted(failed),'measurement':measurement,'adaptive_state':adaptive_state,'observer_command':observer_command}
  self.states.move_to_end(sid)
  while len(self.states)>64:self.states.popitem(last=False)
  self.persisted=last
  if now-self.last_write>=3 or phase in ('ended','error'):
   self.persist();self.last_write=now
  return {'schema':'ape.ara.directive/1','session_id':sid,'seq':seq,'action':action,'ttl_ms':2500,'max_processing_height':ceiling if o.get('fixture') is True else None,'shader_quality':0 if action=='pilot_spatial' else 1 if action=='keep_spatial' else 0,'source_locked':True,'reencode':False,'frame_interpolation':False,'safe_window':safe,'stable_samples':stable,'fixture':o.get('fixture',False),'native_ott_control':False,'fallback_action':'hold_native' if phase=='native' else 'hold_bypass','adaptation_required':bool(ack and ack['result']=='rejected'),'effective_policy':effective}
 def summary(self):
  self.expire(self.clock())
  return {'schema':'ape.ara.summary/1','counts':dict(self.counts),'active_sessions':sum(not v['ended'] for v in self.states.values()),'last_observation':self.persisted,'measurement_origin':'device_reported','native_ott_control':False}
 def persist(self):
  self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
  tmp=self.path.with_name('.'+self.path.name+'.'+secrets.token_hex(5))
  try:
   with tmp.open('x',encoding='utf8') as f:
    json.dump(self.summary(),f,allow_nan=False,separators=(',',':'));f.flush();os.fsync(f.fileno())
   os.replace(tmp,self.path)
  finally:tmp.unlink(missing_ok=True)
