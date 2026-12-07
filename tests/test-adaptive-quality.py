import pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'server'))
from adaptive_quality import detect,compare_lab,POLICY
def healthy(epoch=1):
    return dict(source_epoch=epoch,source_width=640,source_height=480,source_fps=60000/1001,
      source_codec='avc1.640028',source_sar_num=1,source_sar_den=1,sample_age_ms=10,
      playing=True,ready=True,buffer_ms=10000,available_ram_mib=600,thermal_status=0,
      frames_delta=60,dropped_delta=0,hardware_decoder_observed=True,hdr=False,
      protected=False,local_protection=False,source_error=False)
SCOT=dict(state='active',received_frame_age_ms=20,measurements={'scot_analysis_p95_ms':5})
PACE=dict(cadence='INTEGER_MULTIPLE',schedule_samples=60,schedule_error_p95_ms=.5,decoder_pressure=False,schedule_irregularity=False)
class TestAdaptive(unittest.TestCase):
    def test_invalid_capture_and_unknown(self):
        prev=None
        for i in range(3):
            r,prev=detect(None,{'sample_age_ms':10},{'state':'dark_or_unavailable'},{},prev)
        self.assertEqual(r['invalid_capture_report_streak'],3)
        self.assertIn('repeated_invalid_capture_reports',r['patterns'])
        self.assertEqual(r['visual_artifacts'],'NOT_VERIFIABLE');self.assertEqual(r['baseline_reports'],0)
        self.assertFalse(r['apply_authorized'])
    def test_static_compositor_not_video_freeze(self):
        from adaptive_observer import issue
        s=dict(SCOT,measurements={'scot_frames':58,'scot_motion_delta':0,'scot_analysis_p95_ms':7})
        state=None
        for i in range(1,4):
            r,state=detect('P1',healthy(),s,PACE,state)
            self.assertTrue(r['capture_transport_valid'])
            self.assertFalse(r['capture_valid'])
            self.assertEqual(r['baseline_reports'],0)
            self.assertFalse(r['video_plane_verified'])
            self.assertEqual(r['static_capture_report_streak'],i)
            self.assertNotIn('source_error',r['patterns'])
            self.assertEqual(issue(i,'native',healthy(),r)['poll_ms'],2000 if i==3 else 1000)
        self.assertIn('repeated_static_composited_samples',r['patterns'])
        r,state=detect('P1',healthy(),dict(s,measurements={'scot_frames':58,'scot_motion_delta':2}),PACE,state)
        self.assertTrue(r['capture_valid'])
        self.assertEqual(r['static_capture_report_streak'],0)
        self.assertEqual(issue(4,'native',healthy(),r)['poll_ms'],1000)
    def test_static_capture_stale_or_warming(self):
        for s in (dict(SCOT,measurements={'scot_frames':4,'scot_motion_delta':0}),dict(SCOT,received_frame_age_ms=600,measurements={'scot_frames':58,'scot_motion_delta':0})):
            r,state=detect(None,healthy(),s,PACE)
            self.assertEqual(r['static_capture_report_streak'],0)
        r,state=detect(None,dict(healthy(),sample_age_ms=2001),dict(SCOT,measurements={'scot_frames':58,'scot_motion_delta':0}),PACE)
        self.assertEqual(r['static_capture_report_streak'],0)
    def test_baseline_and_anomaly(self):
        prev=None
        for i in range(6):r,prev=detect('P1',healthy(),SCOT,PACE,prev)
        self.assertEqual(r['condition'],'OBSERVED_STABLE')
        self.assertEqual(r['baseline_reports'],6)
        r,new=detect('P1',dict(healthy(),buffer_ms=5000),SCOT,PACE,prev)
        self.assertIn('buffer_below_learned_baseline',r['patterns'])
        self.assertEqual(r['condition'],'RISK');self.assertEqual(new['buffer_history'],prev['buffer_history'])
    def test_reset_epoch_and_profile(self):
        prev=None
        for _ in range(6):_,prev=detect('P1',healthy(),SCOT,PACE,prev)
        for pid,o in [('P1',healthy(2)),('P2',healthy()),('P1',dict(healthy(),source_height=720))]:
            r,s=detect(pid,o,SCOT,PACE,prev);self.assertEqual(r['baseline_reports'],1);self.assertEqual(r['healthy_streak'],1)
    def test_no_identity_no_learning(self):
        o=healthy();del o['source_epoch']
        r,s=detect('P1',o,SCOT,PACE);self.assertEqual(r['baseline_reports'],0)
        self.assertIn('source_identity_unverified',r['unknown'])
    def test_invalid_capture_never_trains(self):
        r,s=detect('P1',healthy(),{'state':'dark_or_unavailable'},PACE)
        self.assertEqual(r['baseline_reports'],0)
        self.assertEqual(r['condition'],'UNOBSERVABLE')
    def test_no_fixture_training(self):
        r,s=detect('P1',dict(healthy(),fixture=True),SCOT,PACE);self.assertEqual(r['baseline_reports'],0)
    def test_stale_no_current_risk(self):
        r,s=detect('P1',dict(healthy(),sample_age_ms=2001,buffer_ms=0,dropped_delta=5),SCOT,PACE)
        self.assertNotIn('low_buffer',r['patterns']);self.assertEqual(r['baseline_reports'],0)
    def test_bounded(self):
        prev=None
        for _ in range(40):r,prev=detect('P0',healthy(),SCOT,PACE,prev)
        self.assertEqual(r['baseline_reports'],POLICY['window_reports'])
        self.assertEqual(r['healthy_streak'],POLICY['window_reports'])
    def test_risks_and_recovery(self):
        o=dict(healthy(),buffer_ms=100,dropped_delta=2,available_ram_mib=100,thermal_status=4)
        r,s=detect('P0',o,SCOT,dict(PACE,schedule_irregularity=True))
        self.assertEqual(r['condition'],'RISK')
        for k in ('low_buffer','decoder_drop_risk','memory_pressure','thermal_pressure','presentation_jitter'):self.assertIn(k,r['patterns'])
        for i in range(5):r,s=detect('P0',healthy(),SCOT,PACE,s)
        self.assertEqual(r['condition'],'OBSERVED_STABLE')
    def test_lab_requires_same_identity_and_all_gates(self):
        b=dict(session_id='s',profile_id='P1',source_epoch='e',roi_id='r',source_hash='a'*64,measurement_method='fixture',
          luma_overshoot_pct=4,chroma_overshoot_pct=3,contour_rms_px=.8,noise_rms=4,blocking_ratio=1.2,
          banding_metric=1,flicker_rms=.1,texture_score=1,legibility_score=1,drops=0,underruns=0,
          throughput_ratio=2,chroma_sharpen=0,added_grain=0)
        c=dict(b,luma_overshoot_pct=1,chroma_overshoot_pct=1,contour_rms_px=.4,noise_rms=3)
        r=compare_lab(b,c);self.assertTrue(r['candidate_reference_qualified']);self.assertFalse(r['live_authorized'])
        self.assertFalse(compare_lab(b,dict(c,drops=1))['candidate_reference_qualified'])
        self.assertFalse(compare_lab(b,dict(c,texture_score=.99))['candidate_reference_qualified'])
        self.assertFalse(compare_lab(b,dict(c,blocking_ratio=.7))['candidate_reference_qualified'])
        self.assertFalse(compare_lab(b,dict(c,flicker_rms=.2))['candidate_reference_qualified'])
        self.assertEqual(compare_lab(b,dict(c,source_epoch='other'))['reason'],'unmatched_measurements')
        self.assertEqual(compare_lab(b,{})['reason'],'missing_measurement')
    def test_policy_identical(self):
        self.assertEqual((ROOT/'config/Adaptive-Quality-Policy.json').read_bytes(),(ROOT/'server/Adaptive-Quality-Policy.json').read_bytes())
if __name__=='__main__':unittest.main(verbosity=2)
