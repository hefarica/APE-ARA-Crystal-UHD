"""Frame cadence advisory. No frame generation, device mutation or media traffic."""
import math
def evaluate(policy,obs):
 fps=obs.get('source_fps')
 hz=obs.get('display_hz')
 n=obs.get('schedule_samples',0)
 sched=obs.get('schedule_error_p95_ms')
 pts=obs.get('pts_median_fps')
 frames=obs.get('frames_delta')
 dropped=obs.get('dropped_delta')
 pct=100*dropped/(frames+dropped) if frames is not None and dropped is not None and frames+dropped>0 else None
 known=bool(fps and hz and fps>0 and hz>0)
 ratio=hz/fps if known else None
 multiple=round(ratio) if known else None
 exact=known and multiple>=1 and abs(ratio-multiple)<=policy['integer_multiple_tolerance']
 period=1000/fps if fps and fps>0 else None
 measured_schedule=n>=policy['minimum_schedule_samples'] and sched is not None and pts is not None
 # A noninteger display cadence is not evidence of a network outage.
 if not known:match='UNKNOWN'
 elif exact:match='INTEGER_MULTIPLE'
 elif hz<fps:match='DISPLAY_BELOW_SOURCE_FPS'
 else:match='NONINTEGER_CADENCE'
 pressure=pct is not None and pct>policy['max_decoder_drop_pct']
 irregular=bool(measured_schedule and period and sched>period*policy['max_schedule_error_fraction'])
 return {'schema':'ape.frame-pacing.advice/1','revision':policy['revision'],'source_fps':fps,'observed_display_hz':hz,
 'cadence':match,'refresh_ratio':round(ratio,6) if known else None,'frame_period_ms':period,
 'optional_gpu_budget_ms':period*policy['gpu_budget_fraction_of_frame_period'] if period else None,
 'decoder_drop_pct':pct,'decoder_pressure':pressure,'schedule_irregularity':irregular,
 'schedule_samples':n,'schedule_error_p95_ms':sched if measured_schedule else None,
 'pts_median_fps':pts if measured_schedule else None,'physical_presentation_verified':False,
 'request_seamless_match':bool(known and not exact),'display_resolution_locked':True,
 'force_mode_switch_during_playback':False,'protect_optional_effects':pressure,
 'restart_for_display_mismatch':False,'interpolation':False,'source_locked':True,'no_reencode':True,
 'advisory_only':True,'native_ott_control':False}
