"""Native-raster learned luma restoration. Offline synthetic/owned lab only."""
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
import argparse, pathlib, json, hashlib, subprocess, time, math
import numpy as np
F=15; H=12
def sha(b):return hashlib.sha256(b).hexdigest()
def ff(args,data=None,timeout=25):
    return subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-threads","1","-filter_threads","1"]+args,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=timeout).stdout
def degrade(a,codec,crf,root,tag):
    h,w=a.shape
    p=root/(tag+".mkv")
    args=["-f","rawvideo","-pix_fmt","gray","-s",f"{w}x{h}","-r","25","-i","pipe:0","-frames:v","1","-an","-c:v",codec,"-preset","ultrafast","-crf",str(crf),"-threads","2"]
    if codec=="libx265":args+=["-pix_fmt","yuv420p10le","-x265-params","pools=2:frame-threads=1:wpp=0:log-level=error"]
    else:args+=["-pix_fmt","yuv420p"]
    ff(args+["-y",str(p)],a.tobytes())
    b=ff(["-i",str(p),"-frames:v","1","-f","rawvideo","-pix_fmt","gray","pipe:1"])
    p.unlink()
    return np.frombuffer(b,np.uint8).reshape(h,w).copy()
def features(a):
    h,w=a.shape; pad=np.pad(a.astype(np.float32),1,mode="edge")
    c=pad[1:h+1,1:w+1]; nb=[pad[y:y+h,x:x+w] for y in range(3) for x in range(3) if (y,x)!=(1,1)]
    dif=[(z-c)/32 for z in nb]
    mn=np.minimum.reduce([c]+nb); mx=np.maximum.reduce([c]+nb)
    grad=(abs(nb[3]-nb[4])+abs(nb[1]-nb[6]))/64
    mean=sum(dif)/8; var=sum((d-mean)**2 for d in dif)/8
    f=np.stack([c/127.5-1]+dif+[(c-mn)/32,(mx-c)/32,grad,mean,np.sqrt(var),np.minimum(grad,1)],axis=-1)
    assert f.shape[-1]==F
    return f,mn,mx
def fit(X,y):
    rng=np.random.default_rng(726)
    W=rng.normal(0,.08,(F,H)).astype(np.float32);b=np.zeros(H,np.float32)
    V=rng.normal(0,.02,(H,1)).astype(np.float32);d=np.zeros(1,np.float32)
    params=[W,b,V,d]; moments=[np.zeros_like(p) for p in params]; vv=[np.zeros_like(p) for p in params]
    step=0; losses=[]
    for epoch in range(16):
        order=rng.permutation(len(X))
        for offset in range(0,len(order),1024):
            ids=order[offset:offset+1024];x=X[ids];t=y[ids,None]
            z=np.tanh(x@W+b); pred=z@V+d; delta=(pred-t)/len(x)
            g=[x.T@((delta@V.T)*(1-z*z)),np.sum((delta@V.T)*(1-z*z),axis=0),z.T@delta,np.sum(delta,axis=0)]
            step+=1
            for p,m,v,g0 in zip(params,moments,vv,g):
                m[:]=.9*m+.1*g0;v[:]=.999*v+.001*g0*g0
                p-=.004*(m/(1-.9**step))/(np.sqrt(v/(1-.999**step))+1e-7)
        losses.append(float(np.mean((np.tanh(X@W+b)@V+d-y[:,None])**2)))
    return params,losses
def predict(a,params,gain,roi=None):
    W,b,V,d=params;h,w=a.shape; out=np.empty_like(a)
    # Chunked inference with one-pixel context so no seams.
    for y in range(0,h,64):
        z=min(h,y+64);p=max(0,y-1);q=min(h,z+1)
        f,mn,mx=features(a[p:q]);sl=slice(y-p,z-p)
        f=f[sl];c=a[y:z].astype(np.float32)
        r=(np.tanh(f@W+b)@V+d)[...,0]*8
        # No hallucinated semantic content, bounded local residual.
        pred=c+gain*np.clip(r,-4,4)
        out[y:z]=np.rint(np.clip(pred,mn[sl],mx[sl])).clip(0,255).astype(np.uint8)
    if roi: x0,y0,x1,y1=roi;out[y0:y1,x0:x1]=a[y0:y1,x0:x1]
    return out
def mse(a,b):
    acc=0.
    for y in range(0,a.shape[0],64):
        d=a[y:y+64].astype(np.float32)-b[y:y+64].astype(np.float32)
        acc+=float(np.sum(d*d,dtype=np.float64))
    return acc/a.size
def metrics(ref,a):
    m=mse(ref,a)
    return {"mse":m,"psnr_db":10*math.log10(255**2/m) if m else None}
def chart(seed,w,h):
    # Independent native-resolution, synthetic textures, edges and smooth ramps.
    rng=np.random.default_rng(seed)
    yy,xx=np.ogrid[:h,:w];x=xx/w;y=yy/h
    a=np.broadcast_to(75+85*x+35*y,(h,w)).astype(np.float32).copy()
    a+=((x>.45)&(y>.28))*40-((x>.76)&(y<.7))*64
    a+=(y>.48)*(9*np.sin(xx*.27+yy*.18)+7*np.cos(xx*.073-yy*.31))
    a+=(x>.55)*(8*np.sin(xx*.71+yy*.06))
    a+=rng.normal(0,1.4,(h,w)).astype(np.float32)
    a=np.clip(np.rint(a),0,255).astype(np.uint8)
    # explicit graphic region known; do not replace the characters.
    roi=(w//32,h//32,w//3,h//7)
    x0,y0,x1,y1=roi
    a[y0:y1,x0:x1]=24
    for i in range(6):
        x0i=x0+8+i*((x1-x0)//7); x1i=min(x1-3,x0i+max(3,w//180))
        a[y0+8:y1-8,x0i:x1i]=220
    return a,(max(0,x0-8),max(0,y0-8),min(w,x1+8),min(h,y1+8))
def classical(a):
    pad=np.pad(a.astype(np.float32),1,mode="edge");h,w=a.shape
    c=pad[1:h+1,1:w+1];m=(pad[:h,1:w+1]+pad[2:,1:w+1]+pad[1:h+1,:w]+pad[1:h+1,2:])/4
    return np.rint(c+np.clip((m-c)*.15,-2,2)).clip(0,255).astype(np.uint8)
def main():
    p=argparse.ArgumentParser();p.add_argument("--fixture",type=pathlib.Path,required=True);p.add_argument("--output",type=pathlib.Path,required=True);args=p.parse_args()
    root=args.output;root.mkdir(mode=0o700,parents=True,exist_ok=True)
    rng=np.random.default_rng(9902)
    raw=ff(["-i",str(args.fixture),"-vf","fps=1,crop=448:448:624:204,format=gray","-frames:v","7","-f","rawvideo","-pix_fmt","gray","pipe:1"])
    fs=np.frombuffer(raw,np.uint8).reshape(-1,448,448);assert len(fs)==7
    train=[];labels=[];train_records=[]
    for i in range(5):
        r=fs[i]
        for j,(codec,crf) in enumerate((("libx264",30),("libx265",29))):
            a=degrade(r,codec,crf,root,f"train-{i}-{j}")
            f,_,_=features(a);ix=rng.choice(a.size,12000,replace=False)
            train.append(f.reshape(-1,F)[ix])
            labels.append(np.clip((r.astype(np.float32)-a)/8,-1,1).reshape(-1)[ix])
            train_records.append({"frame_index":i,"codec":codec,"reference_sha256":sha(r.tobytes()),"decoded_sha256":sha(a.tobytes())})
    X=np.concatenate(train);y=np.concatenate(labels)
    params,losses=fit(X,y)
    # Gain selected ONLY on a disjoint held-out frame.
    valid=fs[5];decoded=degrade(valid,"libx265",29,root,"validation")
    gains=(0,.25,.5,.75,1.0)
    v=[{"gain":g,"mse":mse(valid,predict(decoded,params,g))} for g in gains]
    gain=min(v,key=lambda r:r["mse"])["gain"]
    weights={"schema":"ape.native.residual.mlp/1","input_features":F,"hidden_units":H,"activation":"tanh","output":"luma residual *8, clamp +/-4 levels; local envelope","gain":gain,"W":params[0].tolist(),"b":params[1].tolist(),"V":params[2].tolist(),"d":params[3].tolist()}
    wp=root/"native-4k-weights.json";wp.write_text(json.dumps(weights,separators=(",",":")))
    rows=[]
    for tag,codec,ref,roi in [("synthetic-hevc","libx265",*chart(3001,3840,2160)),("synthetic-avc","libx264",*chart(3017,3840,2160)),("fixture-holdout","libx265",fs[6],None)]:
        a=degrade(ref,codec,30,root,tag)
        t=time.perf_counter();out=predict(a,params,gain,roi);dt=(time.perf_counter()-t)*1000
        classic=classical(a)
        if roi:x0,y0,x1,y1=roi;classic[y0:y1,x0:x1]=a[y0:y1,x0:x1]
        else:x0=y0=x1=y1=0
        base=metrics(ref,a);m=metrics(ref,out);cl=metrics(ref,classic)
        r={"tag":tag,"codec":codec,"geometry":[a.shape[1],a.shape[0]],"native":base,"classic":cl,"neural":m,"gain":gain,"mse_reduction_vs_native_pct":100*(1-m["mse"]/base["mse"]) if base["mse"] else None,
            "mse_reduction_vs_classic_pct":100*(1-m["mse"]/cl["mse"]) if cl["mse"] else None,"protected_pixel_changes":int(np.count_nonzero(out[y0:y1,x0:x1]!=a[y0:y1,x0:x1])),"changed_pixels":int(np.count_nonzero(out!=a)),"infer_and_guard_ms":dt,"actual_output_px":[out.shape[1],out.shape[0]],"output_sha256":sha(out.tobytes())}
        r["quality_candidate"]=m["mse"]<min(base["mse"],cl["mse"]) and r["protected_pixel_changes"]==0
        rows.append(r);print("HOLDOUT",json.dumps(r),flush=True)
    m={"schema":"ape.native.neural.4k.lab/1","scope":"learned 15x12x1 luma residual MLP; lab single-frame encodes; synthetic native 4K and disjoint historical fixture crop; no temporal/HDR/color/physical panel/live certification","fixture_sha256":sha(args.fixture.read_bytes()),"train_records":train_records,"training_samples":len(X),"epochs":len(losses),"training_loss":losses,"validation":v,"selected_gain":gain,"weights_sha256":sha(wp.read_bytes()),"rows":rows,"native_raster_preserved":True,"no_live_reencode":True,"live_authorized":False}
    path=root/"native-4k-manifest.json";path.write_text(json.dumps(m,indent=2));print("MANIFEST",sha(path.read_bytes()),"WEIGHTS",m["weights_sha256"],"GAIN",gain,flush=True)
if __name__=="__main__":main()

