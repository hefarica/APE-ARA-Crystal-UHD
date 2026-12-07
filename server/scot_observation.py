"""SCOT: bounded numeric observation. No media payloads, no filter actuation."""
FIELDS={
 "scot_state":(0,6),"scot_frames":(0,1000),"scot_fps":(0,240),
 "scot_age_ms":(0,120000),"scot_luma_mean":(0,255),"scot_luma_sd":(0,127.5),
 "scot_dark_pct":(0,100),"scot_bright_pct":(0,100),"scot_edge_mean":(0,255),
 "scot_motion_delta":(0,255),"scot_analysis_p95_ms":(0,1000),
 "scot_sample_width":(1,1920),"scot_sample_height":(1,1080)
}
NAMES={0:"none",1:"warming",2:"active",3:"degraded",4:"stalled",5:"dark_or_unavailable",6:"paused_outside_ott"}
def summarize(o):
 state=o.get("scot_state",0)
 age=o.get("scot_age_ms")
 fresh=o.get("sample_age_ms",120000)<=2000
 if type(state) not in (int,float) or state not in NAMES or not fresh:state=0
 frames=o.get("scot_frames",0)
 fps=o.get("scot_fps",0)
 if state in (2,3,5):
  if age is None or age>500:state=4
  elif frames<=0:state=1
  elif (o.get("scot_luma_mean",255)<=16 and o.get("scot_luma_sd",255)<=2) or (o.get("scot_dark_pct",0)>=98 and o.get("scot_luma_sd",255)<=3):state=5
  elif fps>=25 and age<60:state=2
  else:state=3
 measurements={}
 if state in (2,3,5) and frames>0:
  measurements={k:o[k] for k in FIELDS if k in o and k!="scot_state"}
 p95=measurements.get("scot_analysis_p95_ms")
 return {"schema":"ape.scot.observation/1","revision":"3.7.1.1",
  "state":NAMES[state],"scope":"composited_screen_sample","measurements":measurements,
  "received_frame_age_ms":age if fresh and state not in (0,6) else None,
  "analysis_budget_ms":30,"analysis_budget_met":p95<=30 if p95 is not None and frames>=10 else None,
  "pixels_uploaded":False,"quality_inference":"reference_required",
  "filter_actuation":False,"source_fps_verified":False,"protected_surface_access":False,
  "requested_action":"observe_only"}
