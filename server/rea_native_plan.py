"""REA 3.7: additive evidence-first planner for OTT native.
No source requests, encoders, display mutations or external player.
Historical reference recipes are NOT operational commands.
"""
import math,json,hashlib
from time import perf_counter_ns

REVISION="3.7.0"
MIB=1048576
TIERS={
 "T0":{"source_px":[7680,4320],"intent":"preserve","reference_output_px":[7680,4320]},
 "T1":{"source_px":[7680,4320],"intent":"preserve","reference_output_px":[7680,4320]},
 "T1.5_6K":{"source_px":[5760,3240],"intent":"reference_8k_to_6k","reference_output_px":[5760,3240]},
 "T2":{"source_px":[3840,2160],"intent":"preserve","reference_output_px":[3840,2160]},
 "T3":{"source_px":[3840,2160],"intent":"deblock_dering_if_measured","reference_output_px":[3840,2160]},
 "T4":{"source_px":[2560,1440],"intent":"spatial_reconstruction","reference_output_px":[3840,2160]},
 "T5":{"source_px":[1920,1080],"intent":"progressive_spatial","reference_output_px":[3840,2160]},
 "T6":{"source_px":[1920,1080],"intent":"interlaced_restore","reference_output_px":[3840,2160]},
 "T7":{"source_px":[1280,720],"intent":"spatial_reconstruction","reference_output_px":[3840,2160]},
 "T8":{"source_px":[[720,480],[720,576]],"intent":"restore_aspect","reference_output_px":[3840,2160]}
}
# From the supplied white paper: documentary values, never emitted as native settings.
RECIPES={
 "AXN_D1":{"profile_claim":"P4","tier_claim":"T5","source_claims":[[1280,720],[1920,1080]],"fps_claims":[25,30],"denoise":"hqdn3d=2:1.5:3:2.5","unsharp":"unsharp=3:3:0.25:3:3:0","interpolation_claims":[30,60,120],"buffer_target_ms":8000,"prefetch_requested":15,"parallel_requested":15,"downloads_requested":8},
 "SPORTS_D5":{"fps_intent":60,"denoise_intent":"low","buffer_target_ms":8000,"prefetch_requested":20,"parallel_requested":20,"downloads_requested":12,"reserve_seconds":[8,12]},
 "VELOCITY_D7":{"conditional_source_fps":50,"interpolation":False,"denoise_intent":"off","buffer_target_ms":10000,"prefetch_requested":25,"parallel_requested":25,"downloads_requested":16,"reserve_seconds":[10,15]}
}
# This table is a lab verdict, not a hardware capability. Exact source heights only.
LAB_SINGLE_PASS={288,330,360,480,576,720}
REFERENCE_SCOPE="laboratory_only"
def valid_number(x,low,high):
 return type(x) in (int,float) and math.isfinite(x) and low<=x<=high
def digest(value):
 return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()
def classify(w,h):
 # Dimensions alone cannot resolve scan, artifact class, DV or true/native detail.
 if not all(type(x) is int and 1<=x<=16384 for x in (w,h)):return []
 if [w,h]==[7680,4320]:return ["T0","T1"]
 if [w,h]==[5760,3240]:return ["T1.5_6K"]
 if [w,h]==[3840,2160]:return ["T2","T3"]
 if [w,h]==[2560,1440]:return ["T4"]
 if [w,h]==[1920,1080]:return ["T5","T6"]
 if [w,h]==[1280,720]:return ["T7"]
 if h<=576 and w<=1024:return ["T8"]
 return []
def evaluate_rea(pid,obs,continuity):
 started=perf_counter_ns()
 fresh=valid_number(obs.get("sample_age_ms"),0,2000)
 fixture=obs.get("fixture") is True
 def get(k,lo,hi):
  x=obs.get(k)
  return x if fresh and valid_number(x,lo,hi) else None
 w,h=get("source_width",1,16384),get("source_height",1,16384)
 sw,sh=get("display_width",1,16384),get("display_height",1,16384)
 # Integral dimensions only, no rounding invented measurements.
 source=[int(w),int(h)] if w is not None and h is not None and int(w)==w and int(h)==h else None
 display=[int(sw),int(sh)] if sw is not None and sh is not None and int(sw)==sw and int(sh)==sh else None
 fps,hz=get("source_fps",1,240),get("display_hz",1,1000)
 br=get("source_bitrate_mbps",0.001,10000)
 ram=get("available_ram_mib",0,1048576)
 buf=get("buffer_ms",0,900000)
 cadence="unknown"
 if fps is not None and hz is not None:
  r=hz/fps
  cadence="integer_multiple" if round(r)>=1 and abs(r-round(r))<=0.0001 else "display_below_source" if hz<fps else "noninteger"
 scan=None # OTT does not expose this through the companion contract.
 tiers=classify(*source) if source else []
 # No 6K processing of a true 8K source. Source stays original even if the
 # physical screen must scale it for presentation. These are distinct scopes.
 if source and (source[0]>=3840 or source[1]>=2160):
  spatial="source_preserve"
 elif source and source[1] in LAB_SINGLE_PASS:
  spatial="single_pass_lab_candidate"
 elif source:
  spatial="source_preserve_pending_quality"
 else:spatial="source_unknown"
 thermal=get("thermal_status",0,6)
 protect=bool(continuity.get("protect",True))
 if ram is None or ram<384 or thermal is None or thermal>=3 or buf is None or buf<3000:protect=True
 # Only a fresh, known bitrate yields byte requirements; not measured occupancy.
 targets={k:round(br*v["buffer_target_ms"]/8000,3) if br is not None else None for k,v in RECIPES.items()}
 # 20% margin is a proposed budget, not measured execution speed.
 budget=round(800/fps,4) if fps is not None else None
 d={
 "schema":"ape.rea.native.plan/1","revision":REVISION,"scope":"synthetic_fixture" if fixture else "ott_companion_observation",
 "reference_catalog_sha256":digest({"tiers":TIERS,"recipes":RECIPES}),
 "profile_id":pid,"source_tier_candidates":tiers,"selected_tier":None,"content_recipe":None,
 "source_observation":{"dimensions_px":source,"fps":fps,"scan":scan,"bitrate_mbps":br,"codec":obs.get("source_codec") if fresh else None,"hdr":obs.get("hdr") if fresh else None,"protected":obs.get("protected") if fresh else None,"evidence":"device_reported" if fresh and any(x is not None for x in (source,fps,br,obs.get("source_codec"),obs.get("hdr"),obs.get("protected"))) else "stale_or_missing"},
 "presentation_observation":{"dimensions_px":display,"refresh_hz":hz,"cadence_relation":cadence,"requested_mode":None},
 "spatial":{"reference_intent":spatial,"execution":"native_only","intermediate_px":None,"applied_filters":[],"external_actuator_verified":False,"reference_supersampling":"laboratory_only","aisr":"not_verifiable","no_source_downscale":True},
 "temporal":{"preserve_source_timestamps":True,"interpolation":False,"force_cfr":False,"velocity_50_compatible":True if fps==50 and cadence=="integer_multiple" else False if fps is not None and hz is not None else None,"scan_verified":False,"frame_period_ms":round(1000/fps,4) if fps else None},
 "transport":{"buffer_observed_ms":buf,"estimated_reference_buffer_mb":targets,"additional_provider_connections":0,"actual_prefetch":None,"actual_parallel_downloads":None,"do_not_override_continuity":True},
 "budget":{"optional_frame_budget_ms":budget,"available_ram_mib":ram,"thermal":thermal,"protection":protect,"gpu_timing_ms":None,"recovery_hysteresis_s":30,"watchdog_actuator_verified":False},
 "receipt":{"requested":"evaluate_rea","resolved":"hold_native","applied_operations":[],"status":"observed_only","reason":"no_verified_ott_effect_actuator"},
 "source_locked":True,"no_reencode":True,"native_ott_control":False,"tv_settings_write":False
 }
 d["calculation_us"]=round((perf_counter_ns()-started)/1000,3)
 return d
