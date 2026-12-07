"""Native raster neural restoration: additive registry, not an OTT actuator."""
import hashlib,json,math
from pathlib import Path
REVISION="6.0.6"
ROOT=Path(__file__).parent
HASHES={
"6k-manifest.json":"4867c9ae5843dead5e5e0fc01abc5d7fff272981a517b0b72a64934018800beb",
"6k-panel-reference.json":"1a5f3edff4281322373f8fec6ea12197ce84d99861b0dd46c722f0b259b19c59",
"6k-residual-reference.json":"904d71bb0ebed7b99d7b37e91f3882aa963be9381d3525b90c5debf3dd55518b",
"native-4k-manifest.json":"74e21772ed9c7bc5c95a6d9d128215f8daee7a54edaf8554520a96a6d344178f",
"native-4k-weights.json":"3399e0d486b3d36b62dfdc0ac336b3933b4f63c21127db2c46806e09fe9d922b",
"native-4k-codec-calibration.json":"931f555e3125ac649ea17f8852a4b173747ef3a186cab762cff8d76506d12ada",
"native-4k-libx265-weights.json":"6349974431445dc4be95d013831ae02551b6150958a4792c6a34b2dab79b503c",
"native-4k-libx264-weights.json":"9bc4968103a864cc801dffeee68d6f19a2b7b1595f575fe46a69d7c7e2a8a659"}
def load(n):
    b=(ROOT/("Neural-"+n)).read_bytes()
    if hashlib.sha256(b).hexdigest()!=HASHES[n]:raise ValueError("neural lab evidence integrity")
    return json.loads(b)
PREVIOUS=load("6k-manifest.json")
PANEL=load("6k-panel-reference.json")
RESIDUAL=load("6k-residual-reference.json")
MIXED=load("native-4k-manifest.json")
CAL=load("native-4k-codec-calibration.json")
assert PANEL["manifest_sha256"]==HASHES["6k-manifest.json"] and RESIDUAL["panel_evidence_sha256"]==HASHES["6k-panel-reference.json"]
assert not PANEL["panel_quality_candidate"] and not RESIDUAL["candidate_qualified"]
assert MIXED["weights_sha256"]==HASHES["native-4k-weights.json"]
assert len(CAL["models"])==2
assert all(m["weights_sha256"]==HASHES["native-4k-"+m["codec"]+"-weights.json"] for m in CAL["models"])
for name in ("native-4k-weights.json","native-4k-libx265-weights.json","native-4k-libx264-weights.json"):
    w=load(name)
    assert w["input_features"]==15 and w["hidden_units"]==12
    assert len(w["W"])==15 and all(len(r)==12 for r in w["W"])
    assert len(w["V"])==12 and all(len(r)==1 for r in w["V"]) and len(w["b"])==12 and len(w["d"])==1
for m in CAL["models"]:
    assert all(r["geometry"]==r["actual_output_px"] and r["protected_pixel_changes"]==0 for r in m["tests"])
    assert m["candidate_qualified"]==(m["selected_gain"]>0 and all(r["neural"]["mse"]<=min(r["native"]["mse"],r["classic"]["mse"]) for r in m["tests"]) and any(r["quality_candidate"] for r in m["tests"]))
def summary():
    models=[]
    for m in CAL["models"]:
        four=[r for r in m["tests"] if r["geometry"]==[3840,2160]]
        models.append({"codec":m["codec"],"trained_model":True,"training_samples":m["training_samples"],
            "gain_lab":m["selected_gain"],"weights_sha256":m["weights_sha256"],
            "quality_gate_lab":m["candidate_qualified"],"tests":len(m["tests"]),
            "native_nonregression_count":sum(r["native_nonregression"] for r in m["tests"]),
            "four_k_results":[{"tag":r["tag"],"mse_reduction_vs_native_pct":round(r["mse_reduction_vs_native_pct"],4),
                "protected_pixel_changes":r["protected_pixel_changes"],"processing_ms":round(r["infer_and_guard_ms"],3),
                "output_px":r["actual_output_px"]} for r in four],
            "runtime_qualified":False,"color_temporal_optical_certified":False,"live_authorized":False})
    return {"schema":"ape.crystal.native-perceptual/1","revision":REVISION,
       "mode":"native_raster_perceptual_6k_emulation_target","source_reference_px":[3840,2160],
       "processing_reference_px":[3840,2160],"output_reference_px":[3840,2160],
       "same_raster_required":True,"pixel_count_increase":False,"physical_6k":False,
       "perceptual_6k_equivalence_certified":False,"preserve_canary_and_profiles":True,
       "native_base":"source pixels; bounded learned luma residual; explicit graphics bypass",
       "residual_limit_8bit_levels":4,"local_envelope":True,
       "no_added_grain":True,"no_chroma_sharpen":True,"preserve_dynamic_range":True,
       "lcevc":{"native_enhancement_layer_required":True,"decoder_support_required":True,
          "enhancement_layer_detected":None,"live_decode_verified":False,"not_a_postprocess_filter":True},
       "aisr":{"role":"existing_vendor_acceleration_additive","last_ui_observation":"enabled","per_frame_verified":False},
       "shimott":{"historical_sessiontap":"metadata_and_playback_state","historical_extshimott":"device_settings_and_player_preferences",
          "historical_flt":"VPS_or_VLC","live_ott_pixel_actuator_verified":False},
       "supersampling_rejected":{"internal_6k_tested":True,"panel_regression":True,"residual_6k_to_4k_rejected":True,
          "panel_mse_native":PANEL["native_4k"]["mse"],"panel_mse_neural":PANEL["neural_6k_to_4k"]["mse"]},
       "models":models,"evidence_sha256":HASHES["native-4k-codec-calibration.json"],"scope":CAL["scope"],
       "live_authorized":False,"action":"hold_native"}
def finite(x):return type(x) in (int,float) and math.isfinite(x)
def advice(o,source,codec):
    fresh=finite(o.get("sample_age_ms")) and 0<=o["sample_age_ms"]<=2000
    w,h=o.get("source_width"),o.get("source_height")
    exact=fresh and finite(w) and finite(h) and int(w)==w and int(h)==h and w>=3840 and h==2160
    hud=source.get("hud") or {};label=hud.get("height_label")==2160 and hud.get("interlaced_label") is False
    kind=codec.get("classification","unknown")
    c="libx264" if kind=="avc" else "libx265" if kind in ("hvc1_main10","hev1_main10","hevc_main10_native","hevc_other") else None
    m=next((x for x in summary()["models"] if x["codec"]==c),None)
    status="native_4k_candidate_lab_only" if exact else "conditional_2160p_label_only" if label else "await_verified_4k_source"
    if fresh and finite(h) and h<2160 and not label:status="existing_non_uhd_policies_preserved"
    return {"schema":"ape.crystal.native-perceptual.advice/1","revision":REVISION,"status":status,
       "native_raster_px":[int(w),int(h)] if exact else None,"output_px":[int(w),int(h)] if exact else None,
       "height_only_hud":bool(label),"pixel_count_increase":False,"no_reencode":True,
       "codec_candidate":m["codec"] if m else None,"lab_quality_gate":m["quality_gate_lab"] if m else None,
       "model_weights_sha256":m["weights_sha256"] if m else None,
       "live_renderer_verified":False,"live_authorized":False,"applied_models":[],"applied_filters":[],
       "reason":"no_verified_ott_actuator_and_no_live_model_throughput_or_optical_certificate",
       "action":"hold_native"}
