import hashlib,json,pathlib,sys,unittest,tempfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"server"))
from crystal_runtime_mandate import plan,POLICY,estimate_bytes,hud_preview
from ara_feedback import Feedback
from omega_renderer import Controller
import uuid

class RuntimeMandate(unittest.TestCase):
    def p(self,w,h,profile="P5",scope="owned_external_renderer",**kw):
        args=dict(fps=50,age=5,playing=True,hdr=False)
        args.update(kw)
        return plan(w,h,profile=profile,scope=scope,**args)
    def dims(self,p):
        return [x["target_canvas_px"] for x in p["ordered_targets"]]
    def test_pinned_lab_and_old_manifest(self):
        lab=next((ROOT/"lab").glob("*v9.5.0*.json"))
        self.assertEqual(hashlib.sha256(lab.read_bytes()).hexdigest(),POLICY["lab_sha256"])
        self.assertEqual(hashlib.sha256((ROOT/"server/omega-visual-manifest.json").read_bytes()).hexdigest(),POLICY["historical_manifest_sha256"])
    def test_all_profiles_source_routes(self):
        for p in POLICY["profiles"]:
            for source,expected in [
                ((854,480),[[3840,2160],[2560,1440],[1920,1080]]),
                ((2560,1440),[[5760,3240],[3840,2160]]),
                ((3840,2160),[[7680,4320],[5760,3240]])]:
                r=self.p(*source,profile=p)
                self.assertEqual(self.dims(r),expected)
                self.assertTrue(r["synthetic_required"])
                self.assertIsNone(r["active_target"])
                self.assertTrue(r["authorization"]["authorized"])
                self.assertEqual(r["authorization"]["given_by"],"planner_9.5.1")
                self.assertEqual(r["authorization"]["missing"],[])
                self.assertTrue(r["execution_authorized"])
                self.assertFalse(r["apply_authorized"])
                for target in r["ordered_targets"]:
                    self.assertGreater(target["candidate_active_px"][0],source[0])
                    self.assertGreater(target["candidate_active_px"][1],source[1])
    def test_1080_excludes_equal_or_lower(self):
        self.assertEqual(self.dims(self.p(1920,1080)),[[3840,2160],[2560,1440]])
    def test_8k_no_fake_upscale(self):
        self.assertEqual(self.dims(self.p(7680,4320)),[])
    def test_portrait_and_wide_aspect(self):
        p=self.p(480,854)
        self.assertEqual(self.dims(p)[0],[2160,3840])
        self.assertGreater(p["ordered_targets"][0]["candidate_active_px"][0],480)
        p=self.p(4096,1080)
        self.assertEqual(self.dims(p),[])
    def test_freshness_and_unknown_geometry(self):
        self.assertEqual(self.p(854,480,age=2001)["state"],"STALE")
        self.assertEqual(self.p(None,None)["state"],"SOURCE_UNKNOWN")
    def test_no_ott_activation_even_with_complete_observation(self):
        p=self.p(854,480,scope="ott_companion_observation")
        self.assertIn("no_verified_ott_effect_actuator",p["reasons"])
        self.assertTrue(p["authorization"]["authorized"])
        self.assertEqual(p["authorization"]["execution_blockers"],["no_verified_ott_effect_actuator"])
        self.assertFalse(p["execution_authorized"])
        self.assertFalse(p["apply_authorized"])
    def test_authorization_withholds_on_unknown_inputs(self):
        p=self.p(854,480,hdr=None)
        self.assertFalse(p["authorization"]["authorized"])
        self.assertIn("color_domain_known",p["authorization"]["missing"])
        self.assertFalse(p["apply_authorized"])
        p=self.p(854,480,fps=None)
        self.assertFalse(p["authorization"]["authorized"])
        self.assertIn("cadence_known",p["authorization"]["missing"])
    def test_memory_estimate(self):
        self.assertGreater(estimate_bytes(1280,720,3840,2160),estimate_bytes(1280,720,1920,1080))
    def test_ara_response(self):
        index=json.loads((ROOT/"server/APE-Fusion-Premium-OTT-API.json").read_bytes())["_meta"]["ott_navigator_api"]["runtime_contract"]["profile_index"]
        with tempfile.TemporaryDirectory() as d:
            fb=Feedback(index,pathlib.Path(d)/"receipt.json")
            q={"session_id":str(uuid.uuid4()),"seq":1,"phase":"native","profile_id":None,"ack":None,
               "observations":{"playing":True,"fixture":False,"sample_age_ms":0,"display_width":3840,"display_height":2160,"display_hz":50}}
            reply=fb.ingest(q)
            r=reply["effective_policy"]["crystal_upscale_plan"]
            self.assertEqual(r["state"],"SOURCE_UNKNOWN")
            self.assertEqual(reply["action"],"hold_native")
            self.assertLess(len(json.dumps(reply)),32768)
    def test_hud_preview_not_decoded_source(self):
        from source_intelligence import describe
        q={"sample_age_ms":20,"ott_hud_age_ms":15,"ott_hud_epoch":1,"ott_hud_height":2160,
           "ott_hud_nominal_fps":50,"ott_hud_interlaced":0,"display_hz":50}
        r=hud_preview(describe(q),True)
        self.assertEqual(r["state"],"CONDITIONAL_CANDIDATES")
        self.assertEqual(r["ordered_canvas_candidates"],[[7680,4320],[5760,3240]])
        self.assertFalse(r["decoded_geometry_verified"])
        self.assertFalse(r["profile_assigned"])
        self.assertFalse(r["apply_authorized"])
        self.assertIsNone(r["active_target"])
        q["ott_hud_age_ms"]=3000
        self.assertEqual(hud_preview(describe(q),True)["state"],"HUD_UNAVAILABLE")
        q["ott_hud_age_ms"]=0;q["ott_hud_interlaced"]=1
        self.assertEqual(hud_preview(describe(q),True)["state"],"INTERLACED_OR_UNKNOWN")
        q["ott_hud_interlaced"]=0
        self.assertEqual(hud_preview(describe(q),False)["state"],"HUD_UNAVAILABLE")
    def test_ara_hud_never_promoted_to_geometry(self):
        index=json.loads((ROOT/"server/APE-Fusion-Premium-OTT-API.json").read_bytes())["_meta"]["ott_navigator_api"]["runtime_contract"]["profile_index"]
        with tempfile.TemporaryDirectory() as d:
            fb=Feedback(index,pathlib.Path(d)/"receipt.json")
            q={"session_id":str(uuid.uuid4()),"seq":1,"phase":"native","profile_id":None,"ack":None,
               "observations":{"playing":True,"fixture":False,"sample_age_ms":0,"display_width":3840,"display_height":2160,"display_hz":50,
                "ott_hud_epoch":1,"ott_hud_height":2160,"ott_hud_nominal_fps":50,"ott_hud_interlaced":0,"ott_hud_age_ms":10}}
            reply=fb.ingest(q)
            r=reply["effective_policy"]["crystal_upscale_plan"]
            self.assertEqual(r["state"],"SOURCE_UNKNOWN")
            self.assertIsNone(r["source_px"])
            self.assertEqual(r["hud_preview"]["ordered_canvas_candidates"],[[7680,4320],[5760,3240]])
            self.assertIsNone(r["active_target"])
            self.assertEqual(reply["action"],"hold_native")
            self.assertLess(len(json.dumps(reply)),32768)
    def test_omega_response_separate_scope(self):
        c=Controller()
        o=dict(width=1280,height=720,fps=30,buffer_ms=8000,ram_mib=700,thermal=0,rendered=150,dropped=0,effect_draws=0,output_width=0,output_height=0,hdmi_width=3840,hdmi_height=2160,hdmi_hz=59.94,epoch=1,sample_age_ms=0,frame_elapsed_ms=0,playing=True,first_frame=True,protected=False,hdr=False,fixture=True,surface_visible=True,hw_decoder=True,progressive_known=True,progressive=True)
        r=c.handle(dict(schema="ape.omega.observe/1",session=str(uuid.uuid4()),seq=1,profile="P4",observation=o,ack=None))
        self.assertEqual(r["crystal_upscale_plan"]["scope"],"synthetic_fixture")
        self.assertEqual(self.dims(r["crystal_upscale_plan"]),[[3840,2160],[2560,1440],[1920,1080]])
        self.assertFalse(r["ott_internal_verified"])
if __name__=="__main__":unittest.main(verbosity=2)

