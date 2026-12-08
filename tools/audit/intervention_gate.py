#!/usr/bin/env python3
"""Offline APE intervention evidence gate. No network, device, media, or runtime mutation.

A positive structural result is NOT attestation, live actuation, optical approval,
authorization to activate filters, or a release promotion.
"""
import argparse, hashlib, json, math, re, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
N=json.loads((ROOT/"docs/LAB-Normativa-9.5.1-raster.json").read_bytes())
BASE=json.loads((ROOT/"docs/LAB-Normativa-9.5.1.json").read_bytes())
SHA=re.compile(r"[a-f0-9]{64}\Z")
COMMIT=re.compile(r"[a-f0-9]{40}\Z")
def ref(x):return isinstance(x,str) and bool(SHA.fullmatch(x))
def number(x,lo,hi):return type(x) in (int,float) and math.isfinite(x) and lo<=x<=hi
def integer(x,lo,hi):return type(x) is int and lo<=x<=hi
def size(x):return isinstance(x,list) and len(x)==2 and all(integer(v,1,16384) for v in x)
def result(kind,errors,**data):
    return {"schema":"ape.intervention.check/1","kind":kind,"state":"NOT_VERIFIED" if errors else "STRUCTURE_CONSISTENT",
            "reasons":sorted(set(errors)),"live_execution_certified":False,"apply_authorized":False,**data}
def check_aure(q,expected,now):
    e=[]
    if not isinstance(q,dict) or q.get("schema")!="ape.aure.status/1":return result("aure",["MANIFEST_SCHEMA"])
    v=q.get("vps")
    if not isinstance(v,dict):return result("aure",["VPS_RECEIPT_MISSING"])
    if not isinstance(expected,str) or not COMMIT.fullmatch(expected) or q.get("commit")!=expected or v.get("commit")!=expected:e.append("COMMIT_MISMATCH")
    if not ref(q.get("content_id")) or q.get("content_id")!=v.get("content_id"):e.append("CONTENT_ID_MISMATCH")
    at=v.get("checked_at_unix")
    age=now-at if number(at,0,10**12) and number(now,0,10**12) else None
    if age is None or age<0:e.append("RECEIPT_CLOCK_UNKNOWN")
    elif age>N["aure"]["max_receipt_age_s"]:e.append("RECEIPT_STALE")
    if v.get("fresh") is not True:e.append("RECEIPT_NOT_FRESH")
    if v.get("state")!="CONVERGED":e.append("VPS_NOT_CONVERGED")
    for field,code in (("server_files","SERVER"),("grain_files","GRAIN")):
        x=v.get(field)
        d=x.get("drift") if isinstance(x,dict) else None
        if not isinstance(d,list):e.append(code+"_DRIFT_UNKNOWN")
        elif d:e.append(code+"_DRIFT")
    if v.get("master_normalized_verified") is not True:e.append("MASTER_NOT_VERIFIED")
    s=v.get("services");h=v.get("https")
    if not isinstance(s,dict) or any(s.get(k)!="active" for k in N["aure"]["required_services"]):e.append("SERVICE_NOT_READY")
    if not isinstance(h,dict) or any(h.get(k) is not True for k in N["aure"]["required_https"]):e.append("HTTPS_NOT_READY")
    if "error" not in v or v["error"] is not None:e.append("VPS_ERROR")
    a=v.get("artifacts")
    if not isinstance(a,dict) or not all(a.get(k) is True for k in ("unified","osd","omega","aure")) or any(x is not True for x in a.values()):e.append("ARTIFACT_UNVERIFIED")
    return result("aure",e,receipt_age_s=age,expected_commit=expected if isinstance(expected,str) and COMMIT.fullmatch(expected) else None,
                  functional_test_required=True)
def binding(q):
    return all(ref(q.get(k)) for k in ("installation_ref","source_ref","ott_session_ref","ara_ref","scot_ref","video_layer_ref")) and integer(q.get("generation"),1,2**53-1) and ref(q.get("clock_binding_ref")) and ref(q.get("session_binding_ref"))
def mode(v):
    return isinstance(v,list) and len(v)==3 and size(v[:2]) and number(v[2],1,240)
def check_scot(q):
    e=[]
    if not isinstance(q,dict) or q.get("schema")!="ape.scot.pilot/1":return result("scot",["PILOT_SCHEMA"])
    if q.get("scope")!="ott_owned_clear_control" or q.get("consent_confirmed") is not True or q.get("single_capture_owner") is not True:e.append("CAPTURE_SCOPE_UNKNOWN")
    if not binding(q):e.append("SESSION_BINDING_MISSING")
    if q.get("clock_domain")!="device_monotonic_ns" or not ref(q.get("clock_binding_ref")):e.append("CLOCK_DOMAIN_UNKNOWN")
    if q.get("same_method_baseline_verified") is not True or not ref(q.get("baseline_ref")):e.append("CONTINUITY_BASELINE_MISSING")
    w=q.get("windows")
    if not isinstance(w,list) or len(w)!=3:return result("scot",e+["PILOT_WINDOWS_MISSING"])
    prev=None;seq=0
    for x in w:
        if not isinstance(x,dict):e.append("WINDOW_SCHEMA");continue
        if any(x.get(k)!=q.get(k) for k in ("installation_ref","source_ref","ott_session_ref","ara_ref","scot_ref","video_layer_ref","generation")):e.append("SESSION_EPOCH_CHANGED")
        t=x.get("start_ns");u=x.get("end_ns")
        if not integer(t,0,2**63-1) or not integer(u,0,2**63-1) or u-t<10_000_000_000:e.append("WINDOW_DURATION_UNKNOWN")
        if prev is not None and t!=prev:e.append("WINDOW_NOT_CONTIGUOUS")
        prev=u
        z=x.get("ara_seq")
        if not integer(z,seq+1,2**53-1):e.append("STALE_ARA_SEQ")
        else:seq=z
        if x.get("temporal_overlap") is not True or not ref(x.get("presentation_evidence_ref")):e.append("PRESENTATION_NOT_CORRELATED")
        if x.get("identity_binding") is not True:e.append("SESSION_BINDING_MISSING")
        if x.get("video_useful") is not True or not ref(x.get("visual_control_evidence_ref")):e.append("SCOT_VIDEO_LAYER_UNKNOWN")
        if not number(x.get("scot_age_ms"),0,500):e.append("SCOT_STALE")
        if x.get("scot_state")!=2 or x.get("server_state")!="active":e.append("SCOT_NOT_ACTIVE")
        age=x.get("scot_age_ms")
        if not number(age,0,500) or age>=60 or not number(x.get("scot_fps"),25,240) or not number(x.get("sample_age_ms"),0,2000):e.append("SCOT_SERVER_GATE")
        metrics=[("luma_mean",255),("luma_sd",127.5),("dark_pct",100),("edge_mean",255),("motion_delta",255)]
        if not all(number(x.get(k),0,cap) for k,cap in metrics):e.append("SCOT_METRICS_UNKNOWN")
        elif (x["luma_mean"]<=16 and x["luma_sd"]<=2) or (x["dark_pct"]>=98 and x["luma_sd"]<=3):e.append("SCOT_DARK_OR_UNAVAILABLE")
        fs=x.get("frame_start");fe=x.get("frame_end")
        if not integer(fs,0,2**53-1) or not integer(fe,0,2**53-1) or fe-fs<10:e.append("SCOT_NO_NEW_FRAMES")
        if not number(x.get("analysis_p95_ms"),0,30):e.append("SCOT_BUDGET_FAIL")
        modes=[x.get(k) for k in ("hdmi_before","hdmi_after","hdmi_ara")]
        if not all(mode(m) for m in modes) or modes[0]!=modes[1] or modes[0]!=modes[2]:e.append("HDMI_MODE_CHANGED_OR_MISMATCH")
        if x.get("additional_losses")!=0 or type(x.get("additional_losses")) is not int:e.append("CONTINUITY_REGRESSION_OR_UNKNOWN")
        if x.get("invalid_reasons")!=[]:e.append("WINDOW_INVALIDATED")
    if e:
        correlation="sin correlación temporal verificada" if "CLOCK_DOMAIN_UNKNOWN" in e or "PRESENTATION_NOT_CORRELATED" in e else "correlación temporal, vínculo no verificado" if "SESSION_BINDING_MISSING" in e or "SESSION_EPOCH_CHANGED" in e else "ventana inválida o incompleta"
    else:correlation="estructura de vínculo documentada; requiere comprobar evidencia original"
    return result("scot",e,correlation=correlation)
def check_raster(q):
    e=[]
    if not isinstance(q,dict) or q.get("schema")!="ape.raster.receipt/1":return result("raster",["RASTER_SCHEMA"])
    if q.get("scope") not in ("ott_authorized_actuator","owned_external_renderer","synthetic_fixture"):e.append("SCOPE_UNKNOWN")
    if q.get("scope")!="ott_authorized_actuator":e.append("NOT_OTT_EXECUTION")
    if not binding(q) or not ref(q.get("command_ref")) or not ref(q.get("actuator_evidence_ref")):e.append("SESSION_OR_ACTUATOR_EVIDENCE_MISSING")
    pid=q.get("profile_id")
    if pid not in N["profile_graph_sha256"] or q.get("graph_sha256")!=N["profile_graph_sha256"].get(pid):e.append("PROFILE_GRAPH_MISMATCH")
    if q.get("synthetic_reconstruction") is not True or not ref(q.get("algorithm_ref")):e.append("SYNTHETIC_ALGORITHM_UNKNOWN")
    if q.get("decoded_geometry_verified") is not True or not ref(q.get("source_geometry_ref")):e.append("SOURCE_GEOMETRY_UNKNOWN")
    src=q.get("source_px");sar=q.get("source_sar");canvas=q.get("canvas_px");active=q.get("active_rect_px")
    dims={t["id"]:t["canvas_px"] for t in BASE["criteria"]}
    expected=dims.get(q.get("target"))
    if not size(src) or not size(sar) or not size(canvas) or not expected:e.append("RASTER_DIMENSIONS_UNKNOWN")
    elif not isinstance(active,list) or len(active)!=4 or not all(integer(v,0,16384) for v in active):e.append("ACTIVE_RASTER_UNKNOWN")
    else:
        x,y,w,h=active;sw,sh=src;sn,sd=sar
        if w<=0 or h<=0 or x+w>canvas[0] or y+h>canvas[1]:e.append("ACTIVE_OUTSIDE_CANVAS")
        if w<sw or h<sh or (w==sw and h==sh):e.append("NOT_STRICT_UPSCALE")
        if abs(w*sh*sd-h*sw*sn)>2*max(sh*sd,sw*sn):e.append("ASPECT_NOT_PRESERVED")
        # Require the actual reconstructed active rectangle, not an oversized padded canvas.
        # Allow at most two pixels of alignment/rounding relative to aspect-preserving contain.
        contain=min(canvas[0]/(sw*sn/sd),canvas[1]/sh)
        expected_active=(sw*sn/sd*contain,sh*contain)
        if abs(w-expected_active[0])>2 or abs(h-expected_active[1])>2:e.append("ACTIVE_TARGET_NOT_REACHED")
        # Target is based on nominal canvas, but only measured active pixels count.
        if canvas not in (expected,expected[::-1]):e.append("TARGET_CANVAS_MISMATCH")
        short=min(src);route=next((r["targets"] for r in BASE["routes"] if short<=r["max_short_side"]),[[7680,4320]])
        if expected not in route:e.append("TARGET_NOT_IN_ROUTE")
        if q.get("output_sar")!=[1,1]:e.append("OUTPUT_SAR_UNKNOWN")
    if q.get("raster_measured") is not True or not ref(q.get("raster_evidence_ref")):e.append("ACTIVE_RASTER_NOT_MEASURED")
    if not size(q.get("compositor_px")) or not mode(q.get("hdmi_before")) or q.get("hdmi_before")!=q.get("hdmi_after"):e.append("HDMI_OR_COMPOSITOR_UNKNOWN")
    if q.get("source_locked") is not True or q.get("reencode") is not False or q.get("cropped") is not False:e.append("SOURCE_INVARIANT")
    if q.get("clock_domain")!="device_monotonic_ns":e.append("CLOCK_DOMAIN_UNKNOWN")
    tr=q.get("trace")
    if not isinstance(tr,dict):e.append("FRAME_TRACE_MISSING")
    else:
        # Explicit IDs and references; a completed draw counter alone is insufficient.
        for k in ("decoded_frame_ref","reconstructed_buffer_ref","presented_buffer_ref","gpu_completion_evidence_ref","presentation_evidence_ref"):
            if not ref(tr.get(k)):e.append("FRAME_TRACE_MISSING")
        if tr.get("generation")!=q.get("generation") or tr.get("source_ref")!=q.get("source_ref") or tr.get("command_ref")!=q.get("command_ref"):e.append("TRACE_BINDING_MISMATCH")
        if tr.get("reconstructed_from")!=tr.get("decoded_frame_ref") or tr.get("presented_from")!=tr.get("reconstructed_buffer_ref"):e.append("BUFFER_LINEAGE_MISMATCH")
        if tr.get("active_rect_px")!=q.get("active_rect_px") or tr.get("compositor_px")!=q.get("compositor_px"):e.append("TRACE_GEOMETRY_MISMATCH")
        pts=[tr.get(k) for k in ("decoded_pts_us","reconstructed_pts_us","presented_pts_us")]
        if not all(integer(v,0,2**53-1) for v in pts) or len(set(pts))!=1:e.append("PTS_MISMATCH_OR_UNKNOWN")
        times=[tr.get(k) for k in ("decoded_at_ns","gpu_completed_at_ns","presented_at_ns")]
        if not all(integer(v,0,2**63-1) for v in times) or times!=sorted(times) or tr.get("gpu_completed") is not True:e.append("GPU_COMPLETION_OR_TIME_UNKNOWN")
    b=q.get("buffer");c=q.get("continuity");a=q.get("quality")
    if not isinstance(b,dict) or not ref(b.get("evidence_ref")) or not number(b.get("publication_age_ms"),0,2000) or not number(b.get("callback_age_ms"),0,2000) or not number(b.get("reserve_ms"),3000,10**8) or not number(b.get("trend_ms_per_s"),0,10**8) or not number(b.get("throughput_ratio"),1.3,10**6):e.append("BUFFER_RISK_OR_UNKNOWN")
    keys=("additional_drops","additional_freezes","additional_underruns","additional_interruptions","additional_segment_replays")
    if not isinstance(c,dict) or not ref(c.get("baseline_ref")) or not ref(c.get("evidence_ref")) or any(type(c.get(k)) is not int or c[k]!=0 for k in keys) or c.get("source_fps_preserved") is not True:e.append("CONTINUITY_REGRESSION_OR_UNKNOWN")
    if not isinstance(a,dict) or not ref(a.get("ab_evidence_ref")) or a.get("perceptual_improvement") is not True or a.get("texture_legibility_color_motion_no_regression") is not True:e.append("OPTICAL_EVIDENCE_UNKNOWN")
    else:
        for k,cap in (("luma_overshoot_pct",2),("chroma_overshoot_pct",2),("contour_rms_px",.5),("added_grain",0),("added_flicker",0),("chroma_sharpen",0)):
            if not number(a.get(k),0,cap):e.append("OPTICAL_REGRESSION_OR_UNKNOWN")
    return result("raster",e,independent_review_required=True,full_homologation_required=True)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind",choices=("aure","scot","raster"));p.add_argument("receipt",type=Path);p.add_argument("--expected-commit")
    a=p.parse_args()
    try:
        if a.receipt.stat().st_size>2*1024*1024:raise ValueError("size")
        q=json.loads(a.receipt.read_bytes(),parse_constant=lambda x:(_ for _ in ()).throw(ValueError("nonfinite")))
        r=check_aure(q,a.expected_commit,time.time()) if a.kind=="aure" else check_scot(q) if a.kind=="scot" else check_raster(q)
    except (OSError,ValueError,TypeError,OverflowError,KeyError):r=result(a.kind,["INVALID_OR_UNREADABLE_RECEIPT"])
    print(json.dumps(r,ensure_ascii=False,sort_keys=True))
    return 0 if r["state"]=="STRUCTURE_CONSISTENT" else 2
if __name__=="__main__":sys.exit(main())
