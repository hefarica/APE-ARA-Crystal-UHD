"""Execute every OMEGA graph on a small known synthetic fixture. No provider media.
Only geometry is reduced for the parser/algorithm execution smoke test.
The actual 4K/6K canvas and real-time hardware remain separate acceptance gates.
"""
import json,subprocess,time,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
M=json.loads((ROOT/"server/omega-visual-manifest.json").read_bytes())
def graph(p):
    a=[]
    for s in p["compiled_filters"]:
        if s.startswith(("scale=","pad=")):
            for x,y in (("5760","256"),("3240","144"),("3840","256"),("2160","144")):s=s.replace(x,y)
        a.append(s)
    return ",".join(a)
def run():
    rows=[]
    for pid,p in M["profiles"].items():
        cmd=["ffmpeg","-v","error","-nostdin","-threads","1","-filter_threads","1","-f","lavfi","-i",
            "testsrc2=size=128x72:rate=30:duration=0.5,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=limited",
            "-vf",graph(p),"-frames:v","2","-f","null","-"]
        t=time.monotonic()
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=20)
        rows.append(dict(profile=pid,exit_code=r.returncode,elapsed_ms=round((time.monotonic()-t)*1000),fixture_px=[128,72],test_canvas_px=[256,144],
             raw_master_canvas_px=p["target_canvas_px"],requested_output_frames=2,scope="synthetic_reference_graph_reduced_geometry",
             gpu_or_live_verified=False))
        if r.returncode:raise RuntimeError(pid+": "+r.stderr[:1000])
    return {"schema":"ape.omega.reference-execution/1","operator_sha256":M["operator_input_sha256"],"profiles":rows,"passed":len(rows)}
if __name__=="__main__":
    x=run();print(json.dumps(x,indent=2))
    if len(sys.argv)==2:Path(sys.argv[1]).write_text(json.dumps(x,indent=2)+"\n",encoding="utf-8")
