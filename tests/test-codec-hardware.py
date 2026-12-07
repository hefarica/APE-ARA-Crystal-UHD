import json,pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'server'))
from codec_hardware import preference,rank_variants,avc_detail
from crystal_realtime import classify_codec,evaluate
from neural_registry import visual_config
MASTER=json.loads((ROOT/'server/APE-Fusion-Premium-OTT-API.json').read_bytes())
INDEX=MASTER['_meta']['ott_navigator_api']['runtime_contract']['profile_index']
REF=dict(active=False,source_id='fixture-a',width=1920,height=1080,fps=29.97,bitrate_mbps=4.8,dynamic_range='SDR')
def variant(codec,**kw):
    return dict(dict(REF,codec=codec,offered_native=True,metadata_verified=True,hardware_compatible=True,sustainable=True),**kw)
class Tests(unittest.TestCase):
    def test_all_profiles_preserve_historical_and_change_effective_order(self):
        for pid in INDEX:
            r,_=evaluate(INDEX,pid,{'source_codec':'avc1.640028'},None,0,0)
            p=r['codec_policy']
            self.assertEqual(p['preferred_order'][:3],['hvc1_main10','hev1_main10','avc'])
            self.assertEqual(p['historical_preferred_order'],INDEX[pid]['native_codec_policy']['preferred_order'])
            self.assertFalse(p['change_active_source'])
            self.assertTrue(r['hardware_assistance']['preserve_canary_and_all_profiles'])
    def test_avc_first_fallback(self):
        vs=[variant('av01.0.08M.10'),variant('hvc1.1.6.L153.B0'),variant('avc1.640028'),variant('avc1.4d0028')]
        out=rank_variants(vs,REF,classify_codec)
        self.assertEqual(out[0]['codec'],'avc1.640028')
        self.assertEqual(out[1]['codec'],'avc1.4d0028')
    def test_main10_precedence(self):
        vs=[variant('avc1.640028'),variant('hvc1.2.4.L153.B0'),variant('hev1.2.4.L153.B0')]
        self.assertEqual([v['codec'] for v in rank_variants(vs,REF,classify_codec)],[vs[1]['codec'],vs[2]['codec'],vs[0]['codec']])
    def test_only_compatible_high10(self):
        hi=variant('avc1.6e0028',hardware_compatible=False);safe=variant('avc1.640028')
        self.assertEqual(rank_variants([hi,safe],REF,classify_codec),[safe])
        hi['hardware_compatible']=True
        self.assertEqual(rank_variants([hi,safe],REF,classify_codec)[0],hi)
        self.assertFalse(avc_detail(hi['codec'])['actual_bit_depth_verified'])
    def test_preservation_gates(self):
        good=variant('avc1.640028')
        for changes in ({'source_id':'other'},{'width':1280},{'fps':25},{'bitrate_mbps':3},{'dynamic_range':'HDR'},{'sustainable':False},{'metadata_verified':False}):
            self.assertEqual(rank_variants([dict(good,**changes)],REF,classify_codec),[])
        self.assertEqual(rank_variants([good],dict(REF,active=True),classify_codec),[])
    def test_dolby_vision(self):
        ref=dict(REF,dynamic_range='dolby_vision')
        a=variant('hvc1.2.4.L153.B0',dynamic_range='dolby_vision')
        b=variant('dvh1.05.06',dynamic_range='dolby_vision')
        self.assertEqual(rank_variants([a,b],ref,classify_codec),[b])
    def test_config_contract(self):
        c=visual_config('a'*64,INDEX)['integrated_contract']['codec_hardware_preference']
        self.assertEqual(c,preference())
        self.assertFalse(c['vendor_aisr']['per_frame_execution_verified'])
        self.assertFalse(c['vendor_aisr']['remote_actuation_authorized'])
if __name__=='__main__':unittest.main(verbosity=2)
