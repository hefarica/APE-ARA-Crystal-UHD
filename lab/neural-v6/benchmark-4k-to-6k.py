"""Offline 4K->6K neural supersampling candidate. No broadcast or OTT access."""
import argparse, hashlib, importlib.util, json, math, pathlib, subprocess,time
import numpy as np
import onnxruntime as ort
HERE=pathlib.Path(__file__).parent
spec=importlib.util.spec_from_file_location("espcn",HERE/"benchmark-espcn.py")
e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)
CORE=e.CORE
assert CORE%2==0 and e.HALO%2==0
def reduce2(a):
    h,w=a.shape
    return a.reshape(h//2,2,w//2,2).mean(axis=(1,3),dtype=np.float32)
def envelope(src):
    t=np.lib.stride_tricks.sliding_window_view(np.pad(src,1,mode="edge"),(3,3))
    return t.min(axis=(2,3)),t.max(axis=(2,3))
def metric(a,b):
    assert a.shape==b.shape
    ss=0.
    for y in range(0,a.shape[0],96):
        d=a[y:y+96].astype(np.float32)-b[y:y+96].astype(np.float32)
        ss+=float(np.sum(d*d,dtype=np.float64))
    mse=ss/a.size
    return {"mse":mse,"psnr_db":10*math.log10(255**2/mse) if mse else None}
def neural15(s,src):
    h,w=src.shape
    ph,pw=math.ceil(h/CORE)*CORE,math.ceil(w/CORE)*CORE
    padded=np.pad(src,((e.HALO,ph-h+e.HALO),(e.HALO,pw-w+e.HALO)),mode="edge")
    out=np.empty((ph*3//2,pw*3//2),np.uint8)
    count=0
    for y in range(0,ph,CORE):
        for x in range(0,pw,CORE):
            tile=padded[y:y+e.TILE,x:x+e.TILE]
            z=e.infer(s,tile)
            z=e.guard(tile,z)
            z=reduce2(z)[e.HALO*3//2:(e.HALO+CORE)*3//2,e.HALO*3//2:(e.HALO+CORE)*3//2]
            out[y*3//2:(y+CORE)*3//2,x*3//2:(x+CORE)*3//2]=e.q(z)
            count+=1
    return out[:h*3//2,:w*3//2].copy(),count
def candidate(src,base,pred,mask,alpha):
    h,w=base.shape
    mn,mx=envelope(src)
    ix=np.minimum(src.shape[1]-1,(np.arange(w)*2)//3)
    result=np.empty_like(base);clamped=np.empty_like(base)
    for y in range(0,h,96):
        iy=np.minimum(src.shape[0]-1,(np.arange(y,min(y+96,h))*2)//3)
        lo=mn[iy[:,None],ix[None,:]];hi=mx[iy[:,None],ix[None,:]]
        b=np.clip(base[y:y+len(iy)],lo,hi).astype(np.float32)
        z=np.clip(pred[y:y+len(iy)],lo,hi).astype(np.float32)
        a=alpha*(~mask[y:y+len(iy)])
        result[y:y+len(iy)]=e.q(b+a*np.clip(z-b,-4,4))
        clamped[y:y+len(iy)]=e.q(b)
    assert np.array_equal(result[mask],clamped[mask])
    return result,clamped
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",type=pathlib.Path,required=True);args=p.parse_args()
    root=args.output;root.mkdir(mode=0o700,exist_ok=True)
    model=e.get_model(root);s=e.create_session(model)
    # Native 6K synthetic chart: known graphics, gradients, chromatic patterns
    # converted to luma. Not an actual source broadcast or optical reference.
    vf="format=gray,drawbox=x=96:y=96:w=1200:h=288:color=black:t=fill,drawtext=text='10 KANSAS  4K 60':fontsize=100:fontcolor=white:x=124:y=158"
    raw=subprocess.check_output(["ffmpeg","-hide_banner","-loglevel","error","-threads","1","-filter_threads","1","-f","lavfi","-i","testsrc2=size=5760x3240:rate=1","-vf",vf,"-frames:v","1","-f","rawvideo","-pix_fmt","gray","pipe:1"],timeout=20)
    ref=np.frombuffer(raw,np.uint8).reshape(3240,5760).copy()
    del raw
    src=e.ffresize(ref,3840,2160,"bicubic")
    base=e.ffresize(src,5760,3240,"lanczos")
    mask=np.zeros(ref.shape,bool);mask[72:408,72:1320]=True
    # Protect all known synthetic scoreboard pixels, with a surrounding margin.
    t=time.perf_counter();pred,count=neural15(s,src);infer_ms=(time.perf_counter()-t)*1000
    print("INFERENCE",json.dumps({"tiles":count,"ms":infer_ms,"actual_output":[pred.shape[1],pred.shape[0]]}),flush=True)
    rows=[];best=None
    for alpha in (.125,.25,.5):
        t=time.perf_counter();out,guarded=candidate(src,base,pred,mask,alpha)
        ms=(time.perf_counter()-t)*1000
        b=metric(ref,guarded);m=metric(ref,out);bc=metric(ref,base)
        r={"alpha":alpha,"classic_guarded":b,"lanczos":bc,"neural_hybrid":m,
           "protected_pixel_changes":int(np.count_nonzero(out[mask]!=guarded[mask])),
           "composition_ms":ms,"pixel_sha256":hashlib.sha256(out.tobytes()).hexdigest(),
           "mse_reduction_vs_guarded_pct":100*(b["mse"]-m["mse"])/b["mse"]}
        rows.append(r)
        if best is None or m["mse"]<best[0]:
            best=(m["mse"],alpha)
            e.pgm(root/"4k-to-6k-neural-candidate.pgm",out)
            final=e.ffresize(out,3840,2160,"lanczos")
            ref4=e.ffresize(ref,3840,2160,"lanczos")
            r["downsample_to_panel_metric"]=metric(ref4,final)
            del final,ref4
        print("CANDIDATE",json.dumps(r),flush=True)
    selected=next(r for r in rows if r["alpha"]==best[1])
    m={"schema":"ape.neural.6k.lab/1","scope":"one native 6K synthetic grayscale chart downsampled to 4K; trained ESPCN x3 tiled and reduced x2; explicit known ROI; CPU only; not live OTT","source_px":[3840,2160],"internal_px":[5760,3240],"panel_reference_px":[3840,2160],"linear_scale":1.5,"pixel_ratio":2.25,"model_sha256":e.SHA,"reference_sha256":hashlib.sha256(ref.tobytes()).hexdigest(),"source_sha256":hashlib.sha256(src.tobytes()).hexdigest(),"inference_tiles":count,"inference_ms":infer_ms,"inference_only_fps":1000/infer_ms,"required_fps_60":78,"rows":rows,"selected_lab_alpha":best[1],"selected_candidate_sha256":selected["pixel_sha256"],"quality_gate":selected["neural_hybrid"]["mse"]<min(selected["classic_guarded"]["mse"],selected["lanczos"]["mse"]),"temporal_certified":False,"color_certified":False,"live_authorized":False}
    path=root/"6k-manifest.json";path.write_text(json.dumps(m,indent=2))
    print("MANIFEST",e.digest(path),json.dumps(m),flush=True)
if __name__=="__main__":main()

