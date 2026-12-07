import json,pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'server'))
from codec_hardware import preference,rank_variants,avc_detail,valid_codec_identifier,plan_variants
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
            self.assertEqual(p['preferred_order'][:4],['hvc1_main10','hev1_main10','hevc_main10_native','avc'])
            self.assertEqual(p['historical_preferred_order'],INDEX[pid]['native_codec_policy']['preferred_order'])
            self.assertFalse(p['change_active_source'])
            self.assertTrue(r['hardware_assistance']['preserve_canary_and_all_profiles'])
    def test_hevc_aliases_not_fabricated(self):
        for x in ('H.265','H265','HVC1','HEV1','HEVC','video/hevc','MPEG-H Part 2','HEVC Main 10','c2.amlogic.hevc.decoder'):
            self.assertEqual(classify_codec(x),'hevc_other')
            self.assertTrue(valid_codec_identifier(x))
            r,_=evaluate(INDEX,'P1',{'source_codec':x},None,0,0)
            n=r['codec_policy']['normalized_family']
            self.assertEqual(n['source_identifier'],x)
            self.assertFalse(n['main10_label_declared'])
            self.assertFalse(n['main10_metadata_verified'])
            self.assertEqual(n['preferred_variant_search_patterns'],['hvc1.2.*','hev1.2.*'])
        self.assertFalse(valid_codec_identifier('https://example.org/private'))
    def test_generic_main10_verified_before_avc(self):
        avc=variant('avc1.640028')
        hevc=variant('H.265',profile_idc=2,profile_verified=True)
        self.assertEqual(rank_variants([avc,hevc],REF,classify_codec)[0],hevc)
        self.assertEqual(rank_variants([avc,dict(hevc,profile_verified=False)],REF,classify_codec)[0],avc)
        self.assertEqual(rank_variants([avc,dict(hevc,profile_idc=1)],REF,classify_codec)[0],avc)
        self.assertEqual(rank_variants([avc,dict(hevc,codec='c2.amlogic.hevc.decoder')],REF,classify_codec),[avc])
        self.assertEqual(rank_variants([avc,dict(hevc,codec='hvc1.2.4.L153.B0',profile_idc=1)],REF,classify_codec),[avc])
    def test_api_plan_preserves_native_identifier_and_lock(self):
        a=variant('H.265',id='hevc',profile_idc=2,profile_verified=True)
        b=variant('avc1.640028',id='avc')
        for v in (a,b):v.pop('active')
        req={'reference':REF,'variants':[b,a]}
        q=plan_variants(req)
        self.assertEqual(q['recommended_variant_id'],'hevc')
        self.assertFalse(q['actual_variant_selected'])
        self.assertFalse(q['server_verified_source_metadata'])
        self.assertIsNone(plan_variants(dict(req,reference=dict(REF,active=True)))['recommended_variant_id'])
        with self.assertRaises(ValueError):plan_variants(dict(req,variants=[dict(a,url='https://example.org/private')]))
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
    def test_device_grid_and_aisr(self):
        from device_codec_inventory import summary
        s=summary()
        self.assertEqual(s["hevc_main10"],{"tested":50,"declared_supported":50})
        self.assertEqual(s["avc_high10"],{"tested":50,"declared_supported":0})
        self.assertEqual(s["avc_high"],{"tested":50,"declared_supported":48})
        self.assertEqual(s["aisr"]["last_ui_observation"],"enabled")
        self.assertFalse(s["aisr"]["per_frame_execution_verified"])
    def test_scoped_hardware_rejects_incompatible_profiles(self):
        from device_codec_inventory import DEVICE_ID
        a=variant('avc1.6e0028',id='high10')
        b=variant('avc1.640028',id='high')
        h=variant('hvc1.2.4.L153.B0',id='hevc')
        x=variant('hvc1.2.4.L180.B0',id='level6')
        for v in (a,b,h,x):v.pop('active')
        req={'reference':REF,'variants':[a,b,h,x],'device_capability_id':DEVICE_ID}
        q=plan_variants(req)
        self.assertEqual(q['ordered_variant_ids'],['hevc','high'])
        self.assertEqual(q['device_capability_checks']['high10']['status'],'DECLARED_UNSUPPORTED')
        self.assertEqual(q['device_capability_checks']['level6']['status'],'DECLARED_UNSUPPORTED')
        self.assertFalse(q['live_device_binding_verified'])
        self.assertFalse(q['actual_variant_selected'])
    def test_scoped_4k60_prefers_hevc_and_rejects_avc(self):
        from device_codec_inventory import DEVICE_ID
        ref=dict(REF,width=3840,height=2160,fps=59.94,bitrate_mbps=20)
        a=variant('avc1.640033',id='avc',width=3840,height=2160,fps=59.94,bitrate_mbps=20)
        b=variant('H.265',id='hevc',width=3840,height=2160,fps=59.94,bitrate_mbps=20,profile_verified=True,profile_idc=2,level_idc=153,tier='h')
        for v in (a,b):v.pop('active')
        q=plan_variants({'reference':ref,'variants':[a,b],'device_capability_id':DEVICE_ID})
        self.assertEqual(q['ordered_variant_ids'],['hevc'])
        self.assertEqual(q['device_capability_checks']['avc']['status'],'DECLARED_UNSUPPORTED')
        self.assertEqual(q['device_capability_checks']['hevc']['status'],'DECLARED_SUPPORTED')
        self.assertEqual(plan_variants({'reference':ref,'variants':[dict(b,fps=55)],'device_capability_id':DEVICE_ID})['device_capability_checks']['hevc']['status'],'NOT_TESTED')
    def test_config_contract(self):
        c=visual_config('a'*64,INDEX)['integrated_contract']['codec_hardware_preference']
        self.assertEqual(c,preference())
        self.assertFalse(c['vendor_aisr']['per_frame_execution_verified'])
        self.assertFalse(c['vendor_aisr']['remote_actuation_authorized'])
if __name__=='__main__':unittest.main(verbosity=2)
