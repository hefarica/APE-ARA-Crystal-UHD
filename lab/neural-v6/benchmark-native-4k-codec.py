"""Codec-specific native raster neural residual calibration, held-out lab only."""
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
import argparse, pathlib, importlib.util,json,time
import numpy as np
spec=importlib.util.spec_from_file_location("native",pathlib.Path(__file__).with_name("benchmark-native-4k.py"))
n=importlib.util.module_from_spec(spec);spec.loader.exec_module(n)
def texture(seed,w,h):
    rng=np.random.default_rng(seed)
    yy,xx=np.ogrid[:h,:w];x=xx/w;y=yy/h
    a=np.broadcast_to(60+90*x+45*y,(h,w)).astype(np.float32).copy()
    a+=((x>.44)&(y>.3))*35-((x>.78)&(y<.65))*42
    freq=rng.uniform(.07,.45,6);amp=rng.uniform(3,13,3)
    a+=(y>.4)*(amp[0]*np.sin(xx*freq[0]+yy*freq[1])+amp[1]*np.cos(xx*freq[2]-yy*freq[3]))
    a+=(x>.5)*(amp[2]*np.sin(xx*freq[4]+yy*freq[5]))
    a+=rng.normal(0,rng.uniform(.4,1.8),(h,w)).astype(np.float32)
    a=np.clip(np.rint(a),0,255).astype(np.uint8)
    roi=(w//24,h//24,w//3,h//6)
    x0,y0,x1,y1=roi
    a[y0:y1,x0:x1]=24
    for i in range(5):
        x=x0+8+i*((x1-x0)//6)
        a[y0+5:y1-5,x:min(x1-3,x+max(2,w//210))]=224
    return a,(max(0,x0-8),max(0,y0-8),min(w,x1+8),min(h,y1+8))
def main():
    p=argparse.ArgumentParser();p.add_argument("--fixture",type=pathlib.Path,required=True);p.add_argument("--output",type=pathlib.Path,required=True);args=p.parse_args()
    root=args.output;root.mkdir(mode=0o700,parents=True,exist_ok=True)
    raw=n.ff(["-i",str(args.fixture),"-vf","fps=1,crop=448:448:624:204,format=gray","-frames:v","9","-f","rawvideo","-pix_fmt","gray","pipe:1"])
    fs=np.frombuffer(raw,np.uint8).reshape(-1,448,448);assert len(fs)==9
    rng=np.random.default_rng(7262)
    reports=[]
    for codec,crfs in (("libx265",(26,30)),("libx264",(26,30))):
        samples=[];labels=[];records=[]
        training=[(f"fixture-{i}",fs[i]) for i in range(5)]+[(f"texture-{i}",texture(800+i,640,384)[0]) for i in range(4)]
        for i,(tag,ref) in enumerate(training):
            crf=crfs[i%len(crfs)]
            a=n.degrade(ref,codec,crf,root,"cal-"+codec+"-"+tag)
            f,_,_=n.features(a);ix=rng.choice(a.size,12000,replace=False)
            samples.append(f.reshape(-1,n.F)[ix]);labels.append(np.clip((ref.astype(np.float32)-a)/8,-1,1).reshape(-1)[ix])
            records.append({"tag":tag,"crf":crf,"reference_sha256":n.sha(ref.tobytes()),"decoded_sha256":n.sha(a.tobytes())})
        X=np.concatenate(samples);y=np.concatenate(labels);params,loss=n.fit(X,y)
        val=[]
        cases=[("fixture-val",fs[5],None),("texture-val",*texture(901,960,540)),("chart-val",*n.chart(911,960,540))]
        for tag,ref,roi in cases:
            a=n.degrade(ref,codec,29,root,"val-"+codec+"-"+tag)
            base=n.mse(ref,a);rows=[]
            for g in (0,.125,.25,.5,.75,1.0):
                z=n.predict(a,params,g,roi)
                rows.append({"gain":g,"mse":n.mse(ref,z),"changed_pixels":int(np.count_nonzero(z!=a))})
            val.append({"tag":tag,"native_mse":base,"rows":rows})
        # No individual validation scene may be degraded; optimize the mean relative MSE.
        candidates=[]
        for g in (0,.125,.25,.5,.75,1.0):
            ratios=[next(x["mse"] for x in c["rows"] if x["gain"]==g)/max(c["native_mse"],1e-12) for c in val]
            if all(x<=1+1e-12 for x in ratios):candidates.append((sum(ratios)/len(ratios),g))
        gain=min(candidates)[1]
        w={"schema":"ape.native.residual.mlp/2","codec":codec,"input_features":n.F,"hidden_units":n.H,"activation":"tanh","output":"luma residual *8, clamp +/-4 levels; local envelope; protected graphics bypass","gain":gain,"W":params[0].tolist(),"b":params[1].tolist(),"V":params[2].tolist(),"d":params[3].tolist()}
        wp=root/("native-4k-"+codec+"-weights.json");wp.write_text(json.dumps(w,separators=(",",":")))
        tests=[]
        # Separate seeds, reference images and fixture times, never used to choose gain.
        for tag,ref,roi,crf in [("native-4k-texture",*texture(9771,3840,2160),30),("native-4k-chart",*n.chart(9773,3840,2160),26),("fixture-test-a",fs[6],None,30),("fixture-test-b",fs[8],None,26)]:
            a=n.degrade(ref,codec,crf,root,"test-"+codec+"-"+tag)
            t=time.perf_counter();out=n.predict(a,params,gain,roi);dt=(time.perf_counter()-t)*1000
            classic=n.classical(a)
            if roi:x0,y0,x1,y1=roi;classic[y0:y1,x0:x1]=a[y0:y1,x0:x1]
            else:x0=y0=x1=y1=0
            b=n.metrics(ref,a);m=n.metrics(ref,out);c=n.metrics(ref,classic)
            r={"tag":tag,"crf":crf,"geometry":[a.shape[1],a.shape[0]],"native":b,"classic":c,"neural":m,"gain":gain,"mse_reduction_vs_native_pct":100*(1-m["mse"]/b["mse"]) if b["mse"] else None,"mse_reduction_vs_classic_pct":100*(1-m["mse"]/c["mse"]) if c["mse"] else None,"protected_pixel_changes":int(np.count_nonzero(out[y0:y1,x0:x1]!=a[y0:y1,x0:x1])),"changed_pixels":int(np.count_nonzero(out!=a)),"infer_and_guard_ms":dt,"actual_output_px":[out.shape[1],out.shape[0]],"output_sha256":n.sha(out.tobytes())}
            r["native_nonregression"]=m["mse"]<=b["mse"]
            r["quality_candidate"]=m["mse"]<min(b["mse"],c["mse"]) and r["protected_pixel_changes"]==0
            tests.append(r);print("HOLDOUT",codec,json.dumps(r),flush=True)
        reports.append({"codec":codec,"training_records":records,"training_samples":len(X),"training_loss":loss,"validation":val,"selected_gain":gain,"weights_sha256":n.sha(wp.read_bytes()),"tests":tests,"all_native_nonregression":all(x["native_nonregression"] for x in tests),"all_classic_nonregression":all(x["neural"]["mse"]<=x["classic"]["mse"] for x in tests),"candidate_qualified":gain>0 and all(x["native_nonregression"] and x["neural"]["mse"]<=x["classic"]["mse"] and x["protected_pixel_changes"]==0 for x in tests) and any(x["quality_candidate"] for x in tests)})
    m={"schema":"ape.native.neural.4k.codec-calibration/1","scope":"separate codec-specific trained residual models, synthetic 4K and disjoint fixture crops; decoded 8-bit luma only; no color, temporal, physical panel or live certification","fixture_sha256":n.sha(args.fixture.read_bytes()),"models":reports,"native_raster_preserved":True,"live_authorized":False}
    path=root/"native-4k-codec-calibration.json";path.write_text(json.dumps(m,indent=2))
    print("MANIFEST",n.sha(path.read_bytes()),"SUMMARY",json.dumps([{"codec":r["codec"],"gain":r["selected_gain"],"qualified":r["candidate_qualified"],"weights_sha256":r["weights_sha256"]} for r in reports]),flush=True)
if __name__=="__main__":main()

