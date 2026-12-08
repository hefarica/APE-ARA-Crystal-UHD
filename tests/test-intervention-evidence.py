import copy,hashlib,json,pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools/audit"))
from intervention_gate import N,BASE,check_aure,check_scot,check_raster
def R(s):return hashlib.sha256(s.encode()).hexdigest()
def aure():
    return dict(schema="ape.aure.status/1",commit="a"*40,content_id=R("content"),vps=dict(commit="a"*40,content_id=R("content"),checked_at_unix=1000,fresh=True,state="CONVERGED",server_files={"drift":[]},grain_files={"drift":[]},master_normalized_verified=True,services={k:"active" for k in N["aure"]["required_services"]},https={k:True for k in N["aure"]["required_https"]},artifacts={k:True for k in ("unified","osd","omega","aure")},error=None))
def binding():
    return {**{k:R(k) for k in ("installation_ref","source_ref","ott_session_ref","ara_ref","scot_ref","video_layer_ref","clock_binding_ref","session_binding_ref")},"generation":1,"clock_domain":"device_monotonic_ns"}
def scot():
    q=dict(schema="ape.scot.pilot/1",scope="ott_owned_clear_control",consent_confirmed=True,single_capture_owner=True,same_method_baseline_verified=True,baseline_ref=R("base"),**binding())
    q["windows"]=[dict(**{k:q[k] for k in ("installation_ref","source_ref","ott_session_ref","ara_ref","scot_ref","video_layer_ref","generation")},start_ns=i*10**10,end_ns=(i+1)*10**10,ara_seq=i+1,temporal_overlap=True,presentation_evidence_ref=R("present"),identity_binding=True,video_useful=True,visual_control_evidence_ref=R("visual"),scot_age_ms=30,scot_state=2,server_state="active",scot_fps=50,sample_age_ms=100,luma_mean=100,luma_sd=20,dark_pct=20,edge_mean=15,motion_delta=5,frame_start=i*500,frame_end=(i+1)*500,analysis_p95_ms=10,hdmi_before=[3840,2160,50],hdmi_after=[3840,2160,50],hdmi_ara=[3840,2160,50],additional_losses=0,invalid_reasons=[]) for i in range(3)]
    return q
def raster():
    q=dict(schema="ape.raster.receipt/1",scope="ott_authorized_actuator",**binding(),command_ref=R("cmd"),actuator_evidence_ref=R("actuator"),profile_id="P4",graph_sha256=N["profile_graph_sha256"]["P4"],synthetic_reconstruction=True,algorithm_ref=R("algorithm"),decoded_geometry_verified=True,source_geometry_ref=R("geometry"),source_px=[1280,720],source_sar=[1,1],target="4K",canvas_px=[3840,2160],active_rect_px=[0,0,3840,2160],output_sar=[1,1],raster_measured=True,raster_evidence_ref=R("raster"),compositor_px=[3840,2160],hdmi_before=[3840,2160,50],hdmi_after=[3840,2160,50],source_locked=True,reencode=False,cropped=False)
    q["trace"]=dict(decoded_frame_ref=R("decoded"),reconstructed_buffer_ref=R("rec"),presented_buffer_ref=R("presented"),gpu_completion_evidence_ref=R("gpu"),presentation_evidence_ref=R("presentation"),generation=1,source_ref=q["source_ref"],command_ref=q["command_ref"],reconstructed_from=R("decoded"),presented_from=R("rec"),active_rect_px=q["active_rect_px"][:],compositor_px=q["compositor_px"][:],decoded_pts_us=123,reconstructed_pts_us=123,presented_pts_us=123,decoded_at_ns=10,gpu_completed_at_ns=20,presented_at_ns=30,gpu_completed=True)
    q["buffer"]=dict(evidence_ref=R("buffer"),publication_age_ms=100,callback_age_ms=100,reserve_ms=6000,trend_ms_per_s=1,throughput_ratio=1.3)
    q["continuity"]=dict(baseline_ref=R("base"),evidence_ref=R("cont"),source_fps_preserved=True,additional_drops=0,additional_freezes=0,additional_underruns=0,additional_interruptions=0,additional_segment_replays=0)
    q["quality"]=dict(ab_evidence_ref=R("ab"),perceptual_improvement=True,texture_legibility_color_motion_no_regression=True,luma_overshoot_pct=2,chroma_overshoot_pct=2,contour_rms_px=.5,added_grain=0,added_flicker=0,chroma_sharpen=0)
    return q
class EvidenceGate(unittest.TestCase):
    def good(self,r):
        self.assertEqual(r["state"],"STRUCTURE_CONSISTENT");self.assertFalse(r["live_execution_certified"]);self.assertFalse(r["apply_authorized"])
    def bad(self,r,reason):
        self.assertEqual(r["state"],"NOT_VERIFIED");self.assertIn(reason,r["reasons"]);self.assertFalse(r["apply_authorized"])
    def test_sources_and_unchanged_norms(self):
        self.assertEqual(hashlib.sha256((ROOT/N["extends"]["path"]).read_bytes()).hexdigest(),N["extends"]["sha256"])
        self.assertEqual(N["profile_graph_sha256"],{x["id"]:x["raw_graph_sha256"] for x in BASE["profiles"]})
        self.assertEqual(N["matrix_cells"],60)
        self.assertEqual(len(N["sources"]),3)
    def test_aure_structure(self):self.good(check_aure(aure(),"a"*40,1300))
    def test_aure_stale_and_future(self):
        self.bad(check_aure(aure(),"a"*40,1301),"RECEIPT_STALE")
        self.bad(check_aure(aure(),"a"*40,999),"RECEIPT_CLOCK_UNKNOWN")
    def test_aure_drift_unknown_not_zero(self):
        q=aure();q["vps"]["server_files"]={};self.bad(check_aure(q,"a"*40,1100),"SERVER_DRIFT_UNKNOWN")
        q=aure();q["vps"]["grain_files"]["drift"]=["x"];self.bad(check_aure(q,"a"*40,1100),"GRAIN_DRIFT")
    def test_aure_health_and_revision(self):
        q=aure();q["vps"]["https"]["grain"]=False;self.bad(check_aure(q,"a"*40,1100),"HTTPS_NOT_READY")
        self.bad(check_aure(aure(),"b"*40,1100),"COMMIT_MISMATCH")
    def test_scot_structure(self):self.good(check_scot(scot()))
    def test_scot_clock_and_binding(self):
        q=scot();q["clock_domain"]="host_utc";self.bad(check_scot(q),"CLOCK_DOMAIN_UNKNOWN")
        q=scot();q["windows"][1]["generation"]=2;self.bad(check_scot(q),"SESSION_EPOCH_CHANGED")
    def test_scot_dark_stale_budget(self):
        for field,value,reason in [("scot_state",5,"SCOT_NOT_ACTIVE"),("scot_age_ms",501,"SCOT_STALE"),("scot_age_ms",60,"SCOT_SERVER_GATE"),("analysis_p95_ms",31,"SCOT_BUDGET_FAIL")]:
            q=scot();q["windows"][1][field]=value;self.bad(check_scot(q),reason)
    def test_scot_hdmi_and_noncontiguous(self):
        q=scot();q["windows"][0]["hdmi_after"]=[3840,2160,60];self.bad(check_scot(q),"HDMI_MODE_CHANGED_OR_MISMATCH")
        q=scot();q["windows"][1]["start_ns"]+=1;self.bad(check_scot(q),"WINDOW_NOT_CONTIGUOUS")
    def test_raster_structure_only(self):self.good(check_raster(raster()))
    def test_hdmi_or_padding_not_upscale(self):
        q=raster();q["active_rect_px"]=[0,0,1280,720];self.bad(check_raster(q),"NOT_STRICT_UPSCALE")
        q=raster();q["raster_measured"]=False;self.bad(check_raster(q),"ACTIVE_RASTER_NOT_MEASURED")
    def test_padding_or_tiny_upscale_does_not_reach_target(self):
        q=raster();q["active_rect_px"]=[0,0,1282,722];q["trace"]["active_rect_px"]=q["active_rect_px"][:]
        self.bad(check_raster(q),"ACTIVE_TARGET_NOT_REACHED")
    def test_raster_trace_geometry(self):
        q=raster();q["trace"]["compositor_px"]=[1920,1080]
        self.bad(check_raster(q),"TRACE_GEOMETRY_MISMATCH")
    def test_scot_requires_actual_numeric_metrics(self):
        q=scot();q["windows"][0].pop("motion_delta");self.bad(check_scot(q),"SCOT_METRICS_UNKNOWN")
        q=scot();q["windows"][0].update(luma_mean=0,luma_sd=0,dark_pct=100)
        self.bad(check_scot(q),"SCOT_DARK_OR_UNAVAILABLE")
    def test_raster_trace(self):
        q=raster();q["trace"]["presented_from"]=R("unrelated");self.bad(check_raster(q),"BUFFER_LINEAGE_MISMATCH")
        q=raster();q["trace"]["gpu_completed"]=False;self.bad(check_raster(q),"GPU_COMPLETION_OR_TIME_UNKNOWN")
        q=raster();q["trace"]["presented_pts_us"]=124;self.bad(check_raster(q),"PTS_MISMATCH_OR_UNKNOWN")
    def test_raster_scope_and_geometry(self):
        q=raster();q["scope"]="synthetic_fixture";self.bad(check_raster(q),"NOT_OTT_EXECUTION")
        q=raster();q["active_rect_px"]=[0,0,3840,1800];self.bad(check_raster(q),"ASPECT_NOT_PRESERVED")
        q=raster();q["source_px"]=[3840,2160];self.bad(check_raster(q),"TARGET_NOT_IN_ROUTE")
    def test_buffer_and_regression(self):
        for field,value in [("trend_ms_per_s",-1),("reserve_ms",None),("publication_age_ms",2001),("throughput_ratio",1.29)]:
            q=raster();q["buffer"][field]=value;self.bad(check_raster(q),"BUFFER_RISK_OR_UNKNOWN")
        q=raster();q["continuity"]["additional_segment_replays"]=1;self.bad(check_raster(q),"CONTINUITY_REGRESSION_OR_UNKNOWN")
        q=raster();q["continuity"].pop("additional_drops");self.bad(check_raster(q),"CONTINUITY_REGRESSION_OR_UNKNOWN")
    def test_optical_and_missing_fields(self):
        q=raster();q["quality"]["contour_rms_px"]=.51;self.bad(check_raster(q),"OPTICAL_REGRESSION_OR_UNKNOWN")
        self.assertEqual(check_raster({})["state"],"NOT_VERIFIED")
if __name__=="__main__":unittest.main(verbosity=2)
