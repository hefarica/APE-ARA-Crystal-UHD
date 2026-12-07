import json,math,pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'server'))
from equivalent_uhd import POLICY,geometry,resolve
class TestEquivalentUhd(unittest.TestCase):
    def test_anchor_4_3(self):
        g=geometry(640,480)
        self.assertEqual(g['active_reference_px'],[2880,2160])
        self.assertEqual(g['linear_scale'],4.5)
        self.assertEqual(g['pixel_ratio'],20.25)
        self.assertEqual(g['reference_caps']['cas_luma_max'],.10)
    def test_anchor_anamorphic(self):
        g=geometry(640,480,4,3)
        self.assertEqual(g['active_reference_px'],[3840,2160])
        self.assertEqual(g['linear_scale'],4.5)
    def test_exact_tiers(self):
        for w,h,s,a in ((640,360,6,36),(1024,576,3.75,14.0625),(1280,720,3,9),(1920,1080,2,4),(2560,1440,1.5,2.25)):
            g=geometry(w,h);self.assertEqual(g['linear_scale'],s);self.assertEqual(g['pixel_ratio'],a)
    def test_all_twelve(self):
        for pid in POLICY['profile_ids']:
            for w,h in POLICY['reference_dimensions']:
                r=resolve(pid,{'source_width':w,'source_height':h,'source_sar_num':1,'source_sar_den':1,'sample_age_ms':10},{'state':'active'})
                self.assertEqual(r['profile_id'],pid);self.assertFalse(r['apply_authorized']);self.assertEqual(r['action'],'hold_native')
                if r['reference']['reference_caps']:
                    self.assertEqual(r['reference']['reference_caps']['cas_chroma'],0)
                    self.assertLessEqual(r['reference']['reference_caps']['cas_luma_max'],.12)
    def test_unknown(self):
        r=resolve(None,{},{});self.assertIsNone(r['reference']);self.assertEqual(r['status'],'source_geometry_unknown')
        r=resolve('P0',{'source_width':640,'source_height':480,'sample_age_ms':10},{})
        self.assertEqual(r['status'],'square_pixel_reference_only_sar_unknown');self.assertFalse(r['apply_authorized'])
    def test_stale_and_invalid(self):
        for obs in ({'source_width':640,'source_height':480,'sample_age_ms':2001},{'source_width':640.5,'source_height':480,'sample_age_ms':1},{'source_width':math.nan,'source_height':480,'sample_age_ms':1}):
            self.assertIsNone(resolve(None,obs,{})['reference'])
    def test_native_uhd(self):
        for w,h in ((3840,2160),(7680,4320)):
            g=geometry(w,h);self.assertIsNone(g['active_reference_px']);self.assertIsNone(g['reference_caps'])
    def test_policy_identical(self):
        self.assertEqual((ROOT/'config/Crystal-UHD-Equivalent-Policy.json').read_bytes(),(ROOT/'server/Crystal-UHD-Equivalent-Policy.json').read_bytes())
if __name__=='__main__':unittest.main(verbosity=2)
