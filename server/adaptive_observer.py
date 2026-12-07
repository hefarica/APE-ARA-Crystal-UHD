"""Adaptive ARA observation scheduling, separate from any video actuation."""
from adaptive_quality import POLICY, number

CONTROL=POLICY['observer_control']
REV=CONTROL['revision']
SCHEMA='ape.ara.observer-control/1'
SCOPE='ara_api_and_scot_provider_queries_only'
assert CONTROL['normal_poll_ms']==1000 and CONTROL['invalid_capture_poll_ms']==2000
assert CONTROL['ttl_ms']==2500

def issue(seq,phase,obs,quality):
    if phase!='native' or obs.get('fixture') is True:
        return None
    age=obs.get('sample_age_ms')
    fresh=number(age) and 0<=age<=POLICY['observation_max_age_ms']
    invalid=fresh and quality.get('capture_valid') is False and quality.get('invalid_capture_report_streak',0)>=POLICY['capture_invalid_streak']
    return {'schema':SCHEMA,'revision':REV,'seq':seq,
            'mode':'backoff_invalid_capture' if invalid else 'normal',
            'poll_ms':CONTROL['invalid_capture_poll_ms'] if invalid else CONTROL['normal_poll_ms'],
            'ttl_ms':CONTROL['ttl_ms'],'scope':SCOPE,'observer_authorized':True,
            'video_action':'unchanged','video_apply_authorized':False,
            'media_projection_capture_changed':False}

def receipt(obs,ack,old,now):
    names=('ara_observer_seq','ara_observer_interval_ms','ara_observer_gap_ms')
    base={'schema':'ape.ara.observer-receipt/1','revision':REV,
          'status':'not_reported','scope':SCOPE,'physical_capture_or_video_verified':False}
    if not any(k in obs for k in names):
        return base
    if not all(type(obs.get(k)) is int for k in names):
        return dict(base,status='invalid_report')
    seq,target,gap=(obs[k] for k in names)
    cmd=(old or {}).get('observer_command') or {}
    if not ack or ack.get('seq')!=seq or ack.get('action')!='hold_native' or ack.get('result')!='observed' or cmd.get('seq')!=seq or cmd.get('poll_ms')!=target:
        return dict(base,status='unmatched_report')
    age=obs.get('sample_age_ms')
    if not number(age) or not 0<=age<=POLICY['observation_max_age_ms']:
        return dict(base,status='stale_report')
    server_gap=round(1000*(now-old['seen']),3)
    # Reported client scheduling and arrival times are evidence of the control
    # exchange only. They are not optical or independent hardware measurements.
    ok=target-50<=gap<=target+1600 and target-300<=server_gap<=target+2500
    return dict(base,status='client_reported_schedule_consistent' if ok else 'schedule_mismatch',
                confirmed_seq=seq,reported_target_ms=target,
                reported_exchange_gap_ms=gap,server_arrival_gap_ms=server_gap)
