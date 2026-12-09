"""Source-aware LAB 9.5 planner: fija candidatos y emite el visto bueno (autorizacion).

El visto bueno del planificador (`authorization`) es la autoridad para autorizar la
ejecucion del candidato. La ejecucion real la realiza el actuador/APK y debe
acreditarse aparte: `execution_authorized` es cierto cuando el plan esta autorizado
y el ambito tiene un ejecutor admisible. `apply_authorized` sigue siendo falso: el
VPS no procesa video. En `ott_companion_observation` el visto bueno existe pero la
ejecucion queda bloqueada por falta de actuador verificado sobre OTT; no se
convierte en efecto declarado.
"""
import json,math,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
POLICY=json.loads((ROOT/"crystal-upscale-runtime.json").read_bytes())
BASE=json.loads((ROOT/"omega-visual-manifest.json").read_bytes())
IDS={f"P{i}{suffix}" for i in range(6) for suffix in ("",".5")}
if POLICY["schema"]!="ape.crystal.upscale.runtime/1" or set(POLICY["profiles"])!=IDS or set(BASE["profiles"])!=IDS:
    raise ValueError("runtime profile binding")
if hashlib.sha256((ROOT/"omega-visual-manifest.json").read_bytes()).hexdigest()!=POLICY["historical_manifest_sha256"]:
    raise ValueError("historical manifest drift")
if not POLICY["synthetic_reconstruction_required"] or not POLICY["never_downscale_source"] or not POLICY["no_reencode"]:
    raise ValueError("runtime invariant")

def finite(v,lo,hi):
    return type(v) in (int,float) and math.isfinite(v) and lo<=v<=hi

def geometry(w,h,cw,ch):
    """Strict no-downscale, aspect-preserving proposal; raster must later be measured."""
    if w>h: pass
    elif h>w: cw,ch=ch,cw
    scale=min(cw/w,ch/h)
    if scale<=1: return None
    ow=int(math.floor(w*scale+1e-7))
    oh=int(math.floor(h*scale+1e-7))
    if ow<w or oh<h or (ow==w and oh==h): return None
    return [ow,oh],[cw,ch]

def estimate_bytes(w,h,ow,oh,bpp=4):
    return math.ceil((w*h+2*ow*oh)*bpp*1.125)+16*1024*1024

def hud_preview(source_intelligence,playing):
    """Fresh OTT label can guide conditional planning, never certify source or pixels."""
    out={"schema":"ape.crystal.upscale.hud-preview/1",
         "scope":"conditional_ott_hud_not_decoded_geometry",
         "state":"HUD_UNAVAILABLE","source_height_label":None,
         "nominal_fps_label":None,"ordered_canvas_candidates":[],
         "decoded_geometry_verified":False,"profile_assigned":False,
         "active_target":None,"apply_authorized":False}
    if not playing or not isinstance(source_intelligence,dict):return out
    hud=source_intelligence.get("hud")
    if not isinstance(hud,dict) or hud.get("scope")!="ott_visible_hud_label_not_decoder_measurement":return out
    h=hud.get("height_label")
    if type(h) is not int or not 100<=h<=4320 or not finite(hud.get("age_ms"),0,3000):return out
    if hud.get("interlaced_label") is not False:
        out["state"]="INTERLACED_OR_UNKNOWN";return out
    out["source_height_label"]=h
    if finite(hud.get("nominal_fps_label"),1,240):out["nominal_fps_label"]=hud["nominal_fps_label"]
    targets=next((x["targets"] for x in POLICY["source_height_routes"] if h<=x["max_short_side"]),[[7680,4320]])
    out["ordered_canvas_candidates"]=[list(px) for px in targets if px[1]>h]
    out["state"]="CONDITIONAL_CANDIDATES" if out["ordered_canvas_candidates"] else "NO_LARGER_LABEL_TARGET"
    return out

def plan(w,h,fps,age,profile,scope,playing=False,hdr=None):
    if scope not in ("ott_companion_observation","owned_external_renderer","synthetic_fixture"):
        raise ValueError("scope")
    result={"schema":"ape.crystal.upscale.plan/1","revision":POLICY["revision"],
            "lab_sha256":POLICY["lab_sha256"],"scope":scope,"profile_id":profile if profile in IDS else None,
            "source_px":None,"source_fps":None,"ordered_targets":[],"active_target":None,
            "synthetic_required":True,"apply_authorized":False,"execution_authorized":False,"source_locked":True,"reencode":False,
            "display_change_authorized":False,"continuity":{"additional_drops":0,"additional_freezes":0,"additional_underruns":0,"additional_interruptions":0},
            "state":"SOURCE_UNKNOWN","reasons":[]}
    if not finite(age,0,2000):
        result.update(state="STALE",reasons=["stale_or_missing_source_observation"]);return result
    if type(w) is not int or type(h) is not int or not 1<=w<=16384 or not 1<=h<=16384:
        result["reasons"]=["decoded_source_geometry_unavailable"];return result
    result["source_px"]=[w,h]
    if finite(fps,1,240):result["source_fps"]=fps
    short=min(w,h)
    targets=next((x["targets"] for x in POLICY["source_height_routes"] if short<=x["max_short_side"]),[[7680,4320]])
    for cw,ch in targets:
        g=geometry(w,h,cw,ch)
        if g is None:continue
        px,canvas=g
        result["ordered_targets"].append({"target_canvas_px":canvas,"candidate_active_px":px,
            "estimated_effect_bytes":estimate_bytes(w,h,*px,bpp=8 if hdr is True else 4),
            "estimate_color_depth":"8B_hdr" if hdr is True else "4B_sdr_lower_bound",
            "required_renderer_evidence":"completed_synthetic_raster_and_same_session_continuity",
            "state":"UNEVALUATED"})
    reasons=[]
    if not playing:reasons.append("playback_not_verified")
    if profile not in IDS:reasons.append("profile_unassigned")
    if result["source_fps"] is None:reasons.append("source_cadence_unknown")
    if hdr is not False and hdr is not True:reasons.append("color_domain_unknown")
    if not result["ordered_targets"]:reasons.append("no_strictly_larger_target")
    if scope=="ott_companion_observation":reasons.append("no_verified_ott_effect_actuator")
    else:reasons.append("renderer_target_not_homologated")
    preconditions={
        "playback_verified":bool(playing),
        "profile_assigned":profile in IDS,
        "decoded_geometry_verified":True,
        "cadence_known":result["source_fps"] is not None,
        "color_domain_known":isinstance(hdr,bool),
        "strictly_larger_target":bool(result["ordered_targets"]),
    }
    authorized=all(preconditions.values())
    execution_scope=scope in ("owned_external_renderer","synthetic_fixture")
    result["authorization"]={
        "schema":"ape.crystal.upscale.authorization/1",
        "authorized":authorized,
        "given_by":"planner_9.5.1",
        "scope":scope,
        "profile_id":result["profile_id"],
        "target_canvas_px":result["ordered_targets"][0]["target_canvas_px"] if result["ordered_targets"] else None,
        "preconditions":preconditions,
        "missing":[k for k,v in preconditions.items() if not v],
        "execution_scope_admissible":execution_scope,
        "execution_blockers":[] if execution_scope else ["no_verified_ott_effect_actuator"],
        "revision":POLICY["revision"],
        "policy_sha256":hashlib.sha256((ROOT/"crystal-upscale-runtime.json").read_bytes()).hexdigest(),
        "ttl_ms":2500,
    }
    result["execution_authorized"]=authorized and execution_scope
    result.update(state="CANDIDATES_PENDING" if result["ordered_targets"] else "NO_UPSCALE_TARGET",reasons=reasons)
    return result

