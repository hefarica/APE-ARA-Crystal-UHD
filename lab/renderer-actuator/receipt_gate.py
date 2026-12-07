"""Conservative certification of synthetic renderer receipts, never OTT-live certification."""
import json, math, sys
def number(x):
    return type(x) in (float, int) and math.isfinite(x)
def assess(native, trial):
    why=[]
    for r in (native, trial):
        if not isinstance(r, dict):
            return {"pass":False,"ott_live_verified":False,"reasons":["invalid_receipt"]}
        if r.get("synthetic_only") is not True or r.get("ott_live_verified") is not False:
            return {"pass":False,"ott_live_verified":False,"reasons":["wrong_scope"]}
        if r.get("reason")!="window" or r.get("sampled") is not True or r.get("nonblack") is not True or r.get("playing") is not True:
            why.append("display_or_playback_unverified")
        for k in ("elapsed_ms","first_frame_ms","decoder_rendered","decoder_dropped"):
            if not number(r.get(k)) or r[k]<0: why.append("missing_"+k)
        if not number(r.get("elapsed_ms")) or r["elapsed_ms"]<5000: why.append("short_window")
        if not number(r.get("decoder_rendered")) or r["decoder_rendered"]<120: why.append("insufficient_frames")
    if native.get("stage")!="native" or trial.get("stage") not in ("native_spatial","scale_1440_candidate"):
        why.append("invalid_stage")
    for r in (native,trial):
        if r.get("source_width")!=1280 or r.get("source_height")!=720: why.append("different_source")
    if not number(trial.get("effect_draws")) or trial["effect_draws"]<120: why.append("insufficient_shader_draws")
    expected=(1280,720) if trial.get("stage")=="native_spatial" else (2560,1440)
    if (trial.get("output_width"),trial.get("output_height"))!=expected: why.append("unexpected_geometry")
    if number(native.get("decoder_dropped")) and number(trial.get("decoder_dropped")):
        if trial["decoder_dropped"]>native["decoder_dropped"]+2: why.append("drop_regression")
    return {"pass":not why,"scope":"synthetic_only","ott_live_verified":False,
            "gpu_timing_verified":False,"canary_equivalence_verified":False,"reasons":sorted(set(why))}
if __name__=="__main__":
    with open(sys.argv[1],encoding="utf-8-sig") as f: rows=json.load(f)
    native=next((r for r in rows if r.get("stage")=="native"),{})
    out=[{"stage":r.get("stage"),**assess(native,r)} for r in rows if r.get("stage")!="native"]
    print(json.dumps(out,indent=2))
