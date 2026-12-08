#!/usr/bin/env python3
"""Narrow APE VPS reconciliation. Only a trusted, root-owned Git archive may be supplied."""
import argparse,grp,hashlib,json,os,re,shutil,stat,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from build_manifest import build
DEST=Path("/opt/ape-ott-api");DATA=Path("/var/lib/ape-ott-api");GRAIN=Path("/opt/ape-grain-x/current")
SERVICES=("ape-ott-api","ape-grain-x","nginx")
REPO="hefarica/APE-ARA-Crystal-UHD"
def run(args,timeout=60):
    p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout,text=True,errors="replace")
    return p.returncode,p.stdout.strip()
def digest(p):
    h=hashlib.sha256()
    with Path(p).open("rb") as f:
        for b in iter(lambda:f.read(1048576),b""):h.update(b)
    return h.hexdigest()
def matches(p,expected):
    try:return p.is_file() and not p.is_symlink() and digest(p)==expected
    except OSError:return False
def diffs(entries,base,prefix):
    return [k for k,h in entries.items() if not matches(base/k.removeprefix(prefix),h)]
def atomic_copy(source,target,gid,mode):
    fd,n=tempfile.mkstemp(prefix=".aure-",dir=target.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            with Path(source).open("rb") as a:shutil.copyfileobj(a,f)
            f.flush();os.fsync(f.fileno());os.fchmod(f.fileno(),mode);os.fchown(f.fileno(),0,gid)
        os.replace(n,target)
    finally:
        if os.path.exists(n):os.unlink(n)
def atomic_json(target,obj,gid):
    fd,n=tempfile.mkstemp(prefix=".aure-json-",dir=target.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(obj,f,sort_keys=True,separators=(",",":"));f.write("\n");f.flush();os.fsync(f.fileno());os.fchmod(f.fileno(),0o640);os.fchown(f.fileno(),0,gid)
        os.replace(n,target)
    finally:
        if os.path.exists(n):os.unlink(n)
def readiness(url):
    try:
        with urllib.request.urlopen(url,timeout=4) as r:
            j=json.load(r);return j.get("ready") is True
    except Exception:return False
def active(s):return run(["systemctl","is-active",s],5)[1]
def wait_api():
    for _ in range(12):
        if active("ape-ott-api")=="active" and readiness("https://iptv-ape.duckdns.org/ape/ott/osd-health"):return True
        time.sleep(1)
    return False
def apply_server(bundle,m,changed,gid):
    if not changed:return "NOOP"
    for k in changed:
        if not re.fullmatch(r"server/[A-Za-z0-9_.-]+\.(py|json)",k) or not matches(bundle/k,m["server"][k]):raise RuntimeError("unverified source")
        if (DEST/k.removeprefix("server/")).is_symlink():raise RuntimeError("symlink destination")
    backup=Path(tempfile.mkdtemp(prefix="ape-aure-api-",dir="/root"))
    prior={}
    try:
        for k in changed:
            target=DEST/k.removeprefix("server/");prev=backup/target.name
            if target.exists():
                shutil.copy2(target,prev);s=target.stat();prior[k]=(s.st_gid,stat.S_IMODE(s.st_mode))
            else:prior[k]=None
        for k in changed:
            target=DEST/k.removeprefix("server/");mode=prior[k][1] if prior[k] else (0o750 if target.name=="server.py" else 0o640)
            atomic_copy(bundle/k,target,gid,mode)
        if diffs(m["server"],DEST,"server/"):raise RuntimeError("postcopy hash mismatch")
        if run(["systemctl","restart","ape-ott-api"],20)[0] or not wait_api():raise RuntimeError("API readiness failed")
        return "UPDATED"
    except Exception:
        for k,v in prior.items():
            target=DEST/k.removeprefix("server/")
            if v is None:target.unlink(missing_ok=True)
            else:atomic_copy(backup/target.name,target,v[0],v[1])
        run(["systemctl","restart","ape-ott-api"],20);wait_api();raise
def artifacts(m):
    out={};folder=DATA/"aure-artifacts"
    if folder.is_symlink():raise RuntimeError("artifact directory symlink")
    targets=dict(m["policy"]["packages"])
    candidate=m["policy"].get("integration_candidate")
    if candidate:targets["unified_candidate"]=candidate["target"]
    for k,v in targets.items():
        p=folder/(v["sha256"]+".apk")
        try:out[k]=p.stat().st_size==v["size"] and matches(p,v["sha256"])
        except OSError:out[k]=False
    return out
def grain_deploy(bundle,m):
    with tempfile.TemporaryDirectory(prefix="ape-aure-grain-") as d:
        root=Path(d)/"release";shutil.copytree(bundle/"grain-x",root)
        (root/"COMMIT").write_text(m["commit"]+"\n");(root/"SOURCE_REPO").write_text(REPO+"\n")
        lines=[]
        for p in sorted(root.rglob("*")):
            if p.is_file():lines.append(digest(p)+"  "+p.relative_to(root).as_posix())
        (root/"SHA256SUMS").write_text("\n".join(lines)+"\n")
        rc,_=run(["bash",str(root/"deploy/install.sh"),str(root),m["commit"]],300)
        if rc:raise RuntimeError("GRAIN-X official installer rejected update")
def execute(bundle,commit,apply):
    if os.geteuid()!=0:raise PermissionError("root required")
    bundle=bundle.resolve()
    if not bundle.is_dir() or bundle.stat().st_uid!=0 or DEST.is_symlink() or DATA.is_symlink():raise ValueError("trusted paths")
    gid=grp.getgrnam("ape-ott-api").gr_gid
    m=build(bundle,commit)
    master_ok=run([sys.executable,str(bundle/"grain-x/tools/verify-master.py"),"live",str(DEST/"APE-Fusion-Premium-OTT-API.json")],15)[0]==0
    before=diffs(m["server"],DEST,"server/");gbefore=diffs(m["grain"],GRAIN,"grain-x/")
    result="NOOP";gresult="NOOP";error=None
    atomic_json(DATA/"aure-manifest.json",m,gid)
    if apply and master_ok:
        try:
            result=apply_server(bundle,m,before,gid)
            if gbefore:
                grain_deploy(bundle,m);gresult="UPDATED"
        except Exception as e:error=type(e).__name__
    elif not master_ok:error="PRIVATE_MASTER_MISMATCH"
    after=diffs(m["server"],DEST,"server/");gafter=diffs(m["grain"],GRAIN,"grain-x/")
    a=artifacts(m);sv={s:active(s) for s in SERVICES}
    health={"ape_api":readiness("https://iptv-ape.duckdns.org/ape/ott/osd-health"),"grain":readiness("https://iptv-ape.duckdns.org/ape/ott/grain/health")}
    deps={}
    for key,cmd in {"python":["python3","--version"],"node":["node","--version"],"ffmpeg":["ffmpeg","-version"],"lua":["lua","-v"]}.items():
        try:rc,x=run(cmd,5);deps[key]={"available":rc==0,"version":x.splitlines()[0][:160] if x else None}
        except (OSError,subprocess.TimeoutExpired):deps[key]={"available":False,"version":None}
    converged=not after and not gafter and master_ok and all(a.values()) and all(v=="active" for v in sv.values()) and all(health.values()) and error is None
    r={"schema":"ape.aure.vps.receipt/1","commit":commit,"content_id":m["content_id"],"checked_at_unix":time.time(),"state":"CONVERGED" if converged else "DEGRADED","server_files":{"checked":len(m["server"]),"matching":len(m["server"])-len(after),"drift":after,"changed":before if result=="UPDATED" else [],"action":result},"grain_files":{"checked":len(m["grain"]),"matching":len(m["grain"])-len(gafter),"drift":gafter,"action":gresult},"master_normalized_verified":master_ok,"artifacts":a,"services":sv,"https":health,"dependencies_observed":deps,"error":error,"optical_quality_verified":False,"scope":"APE-managed server and grain files; third-party runtime dependencies observed, not replaced"}
    atomic_json(DATA/"aure-receipt.json",r,gid)
    print(json.dumps(r,sort_keys=True),flush=True)
    return 0 if converged else 2
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("bundle",type=Path);p.add_argument("commit");p.add_argument("--apply",action="store_true");x=p.parse_args();sys.exit(execute(x.bundle,x.commit,x.apply))
