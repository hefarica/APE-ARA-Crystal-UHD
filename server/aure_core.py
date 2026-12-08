"""APE AURE: validated desired state and observed inventory."""
import hashlib,json,re
from pathlib import Path
IDS={"unified":"com.ape.crystalagent","osd":"com.ape.liveosd","omega":"com.ape.rendererlab","aure":"com.ape.aure"}
ABIS={"armeabi-v7a","arm64-v8a","x86","x86_64","armeabi","riscv64"}
PLAYERS={"ott","vlc","mpv","kodi","tivimate"}
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(p):
    h=hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda:f.read(1048576),b""):h.update(b)
    return h.hexdigest()
def issha(x):return isinstance(x,str) and bool(re.fullmatch("[0-9a-f]{64}",x))
def integer(v,a,b):return type(v) is int and a<=v<=b
def local_adb_target(p):
    """A pinned local ADB build is recognition-only; never a server artifact."""
    entry=p.get("local_adb_candidate")
    if entry is None:return None
    if not isinstance(entry,dict) or set(entry)!={"target","rollout","evidence_commit"} or entry["rollout"]!="match_exact_installed_no_delivery" or not isinstance(entry["evidence_commit"],str) or not re.fullmatch("[a-f0-9]{40}",entry["evidence_commit"]):raise ValueError("local adb binding")
    t=entry["target"];stable=p["packages"]["unified"]
    required={"package","version_code","version_name","sha256","size","signer_sha256","min_sdk","abis","channel","publication"}
    if not isinstance(t,dict) or set(t)!=required:raise ValueError("local adb fields")
    if t["package"]!=IDS["unified"] or t["signer_sha256"]!=stable["signer_sha256"] or t["channel"]!="preview" or t["publication"]!="local_adb_only":raise ValueError("local adb distribution")
    if not integer(t["version_code"],stable["version_code"]+1,2100000000) or not issha(t["sha256"]) or not integer(t["size"],1,104857600) or not integer(t["min_sdk"],21,100):raise ValueError("local adb artifact")
    if not isinstance(t["version_name"],str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}",t["version_name"]):raise ValueError("local adb version")
    if not isinstance(t["abis"],list) or not t["abis"] or not all(isinstance(v,str) and v in ABIS for v in t["abis"]):raise ValueError("local adb abi")
    prior=p.get("integration_candidate")
    if prior and t["version_code"]<=prior["target"]["version_code"]:raise ValueError("local adb candidate version")
    return t
def policy(p):
    if p["schema"]!="ape.aure.policy/1" or set(p["packages"])!=set(IDS):raise ValueError("policy")
    targets=dict(p["packages"])
    candidate=p.get("integration_candidate")
    if candidate is not None:
        if not isinstance(candidate,dict) or set(candidate)!={"target","components","rollout"} or candidate["components"]!=["ara","scot","omega","aure"] or candidate["rollout"]!="recognize_exact_installed_only":raise ValueError("candidate binding")
        c=candidate["target"]
        if not isinstance(c,dict) or c.get("channel")!="preview" or not integer(c.get("version_code"),p["packages"]["unified"]["version_code"]+1,2100000000):raise ValueError("candidate version")
        targets["unified_candidate"]=c
    for k,t in targets.items():
        if t["package"]!=IDS["unified" if k=="unified_candidate" else k] or not issha(t["sha256"]) or not issha(t["signer_sha256"]) or not integer(t["version_code"],1,2100000000) or not integer(t["min_sdk"],21,100) or not integer(t["size"],1,104857600) or not isinstance(t["abis"],list) or not set(t["abis"])<=ABIS or t["publication"]!="pinned" or t["channel"] not in ("stable","preview"):raise ValueError("artifact")
    if "integration" in p:
        i=p["integration"]
        if not isinstance(i,dict) or i.get("package")!=IDS["unified"] or i.get("components")!=["ara","scot","omega","aure"] or i.get("version_code")!=p["packages"]["unified"]["version_code"] or i.get("sha256")!=p["packages"]["unified"]["sha256"]:raise ValueError("integration binding")
    local_adb_target(p)
    return p
def inventory(q):
    if not isinstance(q,dict) or set(q)!={"schema","device_id","sdk","abis","players","packages","include_preview"} or q["schema"]!="ape.aure.inventory/1":raise ValueError("schema")
    if not isinstance(q["device_id"],str) or not re.fullmatch("[a-f0-9]{32}",q["device_id"]) or not integer(q["sdk"],21,100) or type(q["include_preview"]) is not bool:raise ValueError("device")
    if not isinstance(q["abis"],list) or len(q["abis"])>8 or not set(q["abis"])<=ABIS:raise ValueError("abis")
    if not isinstance(q["players"],list) or len(q["players"])>10 or not set(q["players"])<=PLAYERS:raise ValueError("players")
    if not isinstance(q["packages"],dict) or set(q["packages"])!=set(IDS):raise ValueError("packages")
    for v in q["packages"].values():
        if not isinstance(v,dict) or v.get("state") not in ("missing","unknown","installed"):raise ValueError("state")
        if v["state"]!="installed":
            if set(v)!={"state"}:raise ValueError("fields")
        elif set(v)!={"state","version_code","sha256","signer_sha256","splits"} or not integer(v["version_code"],1,2100000000) or not integer(v["splits"],0,100) or (v["sha256"] is not None and not issha(v["sha256"])) or (v["signer_sha256"] is not None and not issha(v["signer_sha256"])):raise ValueError("installed fields")
    return q
def decide(t,a,sdk,abis,preview):
    if sdk<t["min_sdk"]:return "BLOCKED_SDK"
    if t["abis"] and not set(abis)&set(t["abis"]):return "BLOCKED_ABI"
    if a["state"]=="unknown":return "UNKNOWN"
    if a["state"]=="installed":
        if a["signer_sha256"]!=t["signer_sha256"]:return "BLOCKED_SIGNER" if a["signer_sha256"] else "UNKNOWN_SIGNER"
        if a["version_code"]>t["version_code"]:return "BLOCKED_NEWER"
        if a["splits"]:return "BLOCKED_SPLITS"
        if a["sha256"] is None:return "UNKNOWN_HASH"
        if a["version_code"]==t["version_code"] and a["sha256"]==t["sha256"]:return "NOOP"
    if t["channel"]=="preview" and not preview:return "OPT_IN_PREVIEW"
    if a["state"]=="missing":return "INSTALL"
    return "UPDATE" if a["version_code"]<t["version_code"] else "REPAIR"
def plan(m,q,available):
    inventory(q);p=policy(m["policy"]);rows=[]
    i=p.get("integration");u=q["packages"]["unified"];targets=dict(p["packages"]);selected_candidate=False
    candidate=p.get("integration_candidate")
    if candidate and available.get("unified_candidate",False) and decide(candidate["target"],u,q["sdk"],q["abis"],True)=="NOOP":
        targets["unified"]=candidate["target"];i=candidate;selected_candidate=True
    integrated=bool(i and decide(targets["unified"],u,q["sdk"],q["abis"],True)=="NOOP")
    local=local_adb_target(p)
    local_match=bool(not integrated and local is not None and decide(local,u,q["sdk"],q["abis"],True)=="NOOP")
    if local_match:
        # Exact device-reported installed identity only. Do not mark the APK
        # as server-artifact verified, redistribute it, or retire legacy SCOT.
        targets["unified"]=local
        i=None
    for k,t in targets.items():
        a=q["packages"][k];action=decide(t,a,q["sdk"],q["abis"],q["include_preview"])
        if i and k!="unified":
            action=("LEGACY_REDUNDANT" if a["state"]=="installed" else "EMBEDDED") if integrated else ("NOOP" if action=="NOOP" else "SUPERSEDED_BY_UNIFIED")
        if k=="unified" and local_match:action="NOOP_LOCAL_ADB"
        if action in ("INSTALL","UPDATE","REPAIR") and not available.get(k,False):action="BLOCKED_ARTIFACT"
        rows.append({"id":k,"desired":t,"observed":a,"action":action})
    adapters=[{"id":k,"mode":"explicit_external_candidate" if k=="ott" else "native_or_supported_adapter","actuation_verified":False} for k in q["players"]] or [{"id":"generic","mode":"native_only","actuation_verified":False}]
    return {"schema":"ape.aure.plan/1","integrated_apk_verified":integrated,"integrated_candidate_selected":selected_candidate,"local_adb_exact_match":local_match,"local_adb_is_device_report_not_vps_artifact_attestation":True,"commit":m["commit"],"content_id":m["content_id"],"packages":rows,"adapters":adapters,"goal":p["goal"],"requires_android_consent":True,"no_downgrade":True,"device_report_is_not_attestation":True}
