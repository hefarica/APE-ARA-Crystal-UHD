"""Bounded pattern detection and baseline learning, never a live renderer.
SCOT aggregates are insufficient to identify optical halo, blocking or flicker.
No persistent channel identity is available from the installed ARA companion.
"""
import hashlib
import json
import math
from statistics import median
from pathlib import Path

_RAW=Path(__file__).with_name('Adaptive-Quality-Policy.json').read_bytes()
POLICY=json.loads(_RAW)
SHA=hashlib.sha256(_RAW).hexdigest()
REV=POLICY['revision']
LIMIT=POLICY['window_reports']
assert POLICY['schema']=='ape.adaptive-quality.policy/1'
assert POLICY['rules']['live_action']=='hold_native'
assert 5<=LIMIT<=64

def number(x):
    return type(x) in (int,float) and math.isfinite(x)

def ge(x,n):
    return number(x) and x>=n

def valid_identity(pid,o):
    # Epoch must be supplied by a real source-change observer, never inferred from dimensions.
    if not isinstance(pid,str) or not number(o.get('source_epoch')) or int(o['source_epoch'])!=o['source_epoch']:
        return None
    fields=('source_width','source_height','source_fps','source_codec','source_sar_num','source_sar_den')
    vals=tuple(o.get(k) for k in fields)
    if not all(ge(x,1) for x in (vals[0],vals[1],vals[2],vals[4],vals[5])) or not isinstance(vals[3],str):
        return None
    return (pid,int(o['source_epoch']),*vals,o.get('hdr'),o.get('protected'))

def detect(pid,o,scot,pacing,previous=None,phase='native'):
    previous=previous or {}
    fresh=number(o.get('sample_age_ms')) and 0<=o['sample_age_ms']<=POLICY['observation_max_age_ms']
    identity=valid_identity(pid,o) if fresh else None
    same=identity is not None and identity==previous.get('identity')
    baseline=list(previous.get('buffer_history',[]))[-LIMIT:] if same else []
    errors=[];unknown=[];observed=[]
    state=scot.get('state','none')
    measured=scot.get('measurements') or {}
    if not fresh:unknown.append('stale_observation')
    if o.get('playing') is not True:unknown.append('playback_unknown_or_inactive')
    if o.get('ready') is not True:unknown.append('readiness_unknown')
    if identity is None:unknown.append('source_identity_unverified')
    if not number(o.get('buffer_ms')):unknown.append('buffer_unknown')
    if not number(o.get('available_ram_mib')):unknown.append('memory_unknown')
    if not ge(o.get('thermal_status'),0):unknown.append('thermal_unknown')
    if not number(o.get('frames_delta')) or not number(o.get('dropped_delta')):unknown.append('decoder_counters_unknown')
    if o.get('hardware_decoder_observed') is not True:unknown.append('hardware_decoder_unverified')
    if o.get('hdr') is not False or o.get('protected') is not False:unknown.append('sdr_or_protection_unknown')
    if o.get('local_protection') is not False:unknown.append('local_protection_unverified')
    if o.get('source_error') is not False:unknown.append('source_health_unverified')
    if pacing.get('cadence')!='INTEGER_MULTIPLE':unknown.append('cadence_not_verified')
    if pacing.get('cadence') in ('NONINTEGER_CADENCE','DISPLAY_BELOW_SOURCE_FPS'):errors.append('cadence_mismatch')
    if not ge(pacing.get('schedule_samples'),10) or not number(pacing.get('schedule_error_p95_ms')):
        unknown.append('presentation_schedule_unknown')
    if fresh:
        if o.get('source_error') is True:errors.append('source_error')
        if o.get('local_protection') is True:errors.append('local_protection')
        if ge(o.get('thermal_status'),POLICY['thermal_risk_min']):errors.append('thermal_pressure')
        if number(o.get('available_ram_mib')) and o['available_ram_mib']<POLICY['ram_risk_min_mib']:errors.append('memory_pressure')
        if number(o.get('buffer_ms')) and o['buffer_ms']<POLICY['buffer_risk_min_ms']:errors.append('low_buffer')
        if ge(o.get('dropped_delta'),1) or pacing.get('decoder_pressure') is True:errors.append('decoder_drop_risk')
        if pacing.get('schedule_irregularity') is True:errors.append('presentation_jitter')
    else:
        errors=[] # do not turn stale metadata into current diagnosis
    flat=state=='dark_or_unavailable'
    transport_valid=fresh and state in ('active','degraded') and number(scot.get('received_frame_age_ms')) and 0<=scot['received_frame_age_ms']<=POLICY['capture_max_age_ms']
    guard=POLICY['capture_static_guard']
    motion=measured.get('scot_motion_delta')
    suspect_static=(transport_valid and ge(measured.get('scot_frames'),guard['min_frames'])
                    and number(motion) and 0<=motion<=guard['max_motion_delta'])
    static_streak=min(LIMIT,previous.get('static_streak',0)+1) if suspect_static else 0
    # A static compositor sample can be a real static scene, an overlay, or an
    # unavailable video plane. It is not evidence of a playback freeze.
    valid_capture=transport_valid and not suspect_static
    invalid_streak=min(LIMIT,previous.get('invalid_streak',0)+1) if fresh and (state in ('dark_or_unavailable','stalled') or suspect_static) else 0
    if suspect_static:observed.append('static_composited_sample_unverified')
    if static_streak>=guard['min_reports_for_backoff']:observed.append('repeated_static_composited_samples')
    if flat:observed.append('uniform_or_unavailable_capture')
    if state=='stalled':observed.append('capture_stalled')
    if fresh and transport_valid and number(measured.get('scot_analysis_p95_ms')) and measured['scot_analysis_p95_ms']>POLICY['scot_analysis_budget_ms']:errors.append('capture_analysis_over_budget')
    if invalid_streak>=POLICY['capture_invalid_streak']:observed.append('repeated_invalid_capture_reports')
    b=o.get('buffer_ms')
    learned=None
    if same and len(baseline)>=POLICY['minimum_baseline_reports']:
        med=median(baseline);mad=median(abs(x-med) for x in baseline)
        learned={'reports':len(baseline),'median_buffer_ms':med,'mad_buffer_ms':mad}
        if fresh and number(b) and b<med*(1-POLICY['buffer_relative_drop']) and med-b>max(3*mad,POLICY['baseline_buffer_mad_floor_ms']):
            errors.append('buffer_below_learned_baseline')
    eligible=(phase=='native' and not o.get('fixture',False) and identity is not None and fresh and valid_capture and not errors and not unknown and ge(o.get('frames_delta'),1) and o.get('dropped_delta')==0)
    if eligible:baseline=(baseline+[b])[-LIMIT:]
    recovery=min(LIMIT,previous.get('healthy_streak',0)+1) if eligible and same else (1 if eligible else 0)
    if errors:condition='RISK'
    elif unknown or not valid_capture:condition='UNOBSERVABLE'
    elif recovery<POLICY['recovery_reports']:condition='WARMING'
    else:condition='OBSERVED_STABLE'
    priorities=[]
    if any(x in errors for x in ('low_buffer','buffer_below_learned_baseline','source_error')):priorities.append('investigate_transport_and_buffer')
    if any(x in errors for x in ('decoder_drop_risk','presentation_jitter','cadence_mismatch')):priorities.append('investigate_cadence_and_decoder')
    if any(x in errors for x in ('memory_pressure','thermal_pressure','capture_analysis_over_budget')):priorities.append('reduce_optional_work_if_supported')
    if not valid_capture:priorities.append('obtain_valid_video_observation')
    if invalid_streak>=POLICY['capture_invalid_streak']:priorities.append('request_bounded_capture_backoff_if_supported')
    if identity is None:priorities.append('obtain_verified_source_epoch_and_metadata')
    report={'schema':'ape.adaptive-quality.advice/1','revision':REV,'policy_sha256':SHA,
            'condition':condition,'patterns':list(dict.fromkeys(errors+observed)),
            'unknown':unknown,'invalid_capture_report_streak':invalid_streak,
            'capture_valid':valid_capture,'capture_transport_valid':transport_valid,'static_capture_report_streak':static_streak,'video_plane_verified':False,'visual_learning_eligible':False,'baseline':learned,'baseline_reports':len(baseline),
            'learning_state':'collecting_healthy_baseline' if eligible else 'not_eligible',
            'healthy_streak':recovery,'priorities':priorities,'visual_artifacts':'NOT_VERIFIABLE',
            'optical_learning':'not_authorized_without_matched_evidence',
            'scope':'session_observation_not_channel_certification',
            'action':'hold_native','apply_authorized':False,'server_video_processing':False}
    return report,{'identity':identity,'buffer_history':baseline,'invalid_streak':invalid_streak,'static_streak':static_streak,'healthy_streak':recovery}

# Offline scoring only. Each row must be measured by an independent lab
# instrument; this function checks data consistency, not sensor authenticity.
_METRICS=('luma_overshoot_pct','chroma_overshoot_pct','contour_rms_px','noise_rms','blocking_ratio',
          'banding_metric','flicker_rms','texture_score','legibility_score','drops','underruns',
          'throughput_ratio','chroma_sharpen','added_grain')
def valid_lab_row(row):
    if not isinstance(row,dict):return False
    if any(not isinstance(row.get(k),str) or not row[k] for k in ('session_id','profile_id','source_epoch','roi_id','source_hash','measurement_method')):return False
    h=row['source_hash']
    if len(h)!=64 or any(c not in '0123456789abcdef' for c in h):return False
    return all(number(row.get(k)) and row[k]>=0 for k in _METRICS)

def compare_lab(baseline,candidate):
    base={'scope':'offline_reference_only','live_authorized':False,'classification':'NOT_VERIFIABLE','decision':'hold_native'}
    if not valid_lab_row(baseline) or not valid_lab_row(candidate):return dict(base,reason='missing_measurement')
    keys=('session_id','profile_id','source_epoch','roi_id','source_hash','measurement_method')
    if any(baseline[k]!=candidate[k] for k in keys):return dict(base,reason='unmatched_measurements')
    p=POLICY['optical_gates'];b=baseline;c=candidate
    # Relative non-regression plus absolute ceilings. Do not average failed gates away.
    gates={
       'luma':c['luma_overshoot_pct']<=min(p['luma_overshoot_max_pct'],b['luma_overshoot_pct']),
       'chroma':c['chroma_overshoot_pct']<=min(p['chroma_overshoot_max_pct'],b['chroma_overshoot_pct']),
       'contour':c['contour_rms_px']<=min(p['contour_rms_max_px'],b['contour_rms_px']),
       'texture':b['texture_score']>0 and c['texture_score']>=p['texture_ratio_min']*b['texture_score'],
       'legibility':c['legibility_score']>=b['legibility_score'],
       'noise':c['noise_rms']<=b['noise_rms'],'blocking':abs(c['blocking_ratio']-1)<=abs(b['blocking_ratio']-1),
       'banding':c['banding_metric']<=b['banding_metric'],'flicker':c['flicker_rms']<=b['flicker_rms'],
       'drops':c['drops']<=b['drops'],'underruns':c['underruns']<=b['underruns'],
       'throughput':c['throughput_ratio']>=p['minimum_throughput_ratio'],
       'chroma_sharpen':c['chroma_sharpen']==0,'grain':c['added_grain']==0}
    hypotheses=[]
    if b['luma_overshoot_pct']>p['luma_overshoot_max_pct']:hypotheses.append('test_luma_local_envelope_and_lower_sharpen')
    if b['chroma_overshoot_pct']>p['chroma_overshoot_max_pct']:hypotheses.append('test_chroma_only_restoration')
    if b['contour_rms_px']>p['contour_rms_max_px']:hypotheses.append('test_directional_edge_interpolation')
    gains={k:round(b[k]-c[k],6) for k in ('luma_overshoot_pct','chroma_overshoot_pct','contour_rms_px','noise_rms','banding_metric','flicker_rms')}
    gains['blocking_distance_from_1']=round(abs(b['blocking_ratio']-1)-abs(c['blocking_ratio']-1),6)
    passed=all(gates.values()) and any(x>0 for x in gains.values())
    return dict(base,classification='MEASUREMENT_COMPARISON_ONLY',gates=gates,improvement=gains,
                candidate_reference_qualified=passed,reference_treatments=hypotheses,
                reason='reference_candidate_only' if passed else 'one_or_more_gates_failed_or_no_gain')
