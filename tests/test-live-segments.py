import sys,pathlib,unittest,json,tempfile,uuid
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"server"))
from live_continuity import validate,evaluate
from runtime import Runtime
from ara_feedback import Feedback

def seg(n,start,end,index=None,disc=0):
    x={"media_sequence":n,"discontinuity_sequence":disc,"start_us":start,"end_us":end}
    if index is not None:x["index"]=index
    return x
def sample(**kw):
    q=dict(schema="ape.live.segments/1",source_ref="a"*64,timeline_ref="b"*64,transport="hls",is_live=True,
           sample_age_ms=10,edge_age_ms=100,window_start_us=0,live_edge_us=10000000,target_latency_ms=5000,
           segment_duration_ms=2000,presented=seg(2,4000000,6000000,1),candidate=seg(3,6000000,8000000))
    q.update(kw);return q
class TestLiveSegments(unittest.TestCase):
    def e(self,v,p=None,now=0,risk=False):return evaluate(validate(v),p,now,risk)
    def test_missing_not_certified(self):
        a,s=self.e(None);self.assertEqual(a["state"],"UNVERIFIED");self.assertFalse(a["no_replay_certified"])
    def test_near_edge(self):
        a,s=self.e(sample())
        self.assertEqual(a["state"],"NEAR_LIVE_EDGE_OBSERVED")
        self.assertEqual(a["candidate_action"],"CONTIGUOUS_FORWARD_CANDIDATE")
        self.assertEqual(a["live_offset_ms"],4000)
        self.assertFalse(a["adapter_actuation_verified"]);self.assertFalse(a["forced_seek_authorized"])
    def test_retry_report_not_replay(self):
        a,s=self.e(sample());a,s=self.e(sample(),s,1)
        self.assertEqual(a["progression"],"SAME_CHECKPOINT")
    def test_duplicate(self):
        a,s=self.e(sample())
        a,s=self.e(sample(candidate=seg(2,4000000,6000000)),s,1)
        self.assertEqual(a["state"],"REPLAY_CANDIDATE")
        self.assertEqual(a["resume_at_us"],6000000)
        self.assertFalse(a["drop_compressed_dependencies"])
    def test_overlap(self):
        a,s=self.e(sample(candidate=seg(3,5000000,7000000)))
        self.assertEqual(a["state"],"OVERLAP_CANDIDATE")
    def test_gap(self):
        a,s=self.e(sample(candidate=seg(4,8000000,10000000)))
        self.assertEqual(a["state"],"FORWARD_GAP")
    def test_replay_keeps_checkpoint(self):
        a,s=self.e(sample())
        a,t=self.e(sample(presented=seg(1,2000000,4000000,2)),s,1)
        self.assertEqual(a["state"],"REPLAY_OR_ROLLBACK_OBSERVED")
        self.assertEqual(t["checkpoint"],s["checkpoint"])
    def test_contiguous(self):
        a,s=self.e(sample())
        a,s=self.e(sample(presented=seg(3,6000000,8000000,2),candidate=seg(4,8000000,10000000)),s,1)
        self.assertEqual(a["progression"],"CONTIGUOUS_CHECKPOINT")
    def test_unobserved(self):
        a,s=self.e(sample())
        a,s=self.e(sample(presented=seg(4,8000000,10000000,3),candidate=None),s,1)
        self.assertEqual(a["state"],"GAP_OR_UNOBSERVED_PRESENTATIONS")
    def test_timeline_change(self):
        a,s=self.e(sample());a,t=self.e(sample(timeline_ref="c"*64),s,1)
        self.assertEqual(a["state"],"TIMELINE_UNVERIFIED");self.assertEqual(t,s)
    def test_stale_and_regression(self):
        a,s=self.e(sample())
        a,t=self.e(sample(sample_age_ms=2001),s,1);self.assertEqual(a["state"],"STALE");self.assertEqual(t,s)
        a,t=self.e(sample(live_edge_us=9000000),s,1);self.assertEqual(a["state"],"EDGE_REGRESSION");self.assertEqual(t,s)
    def test_stalled_edge(self):
        a,s=self.e(sample());a,s=self.e(sample(),s,5)
        self.assertEqual(a["state"],"EDGE_NOT_ADVANCING")
    def test_behind_target(self):
        a,s=self.e(sample(live_edge_us=30000000),risk=True)
        self.assertEqual(a["state"],"BEHIND_TARGET")
        self.assertFalse(a["forced_seek_authorized"]);self.assertTrue(a["retain_playable_data"])
    def test_behind_window(self):
        a,s=self.e(sample(window_start_us=8000000,candidate=None))
        self.assertEqual(a["state"],"BEHIND_LIVE_WINDOW")
    def test_archive(self):
        a,s=self.e(sample(is_live=False));self.assertEqual(a["state"],"NOT_LIVE")
    def test_invalid(self):
        for q in (sample(source_ref="https://example.invalid"),sample(candidate=seg(3,8000000,7000000)),sample(sample_age_ms=True),sample(target_latency_ms=0),sample(candidate=seg(3,8000000,12000000))):
            with self.assertRaises(ValueError):validate(q)
    def test_reconnect_generation_keeps_cursor(self):
        cfg=json.loads((ROOT/"server/APE-Fusion-Premium-OTT-API.json").read_bytes())["_meta"]["ott_navigator_api"]
        now=[0.]
        rt=Runtime(cfg["runtime_contract"]["profile_index"],cfg["live_governor"],lambda:now[0])
        base=dict(session_id="00000000-0000-4000-8000-000000000002",profile_id="P5",generation=1,seq=1,download_bytes=4000000,download_ms=1000,source_bitrate_mbps=10,buffer_s=10,render_p95_ms=3,presented_fps=50)
        rt.ingest(dict(base,live_segments=sample()));now[0]=1
        b=rt.ingest(dict(base,generation=2,live_segments=sample(candidate=seg(2,4000000,6000000))))
        self.assertEqual(b["live_segments"]["state"],"REPLAY_CANDIDATE")
        self.assertTrue(b["defer_optional_postprocessing"]);self.assertTrue(b["continuity"]["defer_optional_effects"])
        self.assertFalse(b["live_segments"]["adapter_actuation_verified"])
    def test_ara_does_not_claim_control(self):
        cfg=json.loads((ROOT/"server/APE-Fusion-Premium-OTT-API.json").read_bytes())["_meta"]["ott_navigator_api"]
        with tempfile.TemporaryDirectory() as d:
            fb=Feedback(cfg["runtime_contract"]["profile_index"],pathlib.Path(d)/"summary.json")
            a=fb.ingest(dict(session_id=str(uuid.uuid4()),seq=1,phase="native",profile_id=None,ack=None,observations=dict(playing=True,fixture=False,sample_age_ms=0)))
            r=a["effective_policy"]["live_segment_continuity"]
            self.assertEqual(r["state"],"UNVERIFIED")
            self.assertFalse(r["adapter_actuation_verified"]);self.assertEqual(a["action"],"hold_native")
            self.assertLess(len(json.dumps(a)),32768)
if __name__=="__main__":unittest.main(verbosity=2)
