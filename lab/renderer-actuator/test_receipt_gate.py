import unittest
from receipt_gate import assess
def row(stage="native"):
    return dict(stage=stage,synthetic_only=True,ott_live_verified=False,reason="window",
                sampled=True,nonblack=True,playing=True,elapsed_ms=5500,first_frame_ms=500,
                decoder_rendered=160,decoder_dropped=0,source_width=1280,source_height=720,
                effect_draws=160,output_width=1280,output_height=720)
class Test(unittest.TestCase):
    def test_native_spatial(self):
        self.assertTrue(assess(row(),row("native_spatial"))["pass"])
    def test_black_surface(self):
        r=row("native_spatial");r["nonblack"]=False
        self.assertFalse(assess(row(),r)["pass"])
    def test_dropped(self):
        r=row("native_spatial");r["decoder_dropped"]=3
        self.assertFalse(assess(row(),r)["pass"])
    def test_cannot_upgrade_to_live(self):
        r=row("native_spatial");r["ott_live_verified"]=True
        self.assertFalse(assess(row(),r)["pass"])
    def test_missing(self):
        r=row("native_spatial");r.pop("effect_draws")
        self.assertFalse(assess(row(),r)["pass"])
    def test_scale(self):
        r=row("scale_1440_candidate");r.update(output_width=2560,output_height=1440)
        self.assertTrue(assess(row(),r)["pass"])
    def test_scale_limit(self):
        r=row("scale_1440_candidate");r.update(output_width=1920,output_height=1080)
        self.assertFalse(assess(row(),r)["pass"])
if __name__=="__main__":unittest.main(verbosity=2)
