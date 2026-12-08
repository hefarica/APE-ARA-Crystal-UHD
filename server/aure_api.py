"""AURE authenticated monitoring, desired state and immutable APK delivery."""
import hashlib,hmac,json,os,re,stat,threading,time
from pathlib import Path
from aure_core import IDS,plan,policy,inventory,sha
from aure_monitor import Registry,validate,read_json
from aure_identity import Identity,HEX
LOCK=threading.RLock();DOWNLOAD=threading.BoundedSemaphore(1)
def desired(root):
    m=read_json(Path(root)/"aure-manifest.json",{})
    if m.get("schema")!="ape.aure.manifest/1" or m.get("repository")!="hefarica/APE-ARA-Crystal-UHD":raise OSError("manifest unavailable")
    policy(m["policy"]);return m
def receipt(root,m):
    r=read_json(Path(root)/"aure-receipt.json",{})
    if r.get("commit")==m["commit"] and r.get("content_id")==m["content_id"]:
        age=max(0,time.time()-r.get("checked_at_unix",0))
        return dict(r,age_s=round(age,1),fresh=age<=300)
    return {"state":"UNVERIFIED","artifacts":{},"fresh":False}
def enqueue(root):
    try:
        d=Path(root)/"aure-queue";d.mkdir(mode=0o700,exist_ok=True)
        with LOCK:
            try:fd=os.open(d/"pending",os.O_CREAT|os.O_EXCL|os.O_WRONLY|getattr(os,"O_NOFOLLOW",0),0o600)
            except FileExistsError:return "COALESCED"
            with os.fdopen(fd,"w") as f:f.write("reconcile\n");f.flush();os.fsync(f.fileno())
        return "QUEUED"
    except OSError:return "QUEUE_UNAVAILABLE"
class API:
    def __init__(self,root,owner_token,keys_file):
        self.root=Path(root);self.owner=owner_token;self.keys_file=Path(keys_file);self.registry=Registry(root);self.identity=Identity(root)
    def scope(self,h):
        a=h.headers.get("Authorization","")
        if not a.startswith("Bearer "):return None
        t=a[7:]
        if not re.fullmatch("[A-Za-z0-9_-]{32,128}",t):return None
        if self.owner and hmac.compare_digest(t,self.owner):return "owner"
        linked=self.identity.lookup(t)
        if linked:return linked
        keys=read_json(self.keys_file,{})
        if not isinstance(keys,dict):return None
        v=keys.get(sha(t.encode()))
        if isinstance(v,str) and re.fullmatch("[a-f0-9]{32}",v):return v
        return None
    def device_scope(self,h,legacy):
        auth=h.headers.get("Authorization","")
        if legacy and hmac.compare_digest(auth,"Bearer "+legacy):return None
        scope=self.scope(h)
        if scope and scope!="owner" and h.headers.get("X-APE-Device-ID")==scope:return scope
        raise PermissionError("telemetry credential")
    def pair(self,h):
        if h.headers.get("Transfer-Encoding"):return h.reply(400,b"Content-Length required")
        try:
            n=int(h.headers.get("Content-Length","0"))
            if not 0<n<=1024 or h.headers.get("Content-Type","").split(";")[0].strip().lower()!="application/json":return h.reply(400,b"Enrollment request")
            b=h.rfile.read(n);q=json.loads(b)
            if len(b)!=n or not isinstance(q,dict) or set(q)!={"ticket"}:raise ValueError("enrollment")
            return h.json(200,self.identity.pair(q["ticket"]))
        except PermissionError:return h.reply(404,b"Not found")
        except RuntimeError:return h.reply(429,b"Enrollment unavailable")
        except (ValueError,TypeError,KeyError,RecursionError):return h.reply(400,b"Invalid enrollment")
        except OSError:return h.reply(503,b"Enrollment unavailable")
    def snapshot(self,scope):
        m=desired(self.root);r=receipt(self.root,m)
        out=self.registry.snapshot(scope,r);out.update(commit=m["commit"],content_id=m["content_id"])
        return out
    def get(self,h,p):
        if not p or p[0] not in ("aure-manifest","aure-apk","aure-topology"):return False
        scope=self.scope(h)
        if not scope:h.reply(404,b"Not found");return True
        try:
            m=desired(self.root);r=receipt(self.root,m)
            if p==["aure-topology"]:h.json(200,self.snapshot(scope));return True
            if p==["aure-manifest"]:
                h.json(200,{"schema":"ape.aure.status/1","commit":m["commit"],"content_id":m["content_id"],"packages":m["policy"]["packages"],"vps":r});return True
            if len(p)!=2 or p[0]!="aure-apk" or p[1] not in IDS:h.reply(404,b"Not found");return True
            a=m["policy"]["packages"][p[1]]
            if not r.get("artifacts",{}).get(p[1],False):h.reply(503,b"Artifact unavailable");return True
            if not DOWNLOAD.acquire(False):h.reply(503,b"Busy");return True
            try:
                fd=os.open(self.root/"aure-artifacts"/(a["sha256"]+".apk"),os.O_RDONLY|getattr(os,"O_NOFOLLOW",0))
                with os.fdopen(fd,"rb") as f:
                    s=os.fstat(f.fileno());digest=hashlib.sha256()
                    if not stat.S_ISREG(s.st_mode) or s.st_size!=a["size"]:h.reply(503,b"Artifact unavailable");return True
                    for b in iter(lambda:f.read(1048576),b""):digest.update(b)
                    if digest.hexdigest()!=a["sha256"]:h.reply(503,b"Artifact integrity");return True
                    f.seek(0);h.send_response(200);h.send_header("Content-Type","application/vnd.android.package-archive");h.send_header("Content-Length",str(s.st_size));h.send_header("Cache-Control","no-store, private");h.send_header("Connection","close");h.end_headers()
                    for b in iter(lambda:f.read(262144),b""):h.wfile.write(b)
            finally:DOWNLOAD.release()
        except (BrokenPipeError,ConnectionResetError,TimeoutError):h.close_connection=True
        except (OSError,ValueError,KeyError,TypeError):h.reply(503,b"AURE unavailable")
        return True
    def post(self,h,route):
        scope=self.scope(h)
        if not scope:return h.reply(404,b"Not found")
        if h.headers.get("Transfer-Encoding"):return h.reply(400,b"Content-Length required")
        try:n=int(h.headers.get("Content-Length",""))
        except ValueError:return h.reply(411,b"Content-Length required")
        if not 0<n<=16384:return h.reply(413,b"Inventory size limit")
        if h.headers.get("Content-Type","").split(";")[0].strip().lower()!="application/json":return h.reply(415,b"Expected JSON")
        try:
            b=h.rfile.read(n)
            if len(b)!=n:return h.reply(400,b"Incomplete inventory")
            q=json.loads(b);m=desired(self.root);r=receipt(self.root,m)
            inv=validate(q)["inventory"] if route=="aure-heartbeat" else inventory(q)
            if scope!="owner" and scope!=inv["device_id"]:return h.reply(403,b"Device scope")
            out=plan(m,inv,r.get("artifacts",{}));out["vps"]=r
            if route=="aure-heartbeat":
                # Monitoring does not continuously enqueue privileged deploys.
                self.registry.beat(q,scope,out["packages"])
                return h.json(200,{"schema":"ape.aure.heartbeat.receipt/1","seq":q["seq"],"device_id":q["device_id"],"topology":self.snapshot(scope)})
            out["workflow_request"]="NOOP" if r.get("state")=="CONVERGED" and all(x["action"] in ("NOOP","NOOP_LOCAL_ADB","OPT_IN_PREVIEW","BLOCKED_SDK","BLOCKED_ABI","EMBEDDED","LEGACY_REDUNDANT","SUPERSEDED_BY_UNIFIED") for x in out["packages"]) else enqueue(self.root)
            return h.json(200,out)
        except PermissionError:return h.reply(403,b"Device scope")
        except (ValueError,TypeError,KeyError,RecursionError,OverflowError):return h.reply(400,b"Invalid inventory")
        except (OSError,TimeoutError):return h.reply(503,b"AURE unavailable")
    def legacy(self,kind):
        self.registry.legacy_event(kind)
        if self.owner:enqueue(self.root)
