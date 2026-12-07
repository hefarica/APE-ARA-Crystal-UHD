"""Fail-closed observation gate; not a renderer or optical certification."""
import math
REVISION='4.0.0'
def finite(x):
    return type(x) in (int,float) and math.isfinite(x)
def evaluate(obs,scot,pacing):
    fps,hz=obs.get('source_fps'),obs.get('display_hz')
    source_known=finite(fps) and fps>0
    display_known=finite(hz) and hz>0
    multiple=round(hz/fps) if source_known and display_known else None
    cadence='UNKNOWN' if multiple is None else ('PASS' if multiple>=1 and abs(hz-multiple*fps)<=.02 else 'FAIL')
    fresh=finite(obs.get('sample_age_ms')) and 0<=obs['sample_age_ms']<=2000
    frame_measurement=pacing.get('schedule_samples',0)>0 and finite(pacing.get('schedule_error_p95_ms'))
    reasons=[]
    if not fresh:reasons.append('stale_or_unknown_observation')
    if obs.get('playing') is not True:reasons.append('playback_not_verified')
    if cadence!='PASS':reasons.append('cadence_'+cadence.lower())
    if not frame_measurement:reasons.append('presentation_evidence_missing')
    if scot.get('state') not in ('active','degraded'):reasons.append('video_sample_unavailable')
    if pacing.get('decoder_pressure') or pacing.get('schedule_irregularity'):reasons.append('continuity_risk')
    return {'schema':'ape.live-acceptance/1','revision':REVISION,
            'same_session_required':True,'optical_and_motion_same_execution_required':True,
            'cadence_observation':cadence,'source_fps':fps,'display_hz':hz,
            'presentation_scope':'device_reported_not_optical',
            'optical_quality':'NOT_VERIFIED','joint_certification':'NOT_VERIFIED',
            'runtime_action':'hold_native','apply_authorized':False,
            'server_video_processing':False,'require_dedicated_renderer':True,
            'reasons':reasons+['no_verified_live_renderer','no_same_session_optical_manifest']}
