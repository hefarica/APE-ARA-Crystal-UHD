import argparse,hashlib,json,math,os,pathlib,statistics,subprocess,time,urllib.request
import numpy as np
import onnxruntime as ort

SHA='85f36ff88cc504a24af5e0602148bc56a8aa09a58eca8c0da2756f3e8186035e'
URL='https://huggingface.co/onnxmodelzoo/super-resolution-10/resolve/main/super-resolution-10.onnx'
TILE=224
HALO=8
CORE=TILE-2*HALO
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def get_model(root):
    path=root/'super-resolution-10.onnx'
    if not path.exists():
        with urllib.request.urlopen(URL,timeout=15) as r: data=r.read(1000001)
        if hashlib.sha256(data).hexdigest()!=SHA:raise ValueError('model digest mismatch')
        path.write_bytes(data)
    if digest(path)!=SHA:raise ValueError('model digest mismatch')
    return path
def create_session(model):
    o=ort.SessionOptions();o.intra_op_num_threads=2;o.inter_op_num_threads=1
    o.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL;o.log_severity_level=3
    s=ort.InferenceSession(str(model),sess_options=o,providers=['CPUExecutionProvider'])
    assert s.get_inputs()[0].shape[-3:]==[1,224,224]
    assert s.get_outputs()[0].shape[-3:]==[1,672,672]
    return s
def infer(session,a):
    a=np.ascontiguousarray(a[None,None],dtype=np.float32)/255.
    z=session.run(None,{session.get_inputs()[0].name:a})[0]
    assert z.shape==(1,1,672,672) and np.isfinite(z).all()
    return z[0,0]*255.
def tiled(session,a):
    h,w=a.shape
    ph,pw=math.ceil(h/CORE)*CORE,math.ceil(w/CORE)*CORE
    padded=np.pad(a,((HALO,ph-h+HALO),(HALO,pw-w+HALO)),mode='edge')
    result=np.empty((ph*3,pw*3),dtype=np.float32)
    count=0
    for y in range(0,ph,CORE):
        for x in range(0,pw,CORE):
            z=infer(session,padded[y:y+TILE,x:x+TILE])
            result[y*3:(y+CORE)*3,x*3:(x+CORE)*3]=z[HALO*3:(HALO+CORE)*3,HALO*3:(HALO+CORE)*3]
            count+=1
    return result[:h*3,:w*3],count
def guard(a,pred):
    padded=np.pad(a.astype(np.float32),1,mode='edge')
    tiles=np.lib.stride_tricks.sliding_window_view(padded,(3,3))
    mn=np.repeat(np.repeat(tiles.min(axis=(2,3)),3,0),3,1)
    mx=np.repeat(np.repeat(tiles.max(axis=(2,3)),3,0),3,1)
    return np.clip(pred,mn,mx)
def q(x):return np.clip(np.rint(x),0,255).astype(np.uint8)
def ffresize(a,w,h,k):
    b=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-threads','1','-filter_threads','1','-f','rawvideo','-pix_fmt','gray','-s',f'{a.shape[1]}x{a.shape[0]}','-i','pipe:0','-vf',f'scale={w}:{h}:flags={k}','-frames:v','1','-f','rawvideo','-pix_fmt','gray','pipe:1'],input=a.tobytes(),capture_output=True,check=True,timeout=12).stdout
    return np.frombuffer(b,np.uint8).reshape(h,w).copy()
def metric(ref,z):
    mse=float(np.mean((ref.astype(np.float64)-z.astype(np.float64))**2))
    return {'mse':mse,'psnr_db':10*math.log10(255**2/mse) if mse else None}
def pgm(path,a):
    path.write_bytes(f'P5\n{a.shape[1]} {a.shape[0]}\n255\n'.encode()+a.tobytes())
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--fixture',type=pathlib.Path,required=True);parser.add_argument('--output',type=pathlib.Path,required=True)
    args=parser.parse_args();root=args.output;root.mkdir(mode=0o700,parents=True,exist_ok=True)
    model=get_model(root);session=create_session(model)
    b=subprocess.check_output(['ffmpeg','-hide_banner','-loglevel','error','-threads','1','-filter_threads','1','-i',str(args.fixture),'-frames:v','1','-vf','format=gray','-f','rawvideo','-pix_fmt','gray','pipe:1'],timeout=12)
    ref=np.frombuffer(b,np.uint8).reshape(1080,1920)
    # The resized reference is not native 4K; measure reproducible restoration
    # on a known lab image, not optical fidelity of broadcast footage.
    rows=[]
    for w,h in ((640,360),(640,480),(854,480),(1024,576),(1280,720),(1920,1080)):
        active_w=2880 if (w,h)==(640,480) else 3840
        src=ref[:,240:1680] if (w,h)==(640,480) else ref
        target=ffresize(src,active_w,2160,'bicubic')
        lo=ffresize(src,w,h,'bicubic')
        t=time.perf_counter()
        z,count=tiled(session,lo)
        infer_ms=(time.perf_counter()-t)*1000
        t2=time.perf_counter()
        base3=ffresize(lo,w*3,h*3,'bicubic')
        restored=q(.5*base3+.5*guard(lo,z))
        neural4=ffresize(restored,active_w,2160,'bicubic')
        bic=ffresize(lo,active_w,2160,'bicubic')
        lan=ffresize(lo,active_w,2160,'lanczos')
        guard_ms=(time.perf_counter()-t2)*1000
        r={'source_px':[w,h],'active_output_px':[active_w,2160],'canvas_px':[3840,2160],
           'inference_tiles':count,'inference_ms':round(infer_ms,3),
           'comparison_postprocess_ms':round(guard_ms,3),
           'inference_only_fps':round(1000/infer_ms,4),
           'required_fps_60':78,'throughput_gate_60':infer_ms<=1000/78,
           'bicubic':metric(target,bic),'lanczos':metric(target,lan),
           'guarded_neural50':metric(target,neural4),'live_authorized':False}
        rows.append(r);print(json.dumps(r),flush=True)
        if (w,h)==(640,480):
            for n,a in [('reference-480',target),('bicubic-480',bic),('lanczos-480',lan),('neural-480',neural4)]:pgm(root/(n+'.pgm'),a)
    m={'schema':'ape.neural.tiled.lab/1','scope':'offline single synthetic lab frame per geometry; CPU inference and luma only, upscaled reference not native 4K','model_sha256':SHA,'model_url':URL,'runtime':ort.__version__,'provider':session.get_providers(),'fixture_sha256':digest(args.fixture),'tile_px':TILE,'halo_px':HALO,'rows':rows,'live_authorized':False}
    (root/'tiled-manifest.json').write_text(json.dumps(m,indent=2))
    print('TILED_MANIFEST',digest(root/'tiled-manifest.json'),flush=True)
if __name__=='__main__':main()

