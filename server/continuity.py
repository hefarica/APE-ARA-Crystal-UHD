"""APE continuity 3.1. Deterministic advisory controller; never opens a provider session."""
import math
from time import perf_counter_ns

MIB=1048576
FIELDS={
    'available_ram_mib':(0,1048576),'buffered_bytes':(0,2**40),
    'live_window_s':(0,86400),'rtt_ms':(0,120000),'jitter_ms':(0,120000),
    'loss_pct':(0,100),'no_progress_ms':(0,3600000),
    'source_fps':(1,240),'display_hz':(1,1000),
    'source_width':(1,16384),'source_height':(1,16384),
    'device_max_width':(1,16384),'device_max_height':(1,16384),
    'retry_after_ms':(0,86400000),'http_status':(100,599),
    'retry_attempt':(0,20),'sample_age_ms':(0,120000),
    'last_presented_end_us':(0,2**53-1),'candidate_start_us':(0,2**53-1)}
BOOL={'network_connected','request_failed','decoder_verified','effects_verified','cursor_verified','same_timeline_epoch'}
def signals(value):
    if value is None:return {}
    if not isinstance(value,dict) or set(value)-set(FIELDS)-BOOL:raise ValueError('Unknown continuity signal')
    out={}
    for k,v in value.items():
        if v is None:continue
        if k in BOOL:
            if type(v) is not bool:raise ValueError('Invalid boolean continuity signal')
        else:
            a,b=FIELDS[k]
            if type(v) not in (int,float) or not math.isfinite(v) or not a<=v<=b:raise ValueError('Invalid numeric continuity signal')
            if k in ('http_status','retry_attempt','source_width','source_height','device_max_width','device_max_height','buffered_bytes','last_presented_end_us','candidate_start_us') and int(v)!=v:raise ValueError('Expected integer')
        out[k]=v
    return out

def buffer_plan(p, bitrate, sig):
    # Existing buffers are not flushed. RAM budget limits additional allocations.
    ceiling=p['compressed_buffer_cap_mib']
    available=sig.get('available_ram_mib')
    resident=sig.get('buffered_bytes',0)/MIB
    if available is None:budget=min(ceiling,64)
    else:budget=min(ceiling,resident+max(0.0,available-192)*0.30)
    memory_seconds=budget*MIB*8/(bitrate*1e6)
    live=sig.get('live_window_s',float('inf'))
    cap=min(p['max_s'],memory_seconds,live)
    target=min(p['target_s'],cap)
    return target,cap,budget

def resume_gate(sig):
    # This is an advisory presentation gate, not a compressed-segment drop rule.
    # Only compare unwrapped PTS values expressed in the same confirmed epoch.
    if sig.get('cursor_verified') is not True or sig.get('same_timeline_epoch') is not True:
        return 'UNVERIFIED_TIMELINE'
    if 'last_presented_end_us' not in sig or 'candidate_start_us' not in sig:
        return 'UNVERIFIED_CURSOR'
    a,b=sig['last_presented_end_us'],sig['candidate_start_us']
    if b<a:return 'SUPPRESS_ALREADY_PRESENTED_FRAMES'
    if b>a:return 'GAP_DETECTED_NO_SEAMLESS_CLAIM'
    return 'CONTIGUOUS_CANDIDATE'

def decision(p, sample, legacy, previous, sig, now):
    started=perf_counter_ns()
    bitrate=sample['source_bitrate_mbps']
    b=sample['buffer_s']
    target,cap,budget=buffer_plan(p,bitrate,sig)
    coverage=legacy['coverage']
    instantaneous=legacy['throughput_mbps']/bitrate
    age=sig.get('sample_age_ms',0)
    fresh=age<=2000
    slope=None
    if previous:
        dt=now-previous['time']
        if .10<=dt<=8 and previous['fresh'] and fresh:
            raw=(b-previous['buffer'])/dt
            if -2.0<=raw<=5.0:
                slope=raw if previous['slope'] is None else .65*raw+.35*previous['slope']
    # Bound the estimated drain using the more pessimistic of observed trend and transport deficit.
    drain=max(0,1-min(coverage,instantaneous),-(slope or 0))
    horizon=None if drain<.02 else b/drain
    floor=min(p['warn_s'],max(.5,target*.55))
    rtt=sig.get('rtt_ms'); jitter=sig.get('jitter_ms'); loss=sig.get('loss_pct')
    network_bad=(rtt is not None and rtt>700) or (jitter is not None and jitter>180) or (loss is not None and loss>2)
    no_progress=sig.get('no_progress_ms',0)
    offline=sig.get('network_connected') is False
    memory_bad=sig.get('available_ram_mib',999999)<192
    status=sig.get('http_status')
    auth=status in (401,403,407)
    missing=status in (404,410)
    limited=status==429 or sig.get('retry_after_ms',0)>0
    network_failed=sig.get('request_failed') is True
    urgent=offline or b<=.5 or no_progress>=1200 or (horizon is not None and horizon<=max(2,p['prediction_horizon_s']/2))
    early=urgent or b<floor or coverage<p['risk_coverage'] or network_bad or network_failed or (horizon is not None and horizon<=p['prediction_horizon_s'])
    if not fresh:state='STALE_TELEMETRY'
    elif auth:state='AUTHORIZATION_REQUIRED'
    elif missing:state='SOURCE_UNAVAILABLE'
    elif limited:state='RATE_LIMITED'
    elif offline:state='NETWORK_DOWN'
    elif urgent:state='CRITICAL'
    elif early:state='PRE_FREEZE'
    elif memory_bad:state='MEMORY_PRESSURE'
    else:state='STABLE_CANDIDATE'
    # Hysteresis: release protection only with sustained adequate reserve and measured throughput.
    prev_good=previous['good'] if previous else 0
    good=prev_good+1 if state=='STABLE_CANDIDATE' and coverage>=p['recover_coverage'] and b>=floor else 0
    protect=state!='STABLE_CANDIDATE' or good<3
    retry='none'; delay=None
    if not fresh:retry='refresh_measurement'
    elif auth or missing:retry='do_not_retry'
    elif offline:retry='wait_for_network_callback'
    elif limited:retry='respect_retry_after';delay=max(2000,sig.get('retry_after_ms',0))
    elif network_failed:
        attempt=int(sig.get('retry_attempt',0))
        retry='retry_failed_request_same_session' if attempt<5 else 'wait_for_fresh_network_evidence'
        if attempt<5:delay=min(4000,250*(2**attempt))
    # The decoder/display and optional enhancement are distinct. Native source is never relabelled.
    dimensions_known=all(k in sig for k in ('source_width','source_height','device_max_width','device_max_height'))
    dimensions_fit=dimensions_known and sig['source_width']<=sig['device_max_width'] and sig['source_height']<=sig['device_max_height']
    fps=sig.get('source_fps'); hz=sig.get('display_hz')
    render=sample['render_p95_ms']
    cadence_verified=fps is not None and hz is not None and hz>=fps and render is not None and render<=.70*1000/fps
    allow_effects=not protect and not memory_bad and sig.get('decoder_verified') is True and sig.get('effects_verified') is True and dimensions_fit and cadence_verified and not legacy['defer_optional_postprocessing']
    # No replay claim without a compatible player checkpoint. Never seek backwards automatically.
    out={'schema':'ape.ott.continuity.advice/1','profile_policy_revision':p['revision'],
         'state':state,'protection_active':protect,'telemetry_fresh':fresh,
         'buffer_target_s':round(target,3),'buffer_max_s':round(cap,3),
         'payload_budget_mib':round(budget,3),'early_warning_s':round(floor,3),
         'estimated_seconds_to_empty':None if horizon is None else round(horizon,3),
         'buffer_slope_s_per_s':None if slope is None else round(slope,3),
         'instantaneous_coverage':round(instantaneous,4),
         'pause_optional_prefetch':protect or memory_bad,
         'defer_optional_effects':not allow_effects,'memory_pressure':memory_bad,
         'foreground_priority':'adapter_controlled_only','max_provider_sessions':1,
         'retry_action':retry,'retry_delay_ms':delay,
         'retain_playable_data':True,'never_seek_back_automatically':True,
         'resume_cursor_required':True,'resume_cursor_verified':sig.get('cursor_verified') is True,
         'presentation_resume_gate':resume_gate(sig),
         'native_source_lock':True,'native_fps':fps,'display_hz':hz,
         'device_fit_verified':bool(dimensions_fit and sig.get('decoder_verified') is True),
         'capability_evidence_required':True,'native_ott_control':False,'advisory_only':True,
         'compute_us':round((perf_counter_ns()-started)/1000,3)}
    return out,{'time':now,'buffer':b,'slope':slope,'good':good,'fresh':fresh}
