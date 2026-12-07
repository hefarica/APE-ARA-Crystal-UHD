"""Strictly scoped OTT HUD evidence. Never promotes OSD values to decoded metadata."""
import math
REVISION='6.0.1'
FIELDS={'ott_hud_epoch':(1,2**53-1),'ott_hud_height':(100,4320),
        'ott_hud_nominal_fps':(1,240),'ott_hud_bitrate_mbps':(.001,10000),
        'ott_hud_interlaced':(0,1),'ott_hud_age_ms':(0,3000)}
def num(x):
    return type(x) in (int,float) and math.isfinite(x)
def integer(x):
    return num(x) and int(x)==x
def describe(o):
    age=o.get('sample_age_ms');hud_age=o.get('ott_hud_age_ms')
    valid=(num(age) and 0<=age<=2000 and num(hud_age) and 0<=hud_age<=3000 and age+hud_age<=3000
        and integer(o.get('ott_hud_epoch')) and 1<=o['ott_hud_epoch']<=2**53-1
        and integer(o.get('ott_hud_height')) and 100<=o['ott_hud_height']<=4320
        and integer(o.get('ott_hud_interlaced')) and o['ott_hud_interlaced'] in (0,1))
    evidence=None
    if valid:
        evidence={'epoch_observed':int(o['ott_hud_epoch']),'height_label':int(o['ott_hud_height']),
                  'interlaced_label':bool(o['ott_hud_interlaced']),'nominal_fps_label':o.get('ott_hud_nominal_fps'),
                  'bitrate_label_mbps':o.get('ott_hud_bitrate_mbps'),'age_ms':round(age+hud_age,3),
                  'scope':'ott_visible_hud_label_not_decoder_measurement'}
    height_reference=None
    if evidence is not None and not evidence['interlaced_label'] and 100<=evidence['height_label']<=2160:
        height=evidence['height_label']
        fps=evidence.get('nominal_fps_label')
        height_reference={'scope':'conditional_height_only_not_verified_geometry',
                          'source_height_label':height,'target_height':2160,
                          'height_scale':round(2160/height,6),'pixel_ratio':None,'source_width':None,
                          'nominal_inference_capacity_fps':round(fps*1.3,3) if num(fps) and 1<=fps<=240 else None,
                          'preserve_aspect':True,'apply_authorized':False}
    return {'schema':'ape.source.intelligence/1','revision':REVISION,'hud':evidence,'height_reference':height_reference,
        'status':'HUD_REPORTED' if evidence else 'UNKNOWN','channel_identity_verified':False,
        'decoded_metadata_verified':False,'source_width_verified':False,'cadence_verified':False,
        'used_for_live_neural_admission':False}
