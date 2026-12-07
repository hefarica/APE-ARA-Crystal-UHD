"""Offline hybrid neural restoration: explicit protected regions + conservative graphic hints.
No live video access, no OCR claims, no renderer integration.
"""
import argparse, pathlib, importlib.util, math, json, time, hashlib, subprocess, statistics
import numpy as np
HERE=pathlib.Path(__file__).parent
spec=importlib.util.spec_from_file_location('espcn_bench',HERE/'benchmark-espcn.py')
e=importlib.util.module_from_spec(spec);spec.loader.exec_module(e)

def dilate(a,r):
    p=np.pad(a,((r,r),(r,r)),mode='edge')
    return np.lib.stride_tricks.sliding_window_view(p,(2*r+1,2*r+1)).max(axis=(-2,-1))
def box_mean(a,r):
    p=np.pad(a.astype(np.float64),((r,r),(r,r)),mode='edge')
    s=np.pad(p,((1,0),(1,0))).cumsum(0).cumsum(1);n=2*r+1
    return (s[n:,n:]-s[:-n,n:]-s[n:,:-n]+s[:-n,:-n])/(n*n)
def graphic_hint(a):
    x=a.astype(np.float64)
    v=np.maximum(0,box_mean(x*x,4)-box_mean(x,4)**2)
    gy,gx=np.gradient(x)
    return dilate(dilate(gx*gx+gy*gy>625,3)&dilate(v<40,3),4)
def protected_mask(a,rects,previous=None):
    # Explicit boxes are authoritative, heuristics only add protection.
    hint=graphic_hint(a);m=hint.copy()
    for x0,y0,x1,y1 in rects:
        if not(0<=x0<x1<=a.shape[1] and 0<=y0<y1<=a.shape[0]):raise ValueError('invalid ROI')
        m[y0:y1,x0:x1]=True
    if previous is not None:m|=previous
    return dilate(m,2),hint

def compose(lo,neural,classic,mask):
    # Classic is independently clamped to local source bounds.
    if neural.shape!=classic.shape or classic.shape!=(lo.shape[0]*3,lo.shape[1]*3):raise ValueError('geometry mismatch')
    if mask.shape!=lo.shape:raise ValueError('mask mismatch')
    hard=np.repeat(np.repeat(mask,3,axis=0),3,axis=1)
    # Feather OUTSIDE hard protection only. No neural pixels inside mask.
    alpha=np.ones(lo.shape,np.float32)*.5
    alpha[mask]=0
    for r in (3,2,1):alpha[dilate(mask,r)]=.5*r/4
    alpha[mask]=0
    alpha=np.repeat(np.repeat(alpha,3,0),3,1)
    b=e.guard(lo,classic);n=e.guard(lo,neural)
    result=e.q(b+alpha*(n-b));base=e.q(b)
    assert np.array_equal(result[hard],base[hard])
    return result,base,hard

def psnr(ref,a):
    mse=float(np.mean((ref.astype(np.float64)-a.astype(np.float64))**2))
    return mse,10*math.log10(255**2/mse) if mse else None

def main():
    p=argparse.ArgumentParser();p.add_argument('--fixture',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);args=p.parse_args()
    root=args.output;root.mkdir(mode=0o700,parents=True,exist_ok=True)
    model=e.get_model(root);s=e.create_session(model)
    # 250 consecutive frames at original 25 fps from existing lab fixture.
    # The overlaid scoreboard is synthetic with known ground truth, not broadcast footage.
    vf="crop=672:672:624:204,format=gray,drawbox=x=12:y=12:w=312:h=90:color=black:t=fill,drawtext=text='10 KANSAS':fontsize=36:fontcolor=white:x=25:y=33"
    b=subprocess.check_output(['ffmpeg','-hide_banner','-loglevel','error','-threads','1','-filter_threads','1','-i',str(args.fixture),'-vf',vf,'-frames:v','250','-f','rawvideo','-pix_fmt','gray','pipe:1'],timeout=30)
    frames=np.frombuffer(b,np.uint8).reshape(-1,672,672)
    assert len(frames)==250,len(frames)
    known=(4,4,108,34);roi=np.zeros((224,224),bool);roi[4:34,4:108]=True
    highroi=np.repeat(np.repeat(roi,3,0),3,1)
    rows=[];prev_hint=None;previous=None;prior_ref=None;prev_base=None;prev_neural=None
    for i,ref in enumerate(frames):
        # 3x box average avoids subprocess per frame and preserves aligned test geometry.
        lo=np.rint(ref.reshape(224,3,224,3).mean(axis=(1,3))).astype(np.uint8)
        t=time.perf_counter();pred=e.infer(s,lo)
        # Native bilinear reconstruction using separable interpolation.
        pos=np.clip((np.arange(672)+.5)/3-.5,0,223);i0=pos.astype(int);i1=np.minimum(i0+1,223);w=pos-i0
        x=lo[:,i0]*(1-w)+lo[:,i1]*w
        classic=x[i0,:]*(1-w[:,None])+x[i1,:]*w[:,None]
        mask,hint=protected_mask(lo,[known],prev_hint);prev_hint=hint
        result,base,hard=compose(lo,pred,classic,mask)
        raw=e.q(pred)
        ms=(time.perf_counter()-t)*1000
        row={'frame':i,'ms':ms,'hint_recall_known_roi':float(hint[roi].mean()),'protected_fraction':float(mask.mean()),
             'known_roi_coverage':float(mask[roi].mean()),'protected_pixel_changes':int(np.count_nonzero(result[hard]!=base[hard])),
             'known_roi_pixel_changes':int(np.count_nonzero(result[highroi]!=base[highroi])),
             'mse_classic':psnr(ref,base)[0],'mse_raw_neural':psnr(ref,raw)[0],'mse_hybrid':psnr(ref,result)[0]}
        if previous is not None:
            # Temporal residual error against the actual reference difference, not motion-compensated flicker.
            rd=ref.astype(np.float32)-prior_ref.astype(np.float32)
            for name,cur,old in [('classic',base,prev_base),('raw_neural',raw,prev_neural),('hybrid',result,previous)]:
                delta=cur.astype(np.float32)-old.astype(np.float32)-rd
                row['temporal_delta_mse_'+name]=float(np.mean(delta*delta))
        previous=result;prior_ref=ref;prev_base=base;prev_neural=raw
        rows.append(row)
        if i==0:
            for n,a in [('reference',ref),('input',lo),('classic',base),('neural',raw),('hybrid',result),('mask',hard.astype(np.uint8)*255)]:e.pgm(root/('hybrid-'+n+'.pgm'),a)
    keys=[k for k in rows[-1] if k!='frame'];means={k:statistics.mean(r[k] for r in rows if k in r) for k in keys}
    m={'schema':'ape.neural.hybrid.lab/1','scope':'10 seconds of historical lab fixture, 224x224 source ROI, synthetic known scoreboard, 3x grayscale output; explicit ROI not automatic OCR; not live OTT','model_sha256':e.SHA,'fixture_sha256':e.digest(args.fixture),'frames':len(rows),'fps':25,'means':means,'max_protected_pixel_changes':max(r['protected_pixel_changes'] for r in rows),'min_roi_coverage':min(r['known_roi_coverage'] for r in rows),'inference_and_composition_fps':1000/means['ms'],'runtime_required_fps':32.5,'live_authorized':False,'rows':rows}
    (root/'hybrid-manifest.json').write_text(json.dumps(m,indent=2))
    print(json.dumps({k:v for k,v in m.items() if k!='rows'},ensure_ascii=True),flush=True)
    print('SHA256',e.digest(root/'hybrid-manifest.json'),flush=True)
if __name__=='__main__':main()

