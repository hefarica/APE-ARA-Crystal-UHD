import pathlib,sys,unittest,json,tempfile,subprocess,shutil,hashlib
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'server'))
sys.path.insert(0,str(ROOT/'server'/'antigrain'))
from antigrain_registry import P,L,V,summary,advice,POLICY_SHA
from worker import graph,process
class Tests(unittest.TestCase):
    def test_profile_integrity(self):
        self.assertEqual(len(P['profiles']),12)
        self.assertTrue(summary(P['master_sha256'])['active_master_matches'])
        self.assertFalse(summary('0'*64)['active_master_matches'])
        for p in P['profiles'].values():
            self.assertFalse(p['grain_synthesis'])
            self.assertEqual(p['decoder_loop_filter'],'default')
            self.assertTrue(p['preserve_native_raster'])
            self.assertFalse(p['live_authorized'])
            self.assertTrue(all('noise=' not in v and 'unsharp' not in v for v in p['levels'].values()))
    def test_historical_exact_copies(self):
        for n,key in [('ape_profile_resolver.lua','resolver_sha'),('ape_profile_resolver_science_safe.lua','science_safe_resolver_sha')]:
            raw=(ROOT/'server'/'antigrain'/'legacy'/n).read_bytes()
            self.assertEqual(hashlib.sha1(('blob '+str(len(raw))+'\0').encode()+raw).hexdigest(),P['historical_provenance'][key])
    def test_all_lua_profiles_and_levels(self):
        for pid,p in P['profiles'].items():
            w,h=p['reference_source_px']
            for level in range(5):
                self.assertEqual(graph(pid,w,h,p['reference_fps'],level),p['levels'][str(level)])
    def test_unknown_and_geometry_mismatch(self):
        with self.assertRaises(subprocess.CalledProcessError):graph('P4',1280,720,60,3)
        with self.assertRaises(subprocess.CalledProcessError):graph('P6',1280,720,30,3)
        with self.assertRaises(subprocess.CalledProcessError):graph('P4.55',1280,720,30,3)
        self.assertEqual(graph('unassigned',640,360,30,3),P['bands']['sd']['3'])
    def test_actual_filter_and_formats(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=pathlib.Path(tmp)
            for bits in (8,10):
                w,h,n=64,32,6
                fmt='yuv420p' if bits==8 else 'yuv420p10le';scale=2**(bits-8);raw=bytearray()
                for t in range(n):
                    for i in range(w*h*3//2):
                        value=(100+((i*7+t*13)%17)-8)*scale
                        raw.extend(value.to_bytes(2 if bits==10 else 1,'little'))
                src=d/f'input-{bits}.raw';src.write_bytes(raw)
                out=d/f'output-{bits}.raw'
                r=process(src,out,'unassigned',w,h,30,3,fmt,n)
                self.assertEqual(len(out.read_bytes()),len(raw))
                self.assertNotEqual(out.read_bytes(),bytes(raw))
                self.assertEqual(r['output_px'],[w,h]);self.assertFalse(r['live_authorized'])
    def test_reference_not_actuation(self):
        o={'sample_age_ms':10,'source_width':1280,'source_height':720,'source_fps':30}
        a=advice(o,{}, {'profile_id':'P4','profile_assigned':True})
        self.assertEqual(a['profile_reference'],'P4');self.assertEqual(a['candidate_level'],3)
        self.assertEqual(a['applied_filters'],[]);self.assertFalse(a['live_authorized'])
        a=advice(dict(o,source_fps=60),{}, {'profile_id':'P4','profile_assigned':True})
        self.assertIsNone(a['profile_reference'])
        a=advice({}, {'hud':{'height_label':720,'interlaced_label':False}}, {})
        self.assertEqual(a['source_scope'],'height_only_hud')
        self.assertEqual(a['candidate_level'],3);self.assertIsNone(a['profile_reference'])
        self.assertIsNone(advice({}, {}, {})['candidate_level'])
        self.assertFalse(advice(dict(o,hdr=True),{}, {})['live_authorized'])
    def test_independent_evidence(self):
        self.assertTrue(V['record']['rows'][0]['quality_gate_lab'])
        self.assertGreater(V['record']['rows'][0]['throughput_fps'],30)
        self.assertGreater(V['clean_reference']['luma_mse_filtered'],0)
if __name__=='__main__':unittest.main(verbosity=2)
