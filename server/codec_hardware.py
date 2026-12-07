"""Additive codec and vendor AI-SR preferences; no device actuation or media access."""
import math,re

REVISION="6.0.3"
ORDER=("hvc1_main10","hev1_main10","avc","hevc_other","av1_10bit","av1_other","vp9","other_native")
# These are profile capabilities, not quality scores or permission to re-encode.
AVC_PROFILES={110:("high10",10,4),100:("high",8,3),77:("main",8,2),66:("baseline",8,1)}
def numeric(v,lo,hi):
    return type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi

def avc_detail(codec):
    if not isinstance(codec,str):return None
    m=re.fullmatch(r"(?:avc1|avc3)[.]([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})",codec.lower())
    if not m:return None
    profile,constraint,level=(int(x,16) for x in m.groups())
    info=AVC_PROFILES.get(profile)
    return {"profile_idc":profile,"constraint_flags":constraint,"level_idc":level,
            "profile":info[0] if info else "other_or_unknown",
            "profile_max_bit_depth":info[1] if info else None,
            "rank":info[2] if info else 0,
            "actual_bit_depth_verified":False,"higher_level_is_quality_proof":False}

def preference():
    return {"schema":"ape.codec.hardware.preference/1","revision":REVISION,
            "preferred_order":list(ORDER),"fallback_after_hevc_main10":"avc",
            "avc_profile_preference":["high10_if_hardware_verified","high","main","baseline"],
            "selection_constraints":["same_verified_source","offered_native_variant","hardware_compatible",
               "sustainable","preserve_resolution_cadence_bitrate_dynamic_range","preserve_dolby_vision"],
            "preserve_source_lock":True,"no_reencode":True,"native_ott_control":False,
            "vendor_aisr":{"role":"additive_hardware_assistance","preferred_when_supported_and_enabled":True,
               "preserve_canary_and_all_profiles":True,"do_not_stack_unverified_processing":True,
               "requires_compatible_output_and_no_visual_or_continuity_regression":True,
               "state_from_live_device":"not_reported","per_frame_execution_verified":False,
               "remote_actuation_authorized":False}}

def evaluate_codec(legacy,observed,classification):
    p=preference()
    return {"revision":REVISION,"historical_revision":legacy["revision"],
            "historical_preferred_order":list(legacy["preferred_order"]),
            "observed_codec":observed,"classification":classification,
            "avc_detail":avc_detail(observed) if classification=="avc" else None,
            "preferred_order":p["preferred_order"],"fallback_after_hevc_main10":"avc",
            "avc_profile_preference":p["avc_profile_preference"],
            "selection_constraints":p["selection_constraints"],
            "native_source_locked":True,"no_reencode":True,"change_active_source":False,
            "native_ott_control":False,"selection_status":"await_verified_offered_variants",
            "evidence":"device_reported_metadata" if observed else "unknown"}

def rank_variants(variants,reference,classify):
    """Rank explicitly supplied, verified native alternatives before playback only.
    No candidate is admitted from a codec label, filename, or unsupported hardware alone.
    """
    if not isinstance(reference,dict) or reference.get("active") is not False:return []
    source=reference.get("source_id")
    fields=("width","height","fps","bitrate_mbps")
    if not isinstance(source,str) or not source or not all(numeric(reference.get(k),.001,16384) for k in fields):return []
    dr=reference.get("dynamic_range")
    if not isinstance(dr,str) or not dr:return []
    if not isinstance(variants,list) or len(variants)>256:return []
    candidates=[]
    for v in variants:
        if not isinstance(v,dict) or v.get("source_id")!=source or v.get("dynamic_range")!=dr:continue
        if not all(v.get(k) is True for k in ("offered_native","metadata_verified","hardware_compatible","sustainable")):continue
        if not all(numeric(v.get(k),reference[k],16384) for k in fields):continue
        codec=v.get("codec")
        if not isinstance(codec,str) or not codec:continue
        kind=classify(codec)
        # Do not replace Dolby Vision with another signal format.
        if dr.lower() in ("dolby_vision","dovi","dv") and kind!="dolby_vision_preserve":continue
        if kind not in ORDER and kind!="dolby_vision_preserve":continue
        avc=avc_detail(codec) if kind=="avc" else None
        profile=avc["rank"] if avc else 0
        # Resolution and cadence are preserved by the admission gate; higher
        # bitrate/profile do not establish independently measured quality.
        priority=-1 if kind=="dolby_vision_preserve" else ORDER.index(kind)
        candidates.append((priority,-v["width"]*v["height"],-v["fps"],-profile,-v["bitrate_mbps"],codec,v))
    candidates.sort(key=lambda r:r[:-1])
    return [x[-1] for x in candidates]
