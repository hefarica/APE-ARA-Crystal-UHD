import pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'server'))
from native_perceptual import summary,advice
from neural_registry import visual_config
class Tests(unittest.TestCase):
    def test_native_raster_and_lcevc(self):
        s=summary();self.assertEqual(s["processing_reference_px"],[3840,2160]);self.assertEqual(s["output_reference_px"],[3840,2160])
        self.assertFalse(s["pixel_count_increase"]);self.assertFalse(s["physical_6k"])
        self.assertFalse(s["perceptual_6k_equivalence_certified"]);self.assertTrue(s["lcevc"]["native_enhancement_layer_required"])
        self.assertTrue(s["supersampling_rejected"]["panel_regression"]);self.assertTrue(s["preserve_canary_and_profiles"])
    def test_quality_candidates(self):
        s={m["codec"]:m for m in summary()["models"]}
        self.assertTrue(s["libx264"]["quality_gate_lab"])
        self.assertFalse(s["libx265"]["quality_gate_lab"])
        for m in s.values():
            self.assertTrue(m["trained_model"]);self.assertFalse(m["live_authorized"])
            self.assertTrue(all(r["protected_pixel_changes"]==0 and r["output_px"]==[3840,2160] for r in m["four_k_results"]))
    def test_advice(self):
        o={"source_width":3840,"source_height":2160,"sample_age_ms":10}
        d=advice(o,{},{"classification":"avc"})
        self.assertEqual(d["output_px"],[3840,2160]);self.assertTrue(d["lab_quality_gate"])
        self.assertEqual(d["applied_filters"],[]);self.assertFalse(d["live_authorized"])
        h=advice(o,{},{"classification":"hvc1_main10"})
        self.assertFalse(h["lab_quality_gate"])
        self.assertIsNone(advice(dict(o,sample_age_ms=2001),{},{} )["output_px"])
        self.assertEqual(advice({},{"hud":{"height_label":2160,"interlaced_label":False}},{} )["status"],"conditional_2160p_label_only")
        self.assertEqual(advice(dict(o,source_height=1080),{},{} )["status"],"existing_non_uhd_policies_preserved")
    def test_config(self):
        self.assertEqual(visual_config("a"*64,["P0"])["integrated_contract"]["native_perceptual_4k"],summary())
if __name__=="__main__":unittest.main(verbosity=2)
