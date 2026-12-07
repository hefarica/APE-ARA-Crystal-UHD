import sys, pathlib, unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'server'))
from live_acceptance import evaluate
class TestLiveAcceptance(unittest.TestCase):
    def check(self,fps,hz,expected):
        r=evaluate({'source_fps':fps,'display_hz':hz,'playing':True,'sample_age_ms':10},{'state':'active'},{})
        self.assertEqual(r['cadence_observation'],expected)
        self.assertFalse(r['apply_authorized'])
        self.assertEqual(r['runtime_action'],'hold_native')
        self.assertEqual(r['joint_certification'],'NOT_VERIFIED')
    def test_25_to_50(self): self.check(25,50,'PASS')
    def test_2997_to_5994(self): self.check(30000/1001,60000/1001,'PASS')
    def test_50_to_5994(self): self.check(50,59.94,'FAIL')
    def test_5994_to_50(self): self.check(60000/1001,50,'FAIL')
    def test_unknown(self): self.check(None,59.94,'UNKNOWN')
    def test_bad_data(self): self.check(float('nan'),59.94,'UNKNOWN')
    def test_unavailable_and_pressure(self):
        r=evaluate({'source_fps':25,'display_hz':50,'playing':False,'sample_age_ms':3001},{'state':'dark_or_unavailable'},{'decoder_pressure':True})
        self.assertIn('continuity_risk',r['reasons'])
        self.assertIn('video_sample_unavailable',r['reasons'])
        self.assertIn('stale_or_unknown_observation',r['reasons'])
        self.assertFalse(r['apply_authorized'])
if __name__=='__main__':unittest.main(verbosity=2)
