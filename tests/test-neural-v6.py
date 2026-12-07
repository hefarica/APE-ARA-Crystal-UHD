import pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'server'))
from source_intelligence import describe
from neural_registry import registry,advice,visual_config
class NeuralTests(unittest.TestCase):
    def test_hud_fresh(self):
        d=describe(dict(sample_age_ms=10,ott_hud_age_ms=50,ott_hud_epoch=4,ott_hud_height=720,
          ott_hud_interlaced=0,ott_hud_nominal_fps=60,ott_hud_bitrate_mbps=4.0))
        self.assertEqual(d['hud']['height_label'],720);self.assertEqual(d['hud']['nominal_fps_label'],60)
        self.assertFalse(d['source_width_verified']);self.assertFalse(d['cadence_verified'])
        self.assertFalse(d['used_for_live_neural_admission'])
        self.assertEqual(d['height_reference']['height_scale'],3)
        self.assertEqual(d['height_reference']['nominal_inference_capacity_fps'],78)
        self.assertIsNone(d['height_reference']['pixel_ratio'])
        self.assertFalse(d['height_reference']['apply_authorized'])
    def test_hud_height_reference_proportional(self):
        for height,factor in ((360,6),(480,4.5),(720,3),(1080,2),(2160,1)):
            o=dict(sample_age_ms=1,ott_hud_age_ms=5,ott_hud_epoch=1,ott_hud_height=height,ott_hud_interlaced=0)
            d=describe(o)
            self.assertEqual(d['height_reference']['height_scale'],factor)
            self.assertIsNone(d['height_reference']['source_width'])
            self.assertIsNone(describe(dict(o,ott_hud_interlaced=1))['height_reference'])

    def test_hud_stale_or_bad(self):
        for o in ({},{'sample_age_ms':2001},{'sample_age_ms':100,'ott_hud_age_ms':2950,'ott_hud_epoch':4,'ott_hud_height':720,'ott_hud_interlaced':0},
                  {'sample_age_ms':10,'ott_hud_age_ms':10,'ott_hud_epoch':1.5,'ott_hud_height':720,'ott_hud_interlaced':0}):
            self.assertIsNone(describe(o)['hud'])
    def test_registry(self):
        r=registry();self.assertEqual(len(r['results']),6)
        self.assertTrue(r['trained_model']);self.assertFalse(r['live_authorized'])
        self.assertTrue(all(not x['runtime_qualified'] for x in r['results']))
        self.assertTrue(r['results'][1]['lab_quality_candidate'])
        self.assertFalse(r['results'][-1]['lab_quality_candidate'])
        h=r['hybrid_lab'];self.assertEqual(h['frames'],250);self.assertEqual(h['protected_pixel_changes'],0)
        self.assertEqual(h['explicit_roi_coverage'],1);self.assertLess(h['heuristic_roi_recall'],1)
        self.assertFalse(h['automatic_semantic_mask_verified']);self.assertFalse(h['live_authorized'])
    def test_advice(self):
        a=advice({'source_width':640,'source_height':480},describe({}))
        self.assertTrue(a['geometry_lab_result_available'])
        self.assertEqual(a['applied_models'],[]);self.assertFalse(a['live_authorized'])
    def test_integrated(self):
        v=visual_config('a'*64,['P0','P1'])
        i=v['integrated_contract'];self.assertEqual(i['master_sha256'],'a'*64)
        self.assertEqual(len(i['policies']),4);self.assertFalse(i['live_video_processing_authorized'])
if __name__=='__main__':unittest.main(verbosity=2)
