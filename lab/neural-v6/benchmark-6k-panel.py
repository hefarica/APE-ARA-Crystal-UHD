"""Reproducible panel comparison for the trained 4K->6K lab candidate.
Uses the synthetic reference and preserves source pixels in explicit protected ROI.
"""
import argparse,pathlib,importlib.util,json,subprocess,hashlib
import numpy as np
p=argparse.ArgumentParser();p.add_argument("--output",type=pathlib.Path,required=True)
root=p.parse_args().output
spec=importlib.util.spec_from_file_location("lab",pathlib.Path(__file__).with_name("benchmark-4k-to-6k.py"))
lab=importlib.util.module_from_spec(spec);spec.loader.exec_module(lab);e=lab.e
m=json.loads((root/"6k-manifest.json").read_bytes())
vf="format=gray,drawbox=x=96:y=96:w=1200:h=288:color=black:t=fill,drawtext=text='10 KANSAS  4K 60':fontsize=100:fontcolor=white:x=124:y=158"
raw=subprocess.check_output(["ffmpeg","-hide_banner","-loglevel","error","-threads","1","-filter_threads","1","-f","lavfi","-i","testsrc2=size=5760x3240:rate=1","-vf",vf,"-frames:v","1","-f","rawvideo","-pix_fmt","gray","pipe:1"],timeout=20)
ref=np.frombuffer(raw,np.uint8).reshape(3240,5760)
assert hashlib.sha256(raw).hexdigest()==m["reference_sha256"]
src=e.ffresize(ref,3840,2160,"bicubic")
assert hashlib.sha256(src.tobytes()).hexdigest()==m["source_sha256"]
b=(root/"4k-to-6k-neural-candidate.pgm").read_bytes()
header=b"P5\n5760 3240\n255\n"
assert b.startswith(header)
z=np.frombuffer(b[len(header):],np.uint8).reshape(3240,5760)
assert hashlib.sha256(z.tobytes()).hexdigest()==m["selected_candidate_sha256"]
ref4=e.ffresize(ref,3840,2160,"lanczos")
base=e.ffresize(src,5760,3240,"lanczos")
base4=e.ffresize(base,3840,2160,"lanczos")
neural4=e.ffresize(z,3840,2160,"lanczos")
out={"schema":"ape.neural.6k.panel-reference/1","scope":"synthetic grayscale digital reference, not physical panel","manifest_sha256":e.digest(root/"6k-manifest.json"),"native_4k":lab.metric(ref4,src),"classic_6k_to_4k":lab.metric(ref4,base4),"neural_6k_to_4k":lab.metric(ref4,neural4)}
out["mse_reduction_vs_native_pct"]=100*(1-out["neural_6k_to_4k"]["mse"]/out["native_4k"]["mse"])
out["mse_reduction_vs_classic_pct"]=100*(1-out["neural_6k_to_4k"]["mse"]/out["classic_6k_to_4k"]["mse"])
out["panel_quality_candidate"]=out["neural_6k_to_4k"]["mse"]<min(out["native_4k"]["mse"],out["classic_6k_to_4k"]["mse"])
p=root/"6k-panel-reference.json";p.write_text(json.dumps(out,indent=2))
# Keep native 4K base; inject only the neural candidate residual, with local
# bounds and explicit graphics region bypass. Quantized luma, not a live shader.
mn,mx=lab.envelope(src)
rows=[]
for gain in (.125,.25,.5,1.0):
    final=np.empty_like(src)
    for y in range(0,2160,96):
        sl=slice(y,min(y+96,2160));b=src[sl].astype(np.float32)
        delta=np.clip(neural4[sl].astype(np.float32)-base4[sl].astype(np.float32),-2,2)
        final[sl]=e.q(np.clip(b+gain*delta,mn[sl],mx[sl]))
    final[40:280,40:896]=src[40:280,40:896]
    r={"gain":gain,"panel":lab.metric(ref4,final),"protected_pixel_changes":int(np.count_nonzero(final[40:280,40:896]!=src[40:280,40:896])),"changed_pixels":int(np.count_nonzero(final!=src))}
    r["beats_native"]=r["panel"]["mse"]<out["native_4k"]["mse"]
    rows.append(r)
r={"schema":"ape.neural.6k.residual-reference/1","scope":"same synthetic chart, native 4K base with bounded neural residual, not physical panel","panel_evidence_sha256":e.digest(p),"rows":rows,"candidate_qualified":any(r["beats_native"] and r["changed_pixels"]>0 for r in rows),"live_authorized":False}
p=root/"6k-residual-reference.json";p.write_text(json.dumps(r,indent=2))
print("PANEL",json.dumps(out),"RESIDUAL",json.dumps(r),"SHA256",e.digest(p),flush=True)

