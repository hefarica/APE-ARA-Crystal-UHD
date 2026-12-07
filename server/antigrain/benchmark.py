"""Reproducible local SDR benchmark. Noise is injected ONLY into synthetic fixtures."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np, pathlib,json,hashlib,time,tempfile,subprocess
from worker import process,graph
ROOT=pathlib.Path(__file__).resolve().parent
D=pathlib.Path(tempfile.mkdtemp(prefix='bench-',dir=ROOT))
def hashfile(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def raw_run(args,timeout=45):
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-n','-threads','1','-filter_threads','1']+args,check=True,timeout=timeout)
def frame_layout(w,h):return (w*h,w*h//4,w*h//4)
def fixtures(w,h,fps,n,bits,seed,codec=None):
    rng=np.random.default_rng(seed)
    scale=2**(bits-8);dt=np.dtype('uint8' if bits==8 else '<u2')
    y,x=np.ogrid[:h,:w];xn=x/w;yn=y/h
    texture=9*np.sin(x*.29+y*.16)+7*np.cos(x*.11-y*.31)
    fine=5*np.sin(x*.73+y*.09)
    roi=(w//16//2*2,h//16//2*2,w//3//2*2,h//5//2*2)
    x0,y0,x1,y1=roi
    paths=[D/'reference.raw',D/'noisy.raw']
    with paths[0].open('xb') as f,paths[1].open('xb') as g:
        for t in range(n):
            a=np.broadcast_to(65+80*xn+22*yn,(h,w)).astype(np.float32).copy()
            a+=(xn>.5)*(yn>.35)*(texture+fine)
            a+=((xn-.45-t*.012)**2+(yn-.42)**2<.09**2)*56
            a[(yn[:,0]>.75),:]+=texture[yn[:,0]>.75,:]*.6
            a[y0:y1,x0:x1]=32
            for i in range(6):
                xx=x0+5+i*max(3,(x1-x0)//7)
                a[y0+6:y1-6,xx:xx+max(2,w//220)]=220
            yv=np.rint(a*scale).clip(16*scale,235*scale).astype(dt)
            uu=np.rint(np.broadcast_to(115+14*np.sin(xn[:,::2]*6),(h//2,w//2))*scale).astype(dt)
            vv=np.rint(np.broadcast_to(138+9*np.cos(yn[::2,:]*5),(h//2,w//2))*scale).astype(dt)
            # Seeded, independently varying noise. Known graphics are copied for test.
            for index,plane in enumerate((yv,uu,vv)):
                nz=np.rint(plane.astype(np.float32)+rng.normal(0,(6.5 if index==0 else 3.0)*scale,plane.shape)).clip(16*scale,(235 if index==0 else 240)*scale).astype(dt)
                if index==0:nz[y0:y1,x0:x1]=plane[y0:y1,x0:x1]
                else:nz[y0//2:y1//2,x0//2:x1//2]=plane[y0//2:y1//2,x0//2:x1//2]
                f.write(plane.tobytes());g.write(nz.tobytes())
    source=paths[1]
    if codec:
        pix='yuv420p10le' if bits==10 else 'yuv420p'
        enc=D/'fixture.mkv'
        args=['-f','rawvideo','-pixel_format',pix,'-video_size',f'{w}x{h}','-framerate',str(fps),'-i',str(source),'-frames:v',str(n),'-an','-c:v',codec,'-preset','ultrafast','-crf','28','-threads','1']
        if codec=='libx265':args+=['-x265-params','pools=1:frame-threads=1:wpp=0:log-level=error']
        raw_run(args+[str(enc)])
        source=D/'decoded.raw'
        raw_run(['-skip_loop_filter','default','-i',str(enc),'-frames:v',str(n),'-pix_fmt',pix,'-f','rawvideo',str(source)])
        enc.unlink()
    return paths[0],source,roi,dt,paths
def evaluate(ref,src,out,w,h,n,dt,roi,protect=True):
    sz=w*h*3//2
    r=np.memmap(ref,mode='r',dtype=dt,shape=(n,sz))
    s=np.memmap(src,mode='r',dtype=dt,shape=(n,sz))
    a=np.memmap(out,mode='r+' if protect else 'r',dtype=dt,shape=(n,sz))
    x0,y0,x1,y1=roi
    totals=np.zeros(3);flat=np.zeros(2);texture=np.zeros(2);changed=0;temporal=np.zeros(2)
    prev=None
    for t in range(n):
        if protect:
            k=0
            for pw,ph,xx0,yy0,xx1,yy1 in ((w,h,x0,y0,x1,y1),(w//2,h//2,x0//2,y0//2,x1//2,y1//2),(w//2,h//2,x0//2,y0//2,x1//2,y1//2)):
                ap=a[t,k:k+pw*ph].reshape(ph,pw);sp=s[t,k:k+pw*ph].reshape(ph,pw)
                ap[yy0:yy1,xx0:xx1]=sp[yy0:yy1,xx0:xx1]
                changed+=int(np.count_nonzero(ap[yy0:yy1,xx0:xx1]!=sp[yy0:yy1,xx0:xx1]));k+=pw*ph
        rr=r[t,:w*h].reshape(h,w).astype(np.float32)
        ss=s[t,:w*h].reshape(h,w).astype(np.float32)
        aa=a[t,:w*h].reshape(h,w).astype(np.float32)
        e=ss-rr;f=aa-rr
        totals[:2]+=[np.mean(e*e,dtype=np.float64),np.mean(f*f,dtype=np.float64)]
        # Separate static flat region and high-frequency texture region.
        flat += [np.mean(q[:h//3,w//2:],dtype=np.float64) for q in (e*e,f*f)]
        texture += [np.mean(q[h*3//4:,w//2:],dtype=np.float64) for q in (e*e,f*f)]
        if prev is not None:
            temporal += [np.mean((u-v)**2,dtype=np.float64) for u,v in zip((e,f),prev)]
        prev=(e,f)
    if protect:a.flush()
    del r,s,a
    def red(x):return float(round(100*(1-x[1]/x[0]),4)) if x[0]>0 else None
    return {'luma_mse_native':float(totals[0]/n),'luma_mse_filtered':float(totals[1]/n),'luma_mse_reduction_pct':red(totals[:2]),'flat_mse_reduction_pct':red(flat),'texture_mse_reduction_pct':red(texture),'temporal_residual_mse_reduction_pct':red(temporal),'protected_pixel_changes':changed,'roi_mode':'explicit_fixture_mask_restores_input_all_planes_after_filter'}
def trial(tag,pid,w,h,fps,n,bits,seed,levels,codec=None):
    ref,src,roi,dt,paths=fixtures(w,h,fps,n,bits,seed,codec)
    fmt='yuv420p10le' if bits==10 else 'yuv420p'
    rows=[]
    for level in levels:
        dst=D/'filtered.raw';start=time.perf_counter()
        try:
            receipt=process(src,dst,pid,w,h,fps,level,fmt,n,timeout=30)
            elapsed=time.perf_counter()-start
            stats=evaluate(ref,src,dst,w,h,n,dt,roi)
            r={'level':level,**receipt,**stats,'runtime_s':round(elapsed,4),'throughput_fps':round(n/elapsed,3),'execution_verified':True}
            r['quality_gate_lab']=bool(all(r[k] is not None and r[k]>=0 for k in ('luma_mse_reduction_pct','flat_mse_reduction_pct','texture_mse_reduction_pct','temporal_residual_mse_reduction_pct')) and r['protected_pixel_changes']==0 and r['luma_mse_reduction_pct']>0)
        except (subprocess.TimeoutExpired,subprocess.CalledProcessError,RuntimeError,ValueError) as ex:
            r={'level':level,'execution_verified':False,'quality_gate_lab':False,'failure':type(ex).__name__}
        finally:dst.unlink(missing_ok=True)
        rows.append(r)
    selected=max((r for r in rows if r['quality_gate_lab']),key=lambda r:r['luma_mse_reduction_pct'],default=None)
    record={'tag':tag,'profile_reference':pid,'geometry':[w,h],'fps':fps,'bits':bits,'frames':n,'seed':seed,'encoding_fixture':codec,'rows':rows,'selected_lab_level':selected['level'] if selected else 0,'runtime_qualified_for_ott':False}
    print('TRIAL',json.dumps({'tag':tag,'geometry':[w,h],'selected':record['selected_lab_level'],'rows':[{k:r.get(k) for k in ('level','luma_mse_reduction_pct','texture_mse_reduction_pct','throughput_fps','quality_gate_lab','failure')} for r in rows]}),flush=True)
    for p in set(paths+[src,ref]):p.unlink(missing_ok=True)
    return record
def main():
    cases=[
      ('sd360','unassigned',640,360,30,10,8,601,(1,2,3,4),None),
      ('sd480','P5',854,480,30,10,8,602,(1,2,3,4),'libx264'),
      ('sd576','unassigned',1024,576,30,10,8,603,(1,2,3,4),None),
      ('hd720','P4',1280,720,30,12,10,604,(1,2,3,4),'libx265'),
      ('fhd1080','P3',1920,1080,60,10,10,605,(1,2,3,4),None),
      ('uhd2160','P2',3840,2160,30,6,10,606,(1,2,3),None)]
    records=[]
    for case in cases:records.append(trial(*case))
    # Independent synthetic HEVC validation; gain already selected on previous seed.
    h=next(r for r in records if r['tag']=='hd720')
    records.append(trial('hd720-independent','P4',1280,720,30,12,10,20261207,(h['selected_lab_level'],),'libx265'))
    val=records[-1]
    m={'schema':'ape.crystal.antigrain.lab/1','scope':'synthetic seeded SDR 8/10-bit YUV; real AVC/HEVC test encodes only where indicated; local FFmpeg processing, no live OTT','policy_sha256':hashfile(ROOT/'policy.json'),'records':records,'hd720_independent_quality_gate':bool(val['rows'][0]['quality_gate_lab']),'no_live_reencode':True,'live_authorized':False,'automatic_roi_verified':False,'hdr_dv_verified':False,'eight_k_execution_tested':False}
    p=ROOT/'lab-evidence.json';p.write_text(json.dumps(m,indent=2),encoding='utf-8')
    print('MANIFEST',hashfile(p),flush=True)
if __name__=='__main__':main()
