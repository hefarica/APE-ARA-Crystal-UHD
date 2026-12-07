"""Additive codec and vendor AI-SR preferences; no device actuation or media access."""
import math,re
from device_codec_inventory import DEVICE_ID,summary as capability_summary,check as device_check

REVISION="6.0.5"
ORDER=("hvc1_main10","hev1_main10","hevc_main10_native","avc","hevc_other","av1_10bit","av1_other","vp9","other_native")
# These are profile capabilities, not quality scores or permission to re-encode.
AVC_PROFILES={110:("high10",10,4),100:("high",8,3),77:("main",8,2),66:("baseline",8,1)}
def numeric(v,lo,hi):
    return type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi

# Source aliases are recognized only as families, never as proof of Main 10.
HEVC_ALIASES=("hevc","h265","h.265","h-265","h 265","hvc1","hev1",
              "video/hevc","video/h265","video/h.265","mpeg-h part 2","mpeg-h hevc",
              "hevc main 10","h.265 main 10","h265 main10","hevc main10")
AVC_ALIASES=("avc","h264","h.264","h-264","h 264","video/avc","video/h264","video/h.264","avc1","avc3")
def codec_text(codec):
    return codec.strip().lower() if isinstance(codec,str) and len(codec)<=96 else ""
def is_hevc_alias(codec):
    c=codec_text(codec)
    return c in HEVC_ALIASES or bool(re.fullmatch(r"(?:c2|omx)[.][a-z0-9]+[.](?:hevc|h265)[.]decoder(?:[.]secure)?",c))
def is_avc_alias(codec):
    c=codec_text(codec)
    return c in AVC_ALIASES or bool(re.fullmatch(r"(?:c2|omx)[.][a-z0-9]+[.](?:avc|h264)[.]decoder(?:[.]secure)?",c))
def valid_codec_identifier(codec):
    if not isinstance(codec,str) or not 1<=len(codec)<=96:return False
    return bool(re.fullmatch(r"[A-Za-z0-9.]{1,96}",codec)) or is_hevc_alias(codec) or is_avc_alias(codec)
def is_bare_hevc(codec):
    # Decoder name is not a stream codec; do not promote it to a source variant.
    return codec_text(codec) in HEVC_ALIASES
def classify_codec(codec):
    c=codec_text(codec)
    if not c:return "unknown"
    if re.fullmatch(r"hvc1[.]2[.][0-9a-f]{1,8}[.][lh][0-9]{1,3}(?:[.][0-9a-f]{1,2}){0,6}",c):return "hvc1_main10"
    if re.fullmatch(r"hev1[.]2[.][0-9a-f]{1,8}[.][lh][0-9]{1,3}(?:[.][0-9a-f]{1,2}){0,6}",c):return "hev1_main10"
    if re.fullmatch(r"av01[.][0-9][.][0-9]{2}[mh][.]10(?:[.][0-9a-z]+)*",c):return "av1_10bit"
    if c.startswith(("dvh1","dvhe","dav1")):return "dolby_vision_preserve"
    if c.startswith(("hvc1","hev1")) or is_hevc_alias(codec):return "hevc_other"
    if c.startswith("av01"):return "av1_other"
    if c.startswith(("vp09","vp9")):return "vp9"
    if c.startswith(("avc1","avc3")) or is_avc_alias(codec):return "avc"
    return "other_native"
def family_detail(codec,kind):
    if kind in ("hvc1_main10","hev1_main10","hevc_other"):
        c=codec_text(codec)
        declared=kind in ("hvc1_main10","hev1_main10")
        return {"family":"HEVC/H.265","source_identifier":codec,"main10_label_declared":declared,
                "main10_metadata_verified":False,"preferred_variant_search_patterns":["hvc1.2.*","hev1.2.*"],
                "codec_relabeling":False,"decoder_name_only":c.startswith(("c2.","omx."))}
    if kind=="avc":
        return {"family":"AVC/H.264","source_identifier":codec,"codec_relabeling":False}
    return None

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
            "hevc_aliases":list(HEVC_ALIASES),"hevc_main10_search_patterns":["hvc1.2.*","hev1.2.*"],
            "hevc_generic_main10_requires_verified_profile_idc":2,
            "preserve_exact_source_codec_identifier":True,"wildcard_is_search_not_codec_string":True,
            "registered_device_capabilities":[capability_summary()],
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
            "normalized_family":family_detail(observed,classification),
            "hevc_main10_search_patterns":p["hevc_main10_search_patterns"],
            "registered_device_capability_ids":[DEVICE_ID],"live_device_inventory_binding_verified":False,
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
        if kind=="hevc_other" and is_bare_hevc(codec) and v.get("profile_verified") is True and type(v.get("profile_idc")) is int and v["profile_idc"]==2:
            # A generic native HEVC (e.g. TS) may really be Main 10 without an MP4
            # sample-entry codec string. Retain the original identifier.
            kind="hevc_main10_native"
        if kind in ("hvc1_main10","hev1_main10") and v.get("profile_verified") is True and v.get("profile_idc")!=2:continue
        if codec_text(codec).startswith(("c2.","omx.")):continue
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


def plan_variants(req):
    """Bounded, pure control-plane query; caller-supplied attestations only."""
    if not isinstance(req,dict) or set(req) not in ({"reference","variants"},{"reference","variants","device_capability_id"}):raise ValueError("codec plan schema")
    device_id=req.get("device_capability_id")
    if device_id is not None and device_id!=DEVICE_ID:raise ValueError("unknown device capability inventory")
    ref=req["reference"];vs=req["variants"]
    common={"source_id","width","height","fps","bitrate_mbps","dynamic_range"}
    required=common|{"id","codec","offered_native","metadata_verified","hardware_compatible","sustainable"}
    optional={"profile_verified","profile_idc","level_idc","tier"}
    ident=lambda x:isinstance(x,str) and bool(re.fullmatch(r"[A-Za-z0-9_.-]{1,96}",x))
    if not isinstance(ref,dict) or set(ref)!=common|{"active"} or not ident(ref.get("source_id")) or type(ref.get("active")) is not bool:raise ValueError("reference")
    if not isinstance(vs,list) or len(vs)>64:raise ValueError("variants")
    seen=set()
    for v in vs:
        if not isinstance(v,dict) or required-set(v) or set(v)-required-optional:raise ValueError("variant fields")
        if not ident(v["id"]) or v["id"] in seen or not ident(v["source_id"]) or not valid_codec_identifier(v["codec"]):raise ValueError("variant identifier")
        if any(type(v[k]) is not bool for k in ("offered_native","metadata_verified","hardware_compatible","sustainable")):raise ValueError("attestation")
        if "profile_verified" in v and type(v["profile_verified"]) is not bool:raise ValueError("profile flag")
        if "profile_idc" in v and (type(v["profile_idc"]) is not int or not 0<=v["profile_idc"]<=255):raise ValueError("profile idc")
        if "level_idc" in v and (type(v["level_idc"]) is not int or not 1<=v["level_idc"]<=255):raise ValueError("level idc")
        if "tier" in v and v["tier"] not in ("l","h"):raise ValueError("tier")
        seen.add(v["id"])
    for v in [ref]+vs:
        if not all(numeric(v.get(k),1,16384) and int(v[k])==v[k] for k in ("width","height")) or not numeric(v.get("fps"),1,240) or not numeric(v.get("bitrate_mbps"),.001,10000):raise ValueError("geometry")
        if v.get("dynamic_range") not in ("SDR","HDR","HDR10","HDR10+","HLG","dolby_vision","dovi","dv"):raise ValueError("range")
    ranked=rank_variants(vs,ref,classify_codec)
    declarations={}
    if device_id is not None:
        declarations={v["id"]:device_check(v,classify_codec(v["codec"])) for v in vs}
        ranked=[v for v in ranked if declarations[v["id"]]["status"]=="DECLARED_SUPPORTED"]
    return {"schema":"ape.codec.plan/1","revision":REVISION,
            "scope":"caller_attested_native_variants_preplayback_only","ordered_variant_ids":[v["id"] for v in ranked],
            "device_capability_id":device_id,"device_capability_checks":declarations,"live_device_binding_verified":False,
            "recommended_variant_id":ranked[0]["id"] if ranked else None,
            "preferred_search_patterns":["hvc1.2.*","hev1.2.*"],"codec_relabeling":False,
            "no_reencode":True,"source_locked":True,"change_active_source":False,
            "native_ott_control":False,"actual_variant_selected":False,
            "server_verified_source_metadata":False}
