"""Common geometry and bounded visual reference for all twelve APE profiles.
No renderer, encoder, device writes, or certification claims.
"""
import hashlib
import json
import math
from fractions import Fraction
from pathlib import Path

_RAW=Path(__file__).with_name('Crystal-UHD-Equivalent-Policy.json').read_bytes()
POLICY=json.loads(_RAW)
POLICY_SHA256=hashlib.sha256(_RAW).hexdigest()
assert POLICY['schema']=='ape.crystal.uhd.equivalence/1'
assert POLICY['execution']['apply_authorized'] is False
assert len(set(POLICY['profile_ids']))==12

def integer(x,maximum=16384):
    return type(x) in (int,float) and math.isfinite(x) and 1<=x<=maximum and int(x)==x

def geometry(w,h,sar_num=1,sar_den=1):
    if not all(integer(x) for x in (w,h)) or not all(integer(x,65535) for x in (sar_num,sar_den)):
        raise ValueError('invalid source geometry')
    w,h,n,d=map(int,(w,h,sar_num,sar_den))
    dar=Fraction(w*n,h*d)
    if not Fraction(1,16)<=dar<=16:
        raise ValueError('unsupported display aspect ratio')
    tw,th=POLICY['target_canvas_px']
    if w>=tw or h>=th:
        return {'coded_px':[w,h],'sar':[n,d],'dar':[dar.numerator,dar.denominator],
                'canvas_px':[tw,th],'active_reference_px':None,'mode':'native_uhd_preserve',
                'linear_scale':1.0,'pixel_ratio':1.0,'reference_caps':None}
    # Fit without stretching. Even dimensions keep 4:2:0 reference geometry valid.
    if dar>=Fraction(tw,th):
        aw=tw; ah=max(2,2*int(Fraction(tw,2)/dar))
    else:
        ah=th; aw=max(2,2*int(Fraction(th,2)*dar))
    scale=min(Fraction(aw*d,w*n),Fraction(ah,h))
    linear=float(scale)
    area=aw*ah/(w*h)
    weight=min(1.2,max(.4,math.sqrt(linear/4.5)))
    anchor=POLICY['anchor']
    caps={'cas_luma_max':round(anchor['cas_luma_cap']*weight,4),
          'spatial_luma_reference_max':round(anchor['spatial_luma_cap']*weight,4),
          'spatial_chroma_reference_max':round(anchor['spatial_chroma_cap']*weight,4),
          'cas_chroma':0,'grain':0,'extra_saturation':0,'extra_contrast':0,
          'temporal_denoise':0,'anti_ringing':'local_source_plane_envelope'}
    return {'coded_px':[w,h],'sar':[n,d],'dar':[dar.numerator,dar.denominator],
            'canvas_px':[tw,th],'active_reference_px':[aw,ah],
            'mode':'aspect_preserving_reference','linear_scale':round(linear,6),
            'pixel_ratio':round(area,6),'reference_caps':caps}

def resolve(profile_id,obs,scot):
    w,h=obs.get('source_width'),obs.get('source_height')
    n,d=obs.get('source_sar_num'),obs.get('source_sar_den')
    age=obs.get('sample_age_ms')
    fresh=type(age) in (int,float) and math.isfinite(age) and 0<=age<=2000
    source_known=fresh and integer(w) and integer(h)
    sar_known=integer(n,65535) and integer(d,65535)
    ref=None; status='source_geometry_unknown'
    if source_known:
        try:
            ref=geometry(w,h,n,d) if sar_known else geometry(w,h)
            status='reference_only' if sar_known else 'square_pixel_reference_only_sar_unknown'
            if ref['mode']=='native_uhd_preserve':status='native_uhd_preserve'
        except ValueError:status='unsupported_aspect_ratio'
    return {'schema':POLICY['schema'],'revision':POLICY['revision'],'policy_sha256':POLICY_SHA256,
            'profile_id':profile_id,'coverage_profile_count':len(POLICY['profile_ids']),
            'source_evidence':'device_reported' if source_known else 'unknown',
            'sar_evidence':'device_reported' if source_known and sar_known else 'unknown',
            'status':status,'reference':ref,
            'anchor_user_reported_px':POLICY['anchor']['coded_px'],
            'anchor_live_verified':False,'scot_state':scot.get('state','none'),
            'apply_authorized':False,'live_calibration_verified':False,
            'server_video_processing':False,'no_reencode':True,'action':'hold_native'}
