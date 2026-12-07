"""Strictly scoped OTT HUD evidence. Never promotes OSD values to decoded metadata."""
import math
REVISION='6.0.2'
FIELDS={'ott_hud_epoch':(1,2**53-1),'ott_hud_height':(100,4320),
        'ott_hud_nominal_fps':(1,240),'ott_hud_bitrate_mbps':(.001,10000),
        'ott_hud_interlaced':(0,1),'ott_hud_age_ms':(0,3000)}
def num(x):
    return type(x) in (int,float) and math.isfinite(x)
def integer(x):
    return num(x) and int(x)==x
def reference_plan(evidence,display_hz,index,fidelity):
    result={'schema':'ape.crystal.hud-reference/1','revision':'6.0.2',
            'scope':'conditional_reference_from_fresh_ott_hud_not_decoder',
            'status':'await_fresh_progressive_hud','height_matches':[],
            'nominal_matches':[],'assigned_profile':None,'reference_recipes':[],
            'cadence':None,'selected_live_recipe':None,'applied_filters':[],
            'live_actuator_verified':False,'apply_authorized':False,
            'display_change_authorized':False,'no_reencode':True}
    if not evidence or evidence.get('interlaced_label') is not False:
        return result
    h=evidence['height_label'];fps=evidence.get('nominal_fps_label')
    for k,v in (index or {}).items():
        px=v.get('source_resolution_declared_px')
        if not isinstance(px,list) or len(px)!=2 or px[1]!=h:continue
        result['height_matches'].append(k)
        nominal=v.get('nominal_fps')
        if num(fps) and num(nominal) and abs(fps-nominal)<=max(.06,nominal*.0011):
            result['nominal_matches'].append(k)
    # Preserve exact historical recipe geometry; HUD height alone cannot confirm width.
    f=fidelity or {}
    for rid in f.get('resolution_candidates',{}).get(str(h),[]):
        r=f.get('recipes',{}).get(rid,{})
        px=r.get('input_px')
        if isinstance(px,list) and len(px)==2 and px[1]==h:
            result['reference_recipes'].append({'id':rid,'reference_input_px':px,
                'reference_output_px':r.get('output_px'),'reference_verdict':r.get('reference_verdict'),
                'source_geometry_verified':False,'apply_authorized':False})
    if num(fps) and 1<=fps<=240 and num(display_hz) and 1<=display_hz<=1000:
        ratio=display_hz/fps;multiple=round(ratio)
        compatible=multiple>=1 and abs(display_hz-multiple*fps)<=max(.06,multiple*fps*.0011)
        result['cadence']={'label_fps':fps,'reported_display_hz':display_hz,
                           'ratio':round(ratio,6),'nearest_integer_multiple':multiple,
                           'status':'NEAR_INTEGER_IF_LABEL_MATCHES' if compatible else 'NONINTEGER_IF_LABEL_EXACT',
                           'source_cadence_verified':False,'refresh_change_authorized':False}
    result['status']='conditional_nominal_profile_candidates' if result['nominal_matches'] else ('conditional_geometry_recipes_only' if result['reference_recipes'] else 'no_matching_historical_recipe')
    return result

def describe(o,index=None,fidelity=None):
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
        'crystal_reference_plan':reference_plan(evidence,o.get('display_hz'),index,fidelity),
        'status':'HUD_REPORTED' if evidence else 'UNKNOWN','channel_identity_verified':False,
        'decoded_metadata_verified':False,'source_width_verified':False,'cadence_verified':False,
        'used_for_live_neural_admission':False}
