import pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'server'))
from adaptive_observer import issue,receipt
class TestObserver(unittest.TestCase):
    def test_invalid_backoff_and_recover(self):
        o={'sample_age_ms':5}
        self.assertEqual(issue(1,'native',o,{'invalid_capture_report_streak':2,'capture_valid':False})['poll_ms'],1000)
        cmd=issue(2,'native',o,{'invalid_capture_report_streak':3,'capture_valid':False})
        self.assertEqual(cmd['poll_ms'],2000)
        self.assertFalse(cmd['video_apply_authorized'])
        self.assertFalse(cmd['media_projection_capture_changed'])
        self.assertEqual(issue(3,'native',o,{'invalid_capture_report_streak':0,'capture_valid':True})['poll_ms'],1000)
    def test_stale_and_fixture(self):
        q={'invalid_capture_report_streak':16,'capture_valid':False}
        self.assertEqual(issue(1,'native',{'sample_age_ms':2001},q)['poll_ms'],1000)
        self.assertIsNone(issue(1,'native',{'fixture':True},q))
        self.assertIsNone(issue(1,'enhanced',{},q))
    def test_bound_receipt(self):
        cmd=issue(5,'native',{'sample_age_ms':0},{'capture_valid':False,'invalid_capture_report_streak':3})
        old={'observer_command':cmd,'seen':10}
        a={'seq':5,'action':'hold_native','result':'observed'}
        o={'ara_observer_seq':5,'ara_observer_interval_ms':2000,'ara_observer_gap_ms':2020,'sample_age_ms':5}
        self.assertEqual(receipt(o,a,old,12.1)['status'],'client_reported_schedule_consistent')
        self.assertEqual(receipt(dict(o,ara_observer_gap_ms=1000),a,old,11)['status'],'schedule_mismatch')
        self.assertEqual(receipt(dict(o,ara_observer_seq=4),a,old,12)['status'],'unmatched_report')
        self.assertEqual(receipt(dict(o,ara_observer_interval_ms=1000),a,old,12)['status'],'unmatched_report')
        self.assertEqual(receipt(dict(o,sample_age_ms=3000),a,old,12)['status'],'stale_report')
        self.assertEqual(receipt({},a,old,12)['status'],'not_reported')
        self.assertEqual(receipt(dict(o,ara_observer_gap_ms=2020.0),a,old,12)['status'],'invalid_report')
        self.assertFalse(receipt(o,a,old,12.1)['physical_capture_or_video_verified'])
if __name__=='__main__':unittest.main(verbosity=2)
