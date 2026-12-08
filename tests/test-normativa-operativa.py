"""Mandatory operator workbook and capture-policy regression. Not a live certification."""
import hashlib,json,pathlib,sys,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"server"))
from crystal_runtime_mandate import plan
from scot_observation import summarize
def load(p):return json.loads((ROOT/p).read_bytes())
N=load("docs/LAB-Normativa-9.5.1.json")
O=load("server/omega-visual-manifest.json")
P=load("server/crystal-upscale-runtime.json")
A=load("config/Live-Acceptance-Policy.json")
IDS={f"P{i}{s}" for i in range(6) for s in ("",".5")}
class OperatorNorms(unittest.TestCase):
    def test_reference_graphs_and_thresholds(self):
        self.assertEqual({p["id"] for p in N["profiles"]},IDS)
        self.assertEqual(set(O["profiles"]),IDS)
        self.assertEqual(O["image_stage_count"],84)
        for p in N["profiles"]:
            with self.subTest(profile=p["id"]):
                r=O["profiles"][p["id"]]
                self.assertEqual(hashlib.sha256(r["raw_graph"].encode()).hexdigest(),p["raw_graph_sha256"])
                self.assertEqual(r["quality_threshold"],p["reference_threshold"])
                self.assertEqual(len(r["stages"]),p["stage_count"])
                self.assertIn("scd=5",r["raw_graph"])
                self.assertIn("scd=fdiff:scd_threshold=5",",".join(r["compiled_filters"]))
    def test_matrix_is_complete_and_not_a_receipt(self):
        ts={t["id"] for t in N["criteria"]}
        self.assertEqual(ts,{"8K","6K","4K","1440p","1080p"})
        self.assertEqual(len(N["matrix"]),60)
        self.assertEqual({(m["profile_id"],m["target"]) for m in N["matrix"]},{(p,t) for p in IDS for t in ts})
        self.assertTrue(all(m["state"]=="NOT_VERIFIED" for m in N["matrix"]))
        self.assertTrue(all(t["criterion"] for t in N["criteria"]))
    def test_current_runtime_policy_matches_operator_norms(self):
        self.assertEqual(P["source_height_routes"],N["routes"])
        self.assertEqual(P["above_2160"],N["above_2160"])
        for k,v in N["required"].items():self.assertEqual(P[k],v)
        for scope in ("quality","continuity"):
            for k,v in N["acceptance"][scope].items():self.assertEqual(A[scope][k],v)
    def test_all_profiles_and_five_source_sizes(self):
        for pid in IDS:
            for w,h,expected in [(854,480,[[3840,2160],[2560,1440],[1920,1080]]),(1280,720,[[3840,2160],[2560,1440],[1920,1080]]),(1920,1080,[[3840,2160],[2560,1440]]),(2560,1440,[[5760,3240],[3840,2160]]),(3840,2160,[[7680,4320],[5760,3240]]),(7680,4320,[])]:
                with self.subTest(profile=pid,source=(w,h)):
                    r=plan(w,h,50,0,pid,"ott_companion_observation",True,False)
                    self.assertEqual([x["target_canvas_px"] for x in r["ordered_targets"]],expected)
                    self.assertTrue(r["synthetic_required"])
                    self.assertFalse(r["apply_authorized"])
                    self.assertIsNone(r["active_target"])
    def test_scot_boundary_and_dark_gate(self):
        x=dict(scot_state=2,scot_frames=10,scot_fps=25,scot_age_ms=59,sample_age_ms=2000,scot_luma_mean=100,scot_luma_sd=20,scot_dark_pct=20,scot_analysis_p95_ms=30)
        a=summarize(x)
        self.assertEqual(a["state"],"active");self.assertTrue(a["analysis_budget_met"])
        self.assertFalse(a["filter_actuation"]);self.assertFalse(a["pixels_uploaded"])
        self.assertEqual(summarize(dict(x,scot_age_ms=60))["state"],"degraded")
        self.assertEqual(summarize(dict(x,scot_age_ms=501))["state"],"stalled")
        self.assertEqual(summarize(dict(x,sample_age_ms=2001))["state"],"none")
        self.assertEqual(summarize(dict(x,scot_luma_mean=0,scot_luma_sd=0,scot_dark_pct=100))["state"],"dark_or_unavailable")
        self.assertFalse(summarize(dict(x,scot_analysis_p95_ms=31))["analysis_budget_met"])
        self.assertIsNone(summarize(dict(x,scot_frames=9))["analysis_budget_met"])
    def test_workbook_cells_bound_to_exact_policy_and_graphs(self):
        b=load("docs/LAB-Celdas-Trazabilidad.json")
        self.assertEqual(b["schema"],"ape.lab.cell.binding/1")
        self.assertEqual(b["source_workbook_sha256"],load("docs/LAB-Normativa-9.5.1-raster.json")["sources"][0]["sha256"])
        for field,path in (("normative_sha256","docs/LAB-Normativa-9.5.1.json"),("raster_normative_sha256","docs/LAB-Normativa-9.5.1-raster.json"),("runtime_policy_sha256","server/crystal-upscale-runtime.json"),("historical_manifest_sha256","server/omega-visual-manifest.json")):
            self.assertEqual(b[field],hashlib.sha256((ROOT/path).read_bytes()).hexdigest())
        cells=b["cells"];criteria={t["id"]:t for t in N["criteria"]}
        self.assertEqual(len(cells),60);self.assertEqual(len({c["workbook_cell"] for c in cells}),60)
        self.assertEqual({(c["profile_id"],c["target"]) for c in cells},{(p,t) for p in IDS for t in criteria})
        for c in cells:
            self.assertEqual(c["chain_sha256"],hashlib.sha256(O["profiles"][c["profile_id"]]["raw_graph"].encode()).hexdigest())
            self.assertEqual(c["perceptual_criterion"],criteria[c["target"]]["criterion"])
            self.assertEqual(c["target_canvas_px"],criteria[c["target"]]["canvas_px"])
            self.assertEqual(c["status"],"NOT_VERIFIED")
            self.assertTrue(all(c[k] is None for k in ("active_source_px","eligible_in_live_session","authorized_motor","parameters_executed","execution_receipt","raster_receipt","ab_receipt")))
        q=b["first_contract_probe"];self.assertEqual(q["id"],"P4/4K")
        self.assertFalse(q["apply_authorized"]);self.assertIsNone(q["active_target"])
        self.assertEqual(q["physical_result"],"NOT_VERIFIED")
    def test_document_binding_and_no_secret_sources(self):
        for name in ("README.md","SSOT.md","SOP.md"):
            s=(ROOT/name).read_text(encoding="utf-8")
            self.assertIn("LAB-Normativa-9.5.1.json",s)
            self.assertIn("White Paper APE.md",s)
        self.assertTrue((ROOT/"docs/White Paper APE.md").is_file())
        self.assertTrue((ROOT/"docs/ape-flujo-operativo.mmd").is_file())
        self.assertEqual(len(N["source_files"]),4)
        self.assertTrue(all(len(x["sha256"])==64 for x in N["source_files"]))
if __name__=="__main__":unittest.main(verbosity=2)
