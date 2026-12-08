"""Live-edge and anti-replay advice for an authorized segment-aware adapter.

Only observed presentation checkpoints advance the cursor. Requests, retries,
MediaSession and HDMI cadence are not segment presentation receipts.
"""
import re
MAX=2**53-1
REF=re.compile(r"[a-f0-9]{64}\Z")

def integer(v,a=0,b=MAX):
    return type(v) is int and a<=v<=b

def segment(v,hls,presented):
    if v is None:return None
    fields={"start_us","end_us"}|({"index"} if presented else set())|({"media_sequence","discontinuity_sequence"} if hls else set())
    if not isinstance(v,dict) or set(v)!=fields or not all(integer(x) for x in v.values()):raise ValueError("segment checkpoint")
    if v["end_us"]<=v["start_us"] or (presented and v["index"]<1):raise ValueError("segment interval")
    return dict(v)

def validate(v):
    if v is None:return None
    keys={"schema","source_ref","timeline_ref","transport","is_live","sample_age_ms","edge_age_ms",
          "window_start_us","live_edge_us","target_latency_ms","segment_duration_ms","presented","candidate"}
    if not isinstance(v,dict) or set(v)!=keys or v["schema"]!="ape.live.segments/1":raise ValueError("live segment schema")
    if not all(isinstance(v[k],str) and REF.fullmatch(v[k]) for k in ("source_ref","timeline_ref")):raise ValueError("opaque timeline identity")
    if v["transport"] not in ("hls","timestamped_live") or type(v["is_live"]) is not bool:raise ValueError("live transport")
    for k,a,b in (("sample_age_ms",0,120000),("edge_age_ms",0,120000),("window_start_us",0,MAX),("live_edge_us",0,MAX),("target_latency_ms",1000,120000),("segment_duration_ms",100,60000)):
        if not integer(v[k],a,b):raise ValueError("live window "+k)
    if v["live_edge_us"]<v["window_start_us"]:raise ValueError("inverted live window")
    result=dict(v)
    hls=v["transport"]=="hls"
    for name in ("presented","candidate"):
        result[name]=segment(v[name],hls,name=="presented")
        if result[name] and result[name]["end_us"]>v["live_edge_us"]:raise ValueError("checkpoint ahead of observed edge")
    return result

def unavailable(scope="authorized_adapter"):
    return {"schema":"ape.live.continuity/1","scope":scope,"state":"UNVERIFIED",
            "reason":"segment_presentation_and_live_edge_not_reported",
            "live_offset_ms":None,"near_live_edge":None,"checkpoint":None,
            "candidate_action":"REQUIRE_FRESH_SEGMENT_EVIDENCE","resume_at_us":None,
            "no_replay_certified":False,"adapter_actuation_verified":False,
            "advisory_only":True,"never_seek_backward":True,
            "retain_playable_data":True,"drop_compressed_dependencies":False,
            "source_switch_authorized":False,"forced_seek_authorized":False,
            "defer_optional_effects":False}

def evaluate(v,previous,now,risk):
    out=unavailable()
    if v is None:return out,previous
    out["defer_optional_effects"]=True
    out["transport"]=v["transport"]
    if not v["is_live"]:
        out.update(state="NOT_LIVE",reason="adapter_reports_nonlive",candidate_action="DO_NOT_TREAT_AS_LIVE")
        return out,previous
    if v["sample_age_ms"]>2000 or v["edge_age_ms"]>max(2000,2*v["segment_duration_ms"]):
        out.update(state="STALE",reason="stale_presentation_or_edge")
        return out,previous
    key=(v["source_ref"],v["timeline_ref"],v["transport"])
    if previous and previous["key"]!=key:
        out.update(state="TIMELINE_UNVERIFIED",reason="source_or_timeline_changed_rebind_required")
        return out,previous
    prev=previous or {"key":key,"checkpoint":None,"edge":v["live_edge_us"],"edge_advanced_at":now}
    if v["live_edge_us"]<prev["edge"]:
        out.update(state="EDGE_REGRESSION",reason="live_edge_moved_backward")
        return out,previous
    state=dict(prev)
    if v["live_edge_us"]>prev["edge"]:
        state.update(edge=v["live_edge_us"],edge_advanced_at=now)
    old=prev["checkpoint"];p=v["presented"]
    progression="NO_CHECKPOINT"
    if p is not None:
        if old is None:state["checkpoint"]=p;progression="INITIAL_CHECKPOINT"
        elif p==old:progression="SAME_CHECKPOINT"
        elif p["index"]<=old["index"] or p["start_us"]<old["end_us"] or (v["transport"]=="hls" and p["media_sequence"]<=old["media_sequence"]):
            out.update(state="REPLAY_OR_ROLLBACK_OBSERVED",reason="nonmonotonic_presentation",checkpoint=old,
                       candidate_action="SUPPRESS_ALREADY_PRESENTED_RANGE",resume_at_us=old["end_us"])
            return out,previous
        else:
            contiguous=p["index"]==old["index"]+1 and p["start_us"]==old["end_us"]
            if v["transport"]=="hls":contiguous=contiguous and p["media_sequence"]==old["media_sequence"]+1 and p["discontinuity_sequence"]>=old["discontinuity_sequence"]
            state["checkpoint"]=p
            progression="CONTIGUOUS_CHECKPOINT" if contiguous else "GAP_OR_UNOBSERVED_PRESENTATIONS"
    cp=state["checkpoint"]
    out.update(checkpoint=cp,progression=progression)
    if cp is None:return out,state
    if cp["end_us"]>v["live_edge_us"]:
        out.update(state="EDGE_REGRESSION",reason="edge_before_checkpoint");return out,previous
    offset=(v["live_edge_us"]-cp["end_us"])/1000
    near=offset<=v["target_latency_ms"]+v["segment_duration_ms"]
    out.update(live_offset_ms=round(offset,3),near_live_edge=near,target_latency_ms=v["target_latency_ms"])
    c=v["candidate"]
    if c:
        hls=v["transport"]=="hls"
        if c["end_us"]<=cp["end_us"] or (hls and c["media_sequence"]<=cp["media_sequence"]):
            out.update(state="REPLAY_CANDIDATE",reason="segment_already_presented",
                       candidate_action="RESELECT_FORWARD_SEGMENT",resume_at_us=cp["end_us"])
            return out,state
        if c["start_us"]<cp["end_us"]:
            out.update(state="OVERLAP_CANDIDATE",reason="candidate_overlaps_presented_range",
                       candidate_action="SUPPRESS_ALREADY_PRESENTED_RANGE",resume_at_us=cp["end_us"])
            return out,state
        if c["start_us"]>cp["end_us"] or (hls and c["media_sequence"]!=cp["media_sequence"]+1):
            out.update(state="FORWARD_GAP",reason="candidate_not_contiguous",candidate_action="VERIFY_FORWARD_BOUNDARY",resume_at_us=cp["end_us"])
            return out,state
        out.update(candidate_action="CONTIGUOUS_FORWARD_CANDIDATE",resume_at_us=cp["end_us"])
    if now-state["edge_advanced_at"]>max(3.0,2*v["segment_duration_ms"]/1000):
        out.update(state="EDGE_NOT_ADVANCING",reason="observed_live_edge_stalled");return out,state
    if cp["end_us"]<v["window_start_us"]:
        out.update(state="BEHIND_LIVE_WINDOW",reason="checkpoint_no_longer_in_window",candidate_action="VERIFY_FORWARD_BOUNDARY");return out,state
    if progression=="GAP_OR_UNOBSERVED_PRESENTATIONS":
        out.update(state="GAP_OR_UNOBSERVED_PRESENTATIONS",reason="checkpoint_gap_not_certified");return out,state
    if not near:
        out.update(state="BEHIND_TARGET",reason="live_offset_above_safe_target",
                   candidate_action="RETAIN_AND_VERIFY_SAFE_FORWARD_RECOVERY" if risk else "EVALUATE_SAFE_FORWARD_RECOVERY")
        return out,state
    if risk:
        out.update(state="LIVE_EDGE_WITH_CONTINUITY_RISK",reason="existing_continuity_guard_active");return out,state
    out.update(state="NEAR_LIVE_EDGE_OBSERVED",reason="fresh_adapter_checkpoint_and_edge",defer_optional_effects=False)
    return out,state
