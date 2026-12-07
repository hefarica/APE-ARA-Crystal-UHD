"""Bounded self-contained FFmpeg reference canary; synthetic input only."""
import hashlib,json,re,subprocess,time,sys
from pathlib import Path
from crystal_fidelity import load,MASTER
base=Path(__file__).resolve().parent
def run(vf,w,h,n,timeout=12):
 # Explicit format, no automatic downgrade or live source access.
 args=['nice','-n','19','ffmpeg','-nostdin','-hide_banner','-loglevel','info','-threads','1','-filter_threads','1','-f','lavfi','-i',f'testsrc2=size={w}x{h}:rate=50,format=yuv420p10le','-vf',vf+',showinfo','-an','-frames:v',str(n),'-c:v','rawvideo','-threads','1','-fps_mode','passthrough','-f','framehash','-hash','sha256','-']
 start=time.monotonic()
 try:
  p=subprocess.run(args,capture_output=True,text=True,timeout=timeout)
  lines=[l for l in p.stderr.splitlines() if 'Parsed_showinfo_' in l and re.search(r'\bn:\s*\d+',l)]
  frames=[l for l in p.stdout.splitlines() if re.match(r'^\s*\d+,',l)]
  fmt=[re.search(r'fmt:(\S+)',l).group(1) for l in lines if re.search(r'fmt:(\S+)',l)]
  return {'ok':p.returncode==0 and len(frames)==n,'frames':len(frames),'format':fmt[-1] if fmt else None,'size':re.findall(r'\bs:(\d+x\d+)',lines[-1])[0] if lines and re.findall(r'\bs:(\d+x\d+)',lines[-1]) else None,'sar':re.findall(r'\bsar:(\d+/\d+)',lines[-1])[0] if lines and re.findall(r'\bsar:(\d+/\d+)',lines[-1]) else None,'wall_s':round(time.monotonic()-start,3),'framehash_sha256':hashlib.sha256(p.stdout.encode()).hexdigest() if frames else None,'error_class':None if p.returncode==0 else 'ffmpeg_rejected'}
 except subprocess.TimeoutExpired:return {'ok':False,'error_class':'bounded_timeout'}
def main():
 c=load(base/MASTER);receipts={'scope':'synthetic testsrc2; no provider, no player, no production claim','ffmpeg':subprocess.check_output(['ffmpeg','-version'],text=True).splitlines()[0],'filter_smoke':{},'recipes':{}}
 for name,f in c['filters'].items():
  if name=='libplacebo':
   q={'ok':False,'error_class':'gpu_backend_not_verified'}
  else:
   q=run(f['candidate_parameters'],160,96,5,8)
   q['retains_10bit']=q.get('format')=='yuv420p10le'
  receipts['filter_smoke'][name]=q
  print('FILTER',name,q.get('ok'),q.get('format'),q.get('error_class'),flush=True)
 # Check every selected reference graph on the actual installed FFmpeg.
 for k,r in c['recipes'].items():
  w,h=r['input_px'];q=run(r['filtergraph'],w,h,2,25)
  q['output_contract_ok']=q.get('ok') is True and q.get('format')=='yuv420p10le' and q.get('size')=='3840x2160' and q.get('sar')=='1/1'
  receipts['recipes'][k]=q
  print('RECIPE',k,q['output_contract_ok'],q.get('wall_s'),flush=True)
 assert all(q['output_contract_ok'] for q in receipts['recipes'].values()),'A selected reference graph failed backend compatibility'
 p=base/'canary-fidelity-receipts.json';p.write_text(json.dumps(receipts,indent=2,allow_nan=False)+'\n')
 print('ALL REFERENCE RECIPES PASSED',len(receipts['recipes']),flush=True)
if __name__=='__main__':main()
