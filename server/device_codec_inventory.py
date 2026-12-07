"""Pinned Android public-API capability declarations. No decoding or pixel actuation."""
import hashlib,json,math,re
from pathlib import Path
DEVICE_ID="xiaomi-mitv-afmu1-v816.0.25.6.13.1.uzfaatk"
SHA="73d10d63ff0aab97721a887975f7ec006605bd248d995ab85e1933323cda19f5"
RAW=Path(__file__).with_name("Device-Codec-Caps-MiTV-AFMU1.json").read_bytes()
if hashlib.sha256(RAW).hexdigest()!=SHA:raise ValueError("device capability inventory integrity")
DATA=json.loads(RAW)
if DATA["schema"]!="ape.decoder.capability.inventory/2" or DATA["model"]!="MiTV-AFMU1" or DATA["firmware"]!="V816.0.25.6.13.1.UZFAATK":raise ValueError("device capability inventory identity")
DECODERS={c["mime"]:c for c in DATA["codecs"] if c.get("hardware_accelerated") is True and c.get("software_only") is False and c.get("secure_required") is False and c["name"] in ("c2.amlogic.hevc.decoder","c2.amlogic.avc.decoder")}
if set(DECODERS)!={"video/hevc","video/avc"}:raise ValueError("hardware codec declarations absent")
HEVC_LEVELS=(30,60,63,90,93,120,123,150,153,156,180,183,186)
AVC_LEVELS={10:1,9:2,11:4,12:8,13:16,20:32,21:64,22:128,30:256,31:512,32:1024,40:2048,41:4096,42:8192,50:16384,51:32768,52:65536,60:131072,61:262144,62:524288}
AVC_ANDROID={66:1,77:2,100:8,110:16}
def summary():
    hevc=DECODERS["video/hevc"];avc=DECODERS["video/avc"]
    def profile(c,p):
        q=[v for v in c["format_queries"] if v["profile"]==p]
        return {"tested":len(q),"declared_supported":sum(v["format_supported"] is True for v in q)}
    return {"schema":"ape.device.codec.capabilities/1","device_capability_id":DEVICE_ID,"model":DATA["model"],"firmware":DATA["firmware"],
            "evidence_sha256":SHA,"scope":DATA["scope"],"live_device_binding_verified":False,"actual_decode_tested":False,
            "hevc_main10":profile(hevc,2),"avc_high10":profile(avc,16),"avc_high":profile(avc,8),
            "hevc_main10_android_level_pairs":[p for p in hevc["profile_levels"] if p["profile"]==2],
            "max_declared_bitrate_bps":{k:v["bitrate_max_bps"] for k,v in DECODERS.items()},
            "aisr":{"last_ui_observation":"enabled","scope":"previous_official_settings_inspection","per_frame_execution_verified":False}}
def result(status,reason,decoder=None,query=None):
    return {"status":status,"reason":reason,"decoder":decoder,"matched_format_query":query,
            "actual_decode_verified":False,"live_device_binding_verified":False}
def check(v,kind):
    # This probe covers nonsecure SDR. It cannot authorize HDR or protected media.
    if v.get("dynamic_range")!="SDR":return result("NOT_TESTED","non_sdr_scope")
    codec=v["codec"].strip().lower()
    mime=None;profile=None;level=None;tier=None
    if kind in ("hvc1_main10","hev1_main10","hevc_other","hevc_main10_native"):
        mime="video/hevc"
        m=re.fullmatch(r"(?:hvc1|hev1)[.]([12])[.][0-9a-f]{1,8}[.]([lh])([0-9]{1,3})(?:[.][0-9a-f]{1,2}){0,6}",codec)
        if m:profile=int(m[1]);tier=m[2];level=int(m[3])
        elif v.get("profile_verified") is True and type(v.get("profile_idc")) is int and v["profile_idc"] in (1,2):
            profile=v["profile_idc"];level=v.get("level_idc");tier=v.get("tier")
        if tier not in ("l","h") or level not in HEVC_LEVELS:return result("NOT_TESTED","missing_or_unknown_hevc_profile_level_tier")
        required=1<<(2*HEVC_LEVELS.index(level)+(tier=="h"))
    elif kind=="avc":
        mime="video/avc"
        m=re.fullmatch(r"(?:avc1|avc3)[.]([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})",codec)
        if m:profile=AVC_ANDROID.get(int(m[1],16));level=int(m[3],16)
        elif v.get("profile_verified") is True:profile=AVC_ANDROID.get(v.get("profile_idc"));level=v.get("level_idc")
        if profile is None or level not in AVC_LEVELS:return result("NOT_TESTED","missing_or_unknown_avc_profile_level")
        required=AVC_LEVELS[level]
    else:return result("NOT_TESTED","codec_outside_inventory")
    c=DECODERS[mime];name=c["name"]
    if not any(p["profile"]==profile and p["level"]>=required for p in c["profile_levels"]):
        return result("DECLARED_UNSUPPORTED","profile_level_not_declared",name)
    if not c["bitrate_min_bps"]<=v["bitrate_mbps"]*1000000<=c["bitrate_max_bps"]:
        return result("DECLARED_UNSUPPORTED","outside_declared_bitrate_range",name)
    # Only observed grid coordinates; exact fractional NTSC rates may match
    # their measured nominal integer ceiling. Do not extrapolate other modes.
    fps=v["fps"]
    q=next((q for q in c["format_queries"] if q["profile"]==profile and q["width"]==v["width"] and q["height"]==v["height"] and 0<=q["fps"]-fps<=.061),None)
    if q is None:return result("NOT_TESTED","geometry_or_rate_not_in_grid",name)
    if q["format_supported"] is not True:
        return result("DECLARED_UNSUPPORTED" if q["format_supported"] is False else "NOT_TESTED","format_query_not_supported",name,q)
    return result("DECLARED_SUPPORTED","public_api_profile_level_and_grid_match",name,q)
