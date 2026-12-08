"""AURE connection registry. Numeric telemetry; no stream data or private app interception."""
import json,math,os,re,secrets,threading,time
from pathlib import Path
from collections import OrderedDict
from aure_core import inventory,canonical,sha
LOCK=threading.RLock()
DEVICE_TTL=20;OFFLINE_TTL=90;MAX_DEVICES=64
NUM={"ram_mib":(0,262144),"thermal":(-1,6),"display_width":(0,16384),"display_height":(0,16384),"display_hz":(0,240),"rtt_ms":(0,120000),"uptime_ms":(0,2**53-1)}
def clean_label(s):
    if not isinstance(s,str) or not 1<=len(s)<=64 or any(ord(c)<32 for c in s):raise ValueError("label")
    return s
def validate(q):
    if not isinstance(q,dict) or set(q)!={"schema","device_id","session","seq","manufacturer","model","inventory","metrics"} or q["schema"]!="ape.aure.heartbeat/1":raise ValueError("heartbeat schema")
    for k in ("device_id","session"):
        if not isinstance(q[k],str) or not re.fullmatch("[a-f0-9]{32}",q[k]):raise ValueError("identity")
    if type(q["seq"]) is not int or not 1<=q["seq"]<=2**53-1:raise ValueError("sequence")
    clean_label(q["manufacturer"]);clean_label(q["model"])
    i=q["inventory"];inventory(i)
    if i["device_id"]!=q["device_id"]:raise ValueError("device binding")
    m=q["metrics"]
    if not isinstance(m,dict) or set(m)!=set(NUM)|{"network","validated","monitor_mode"}:raise ValueError("metrics")
    for k,(lo,hi) in NUM.items():
        v=m[k]
        if v is not None and (type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi):raise ValueError(k)
    if m["network"] not in ("wifi","ethernet","cellular","vpn","other","none","unknown") or type(m["validated"]) is not bool or m["monitor_mode"] not in ("foreground","background_service"):raise ValueError("network")
    return q
def read_json(path,default):
    try:
        if path.stat().st_size>2097152:return default
        return json.loads(path.read_bytes())
    except (OSError,ValueError,TypeError):return default
def atomic(path,obj):
    tmp=path.with_name("."+path.name+"-"+secrets.token_hex(6))
    try:
        with tmp.open("xb") as f:f.write(canonical(obj)+b"\n");f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)
class Registry:
    def __init__(self,root,clock=time.time):
        self.root=Path(root);self.clock=clock;self.path=self.root/"aure-devices.json"
        data=read_json(self.path,{})
        self.devices=OrderedDict()
        if isinstance(data,dict):
            for k,v in list(data.items())[-MAX_DEVICES:]:
                if isinstance(k,str) and re.fullmatch("[0-9a-f]{32}",k) and isinstance(v,dict) and isinstance(v.get("seen"),(int,float)):self.devices[k]=v
        self.sessions=OrderedDict();self.last_write=0;self.legacy={"backup":0,"restore":0,"config":0}
    def beat(self,q,scope,plan_rows):
        validate(q);did=q["device_id"];now=self.clock()
        if scope!="owner" and scope!=did:raise PermissionError("device scope")
        with LOCK:
            old=self.devices.get(did)
            if old and old.get("session")==q["session"] and q["seq"]<=old.get("seq",0):raise ValueError("stale heartbeat")
            if old and old.get("session")!=q["session"] and now-old["seen"]<DEVICE_TTL and q["metrics"]["uptime_ms"] is not None and old.get("metrics",{}).get("uptime_ms") is not None and q["metrics"]["uptime_ms"]<old["metrics"]["uptime_ms"]-30000:
                # A reboot is valid; do not infer a device from uptime alone.
                pass
            row={"device_id":did,"session":q["session"],"seq":q["seq"],"manufacturer":q["manufacturer"],"model":q["model"],"seen":now,"sdk":q["inventory"]["sdk"],"abis":q["inventory"]["abis"],"players":q["inventory"]["players"],"metrics":q["metrics"],"packages":plan_rows,"report_source":"authenticated_device_report"}
            self.devices[did]=row;self.devices.move_to_end(did)
            while len(self.devices)>MAX_DEVICES:self.devices.popitem(last=False)
            if not old or now-self.last_write>=10:
                atomic(self.path,self.devices);self.last_write=now
    def record(self,kind,sid,result,obs,device_id=None,scot_session=None):
        if kind not in ("ara","omega","runtime"):return
        with LOCK:
            now=self.clock();tag=sha((kind+":"+sid).encode())[:16];k=kind+":"+tag
            row={"kind":kind,"session_ref":tag,"seen":now,"fixture":bool(result.get("fixture",False)),"action":result.get("action",""),"device_binding":"installation_credential" if device_id else "unverified","device_id":device_id}
            if kind=="ara":
                e=result.get("effective_policy",{});row.update(scot_state=e.get("scot_observation",{}).get("state","unknown"),playing=obs.get("playing"),profile=result.get("profile_id",None),ack=result.get("seq"),applied_verified=False)
            if kind=="omega":row.update(profile=result.get("profile"),applied_verified=result.get("previous_ack_accepted") is True,draws=obs.get("effect_draws"),dropped=obs.get("dropped"))
            self.sessions[k]=row;self.sessions.move_to_end(k)
            if kind=="ara" and device_id and scot_session:
                stag=sha(("scot:"+scot_session).encode())[:16]
                self.sessions["scot:"+stag]={"kind":"scot","session_ref":stag,"seen":now,"device_id":device_id,"device_binding":"installation_credential","ara_session_ref":tag,"fixture":False,"scot_state":obs.get("scot_state"),"scot_age_ms":obs.get("scot_age_ms"),"frames":obs.get("scot_frames"),"fps":obs.get("scot_fps"),"applied_verified":False}
                self.sessions.move_to_end("scot:"+stag)
            for k in list(self.sessions):
                if now-self.sessions[k]["seen"]>180:self.sessions.pop(k,None)
            while len(self.sessions)>128:self.sessions.popitem(last=False)
    def legacy_event(self,kind):
        if kind in self.legacy:
            with LOCK:self.legacy[kind]+=1
    def snapshot(self,scope,service_receipt):
        with LOCK:
            now=self.clock();rows=[]
            for k,v in self.devices.items():
                if scope!="owner" and scope!=k:continue
                age=max(0,now-v["seen"])
                row={a:b for a,b in v.items() if a!="session"}
                row.update(age_s=round(age,1),state="ONLINE" if age<=DEVICE_TTL else "STALE" if age<=OFFLINE_TTL else "OFFLINE")
                row["bound_sessions"]=[dict(v,age_s=round(max(0,now-v["seen"]),1),state="ONLINE" if now-v["seen"]<=15 else "STALE" if now-v["seen"]<=90 else "OFFLINE") for v in self.sessions.values() if v.get("device_id")==k and now-v["seen"]<=180]
                rows.append(row)
            rows.sort(key=lambda x:(x["state"]!="ONLINE",-x["seen"]))
            sessions=[]
            # Legacy tokens do not identify a specific device; never link by IP or infer a binding.
            if scope=="owner":
                for v in self.sessions.values():
                    age=max(0,now-v["seen"])
                    if age<=180 and not v.get("device_id"):sessions.append(dict(v,age_s=round(age,1),state="ONLINE" if age<=15 else "STALE" if age<=90 else "OFFLINE"))
            return {"schema":"ape.aure.topology/1","generated_at_unix":now,"devices":rows,"counts":{"online":sum(x["state"]=="ONLINE" for x in rows),"stale":sum(x["state"]=="STALE" for x in rows),"offline":sum(x["state"]=="OFFLINE" for x in rows)},"unbound_sessions":sessions,"legacy_requests":dict(self.legacy) if scope=="owner" else {},"services":service_receipt,"heartbeat_ttl_s":DEVICE_TTL,"exact_ott_actuation_verified":False,"scope":scope if scope=="owner" else "device"}
