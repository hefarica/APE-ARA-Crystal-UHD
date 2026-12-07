"""Pure per-observation policy evaluation. No media reads, transcoding or invented evidence."""
import math,hashlib,json
from time import perf_counter_ns
from frame_pacing import evaluate as evaluate_pacing
import re
MIB=1048576
def classify_codec(codec):
 if not codec:return 'unknown'
 c=codec.lower()
 if re.fullmatch(r'hvc1\.2\.[0-9a-f]+\.[lh][0-9]+(?:\.[0-9a-f]+)*',c):return 'hvc1_main10'
 if re.fullmatch(r'hev1\.2\.[0-9a-f]+\.[lh][0-9]+(?:\.[0-9a-f]+)*',c):return 'hev1_main10'
 if re.fullmatch(r'av01\.[0-9]\.[0-9]{2}[mh]\.10(?:\.[0-9a-z]+)*',c):return 'av1_10bit'
 if c.startswith(('hvc1','hev1')):return 'hevc_other'
 if c.startswith(('dvh1','dvhe','dav1')):return 'dolby_vision_preserve'
 if c.startswith('av01'):return 'av1_other'
 if c.startswith(('vp09','vp9')):return 'vp9'
 if c.startswith(('avc1','avc3')):return 'avc'
 return 'other_native'

def evaluate(index,pid,obs,old,now,stable):
 start=perf_counter_ns()
 # Resolution of the observed source is not a declaration of an APE emulation tier.
 assigned=pid in index
 reference=pid if assigned else 'P5'
 # A transport/session observation does not identify an APE media profile.
 # The common conservative reference is only used to calculate advisory limits.
 pid=pid if assigned else None
 v=index[reference];p=v['crystal_realtime_policy'];cp=v['continuity_policy']
 b=obs.get('buffer_ms');ram=obs.get('available_ram_mib');w=obs.get('source_width');h=obs.get('source_height')
 prev=(old or {}).get('measurement')
 slope=None
 if b is not None and prev and prev.get('buffer_ms') is not None:
  dt=now-prev['monotonic']
  if .1<=dt<=8:
   val=(b-prev['buffer_ms'])/1000/dt
   if -2<=val<=8:slope=val
 br=obs.get('source_bitrate_mbps');bytes_=obs.get('transfer_bytes');ms=obs.get('transfer_ms')
 # Window-average delivered bytes are not a link-capacity measurement.
 rate=bytes_*8/(ms*1000) if bytes_ is not None and ms and ms>0 else None
 coverage=rate/br if rate is not None and br else None
 drain=max(0.,-(slope or 0))
 eta=b/1000/drain if b is not None and drain>.05 else None
 warning=min(8000,int(cp['warn_s']*500))
 reason=[]
 if not assigned:reason.append('profile_unassigned')
 if b is None or b<warning:reason.append('buffer_low_or_unknown')
 if eta is not None and eta<=cp['prediction_horizon_s']:reason.append('buffer_declining')
 if ram is None or ram<p['min_ram_mib']:reason.append('memory_low_or_unknown')
 if obs.get('thermal_status',-1) not in range(p['max_thermal_pilot']+1):reason.append('thermal_high_or_unknown')
 if obs.get('sample_age_ms',120000)>2000:reason.append('stale')
 if obs.get('local_protection') is not False:reason.append('local_protection')
 if obs.get('source_error') is not False:reason.append('source_error')
 if obs.get('hdr') is not False or obs.get('protected') is not False:reason.append('hdr_or_protection_unknown')
 if obs.get('hardware_decoder_observed') is not True:reason.append('decoder_unknown')
 if not (w and h):reason.append('source_unknown')
 if obs.get('ready') is not True or obs.get('playing') is not True:reason.append('not_playing')
 if obs.get('frames_delta',0)<=0 or obs.get('dropped_delta',1)>0:reason.append('frame_risk')
 # No evidence of GPU completion means at most a low-cost pilot. CPU submission time is not GPU time.
 memory_budget=int(min(p['max_texture_budget_mib'],max(0.,((ram or 0)-p['system_reserve_mib'])*p['gpu_fraction_of_available']))*MIB)
 ceiling=1080 if (h or 0)<=720 else 1440
 # Never claim this is physical panel resolution. Geometry remains locally bounded.
 band=next(z for z in p['bands'] if (h or 0)<=z['max_source_height'])
 allowed=not reason and stable>=p['stable_windows_pilot'] and bool(h and h<=1080)
 filters={k:band[k] if allowed else 0.0 for k in ('denoise','sharpen','vibrance','contrast')}
 result={'schema':'ape.crystal.effective/1','revision':p['revision'],'profile_id':pid,
 'policy_sha256':hashlib.sha256(json.dumps(p,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
 'profile_assigned':assigned,'policy_reference_profile':reference,'advisory_only':True,
 'buffer_slope':slope,'time_to_empty_s':eta,'delivered_mbps':rate,'delivered_to_source_ratio':coverage,
 'buffer_target_s':min(cp['target_s'],min(cp['compressed_buffer_cap_mib'],max(0.,(ram-192)*.30))*MIB*8/(br*1e6)) if assigned and br and ram is not None else None,
 'protect':bool(reason),'reasons':reason,'allow_spatial_pilot':allowed,'candidate_max_height':ceiling if assigned and w and h else None,
 'texture_budget_bytes':memory_budget,'filters':filters,'shader_quality':0,
 'source_locked':True,'no_reencode':True,'native_ott_control':False,
 'control_interval_ms':p['local_control_interval_ms'],'ttl_ms':p['directive_ttl_ms'],
 'calculation_us':round((perf_counter_ns()-start)/1000,3)}
 codec=v['native_codec_policy'];observed=obs.get('source_codec')
 result['codec_policy']={'revision':codec['revision'],'observed_codec':observed,'classification':classify_codec(observed),
   'preferred_order':codec['preferred_order'],'native_source_locked':True,'no_reencode':True,
   'change_active_source':False,'native_ott_control':False,'evidence':'device_reported_metadata' if observed else 'unknown'}
 result['frame_pacing']=evaluate_pacing(v['frame_pacing_policy'],obs)
 return result,{'buffer_ms':b,'monotonic':now}
