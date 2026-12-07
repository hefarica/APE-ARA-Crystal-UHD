"""Isolated real FFmpeg runner for explicitly supplied local SDR lab frames.
No stream credentials, no playlists, no reencode, no production actuators.
"""
import json,subprocess,shutil,math,hashlib
from pathlib import Path
D=Path(__file__).resolve().parent
POLICY=json.loads((D/'policy.json').read_bytes())
def graph(pid,w,h,fps,level):
    lua=shutil.which('lua5.1') or shutil.which('lua')
    if not lua:raise RuntimeError('Lua runtime unavailable')
    if type(level)!=int or not 0<=level<=4:raise ValueError('level')
    q=subprocess.run([lua,str(D/'resolve.lua'),pid,str(w),str(h),str(fps),str(level)],capture_output=True,text=True,timeout=2,check=True)
    out=q.stdout.strip()
    if pid=='unassigned':
        band='sd' if h<=576 else 'hd' if h<=720 else 'fhd' if h<=1080 else 'uhd' if h<=2160 else '8k'
        expected=POLICY['bands'][band][str(level)]
    else:expected=POLICY['profiles'][pid]['levels'][str(level)]
    if out!=expected:raise ValueError('Lua/JSON disagreement')
    return out
def process(src,dst,pid,w,h,fps,level,pix_fmt,frames,timeout=60):
    # Only trusted, bounded regular local raw files. No arbitrary FFmpeg options.
    src,dst=Path(src),Path(dst)
    if not src.is_file() or src.is_symlink() or dst.exists() or src.resolve()==dst.resolve():raise ValueError('local files')
    if pix_fmt not in ('yuv420p','yuv420p10le') or w%2 or h%2 or w<2 or h<2 or w*h>8294400 or not 1<=frames<=120:raise ValueError('lab bounds')
    if not math.isfinite(fps) or not 1<=fps<=60:raise ValueError('fps')
    bytes_frame=w*h*3//2*(2 if pix_fmt.endswith('10le') else 1)
    if src.stat().st_size!=bytes_frame*frames:raise ValueError('raw input size')
    g=graph(pid,w,h,fps,level)
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-n','-threads','1','-filter_threads','1','-f','rawvideo','-pixel_format',pix_fmt,'-video_size',f'{w}x{h}','-framerate',str(fps),'-i',str(src),'-frames:v',str(frames),'-an','-vf',g,'-pix_fmt',pix_fmt,'-f','rawvideo',str(dst)]
    subprocess.run(cmd,check=True,timeout=timeout)
    if dst.stat().st_size!=bytes_frame*frames:raise RuntimeError('output raster/format/frame count mismatch')
    return {'filtergraph':g,'frames':frames,'output_px':[w,h],'pixel_format':pix_fmt,'cadence_fps':fps,'live_authorized':False}
