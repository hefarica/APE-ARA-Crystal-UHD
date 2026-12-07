"""Local controlled-frame CLI; explicit SDR test only. No OTT or network access."""
import argparse,json
from worker import process
p=argparse.ArgumentParser()
p.add_argument('input');p.add_argument('output')
p.add_argument('--profile',required=True);p.add_argument('--width',type=int,required=True)
p.add_argument('--height',type=int,required=True);p.add_argument('--fps',type=float,required=True)
p.add_argument('--level',type=int,choices=range(5),required=True)
p.add_argument('--pixel-format',choices=('yuv420p','yuv420p10le'),required=True)
p.add_argument('--frames',type=int,required=True)
p.add_argument('--sdr-lab',action='store_true',required=True,help='Explicitly confirm local SDR laboratory input.')
a=p.parse_args()
print(json.dumps(process(a.input,a.output,a.profile,a.width,a.height,a.fps,a.level,a.pixel_format,a.frames),indent=2))
