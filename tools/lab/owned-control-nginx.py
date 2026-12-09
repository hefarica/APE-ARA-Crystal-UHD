#!/usr/bin/env python3
"""APE owned clip: two fixed HTTPS objects, scoped expiring nginx secure_link grants.
Root maintenance only; no API, provider, APK, public upload or external proxy changes.
"""
import argparse, base64, grp, hashlib, http.client, json, os, pathlib, re, secrets, shutil, socket, ssl, stat, subprocess, tempfile, time

HOST="iptv-ape.duckdns.org"
PREFIX="/ape/ott/owned-lab-control"
ROOT=pathlib.Path("/var/lib/ape-owned-lab-control")
CLIP=ROOT/"marker.mp4"
INDEX=ROOT/"control.otv"
META=ROOT/"grant.json"
BACKUP=ROOT/"vhost.before"
STAGE=ROOT/"staging"
VHOST=pathlib.Path("/etc/nginx/sites-enabled/default")
SNIPPET=pathlib.Path("/etc/nginx/snippets/ape-owned-lab-control.conf")
ANCHOR=b"    include snippets/ape-ott-api.conf;\n"
INCLUDE=b"    include snippets/ape-owned-lab-control.conf;\n"
CERT=pathlib.Path("/etc/letsencrypt/live")/HOST
EXPECTED_SHA="08bb98d6844d4a2a809e85d6593b19d7eba8a805d70f91c0fd73aa75e2508c7e"
EXPECTED_BYTES=67208282
TTL=900
OBJECTS=("control.otv","marker.mp4")
class Gate(Exception):pass
def require(ok,code):
    if not ok:raise Gate(code)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def run(args,code):
    q=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20)
    require(q.returncode==0,code)
    return q.stdout
def atomic(path,data,mode=0o600,uid=0,gid=0):
    fd,tmp=tempfile.mkstemp(prefix=".ape-owned-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchmod(f.fileno(),mode);os.fchown(f.fileno(),uid,gid);f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def save(p,q,mode=0o600,gid=0):atomic(p,(json.dumps(q,sort_keys=True,indent=2)+"\n").encode(),mode,gid=gid)
def safe_root():
    require(ROOT.is_dir() and not ROOT.is_symlink() and ROOT.stat().st_uid==0,"ROOT_UNTRUSTED")
def clip_ok():
    safe_root()
    require(CLIP.is_file() and not CLIP.is_symlink() and CLIP.stat().st_uid==0,"CLIP_MISSING_OR_UNTRUSTED")
    require(CLIP.stat().st_size==EXPECTED_BYTES and sha(CLIP)==EXPECTED_SHA,"CLIP_INTEGRITY")
    os.chown(CLIP,0,grp.getgrnam("www-data").gr_gid);os.chmod(CLIP,0o640)
def prepare(expected):
    require(os.geteuid()==0,"ROOT_REQUIRED")
    require(not os.path.lexists(ROOT) and not os.path.lexists(SNIPPET),"EXISTING_LAB_STATE")
    require(VHOST.is_file() and not VHOST.is_symlink() and VHOST.stat().st_uid==0,"VHOST_UNTRUSTED")
    data=VHOST.read_bytes()
    require(re.fullmatch(r"[a-f0-9]{64}",expected or "") and hashlib.sha256(data).hexdigest()==expected,"VHOST_DRIFT")
    require(data.count(ANCHOR)==1 and INCLUDE not in data and PREFIX.encode() not in data,"VHOST_ANCHOR")
    require((CERT/"fullchain.pem").is_file() and (CERT/"privkey.pem").is_file(),"CERT_MISSING")
    v=subprocess.run(["nginx","-V"],capture_output=True,text=True,timeout=10)
    require("--with-http_secure_link_module" in v.stderr,"SECURE_LINK_UNAVAILABLE")
    require(shutil.disk_usage(ROOT.parent).free>EXPECTED_BYTES*3,"DISK_BUDGET")
    run(["nginx","-t"],"BASE_CONFIG_INVALID")
    ROOT.mkdir(mode=0o750);os.chown(ROOT,0,grp.getgrnam("www-data").gr_gid)
    atomic(BACKUP,data)
    s=VHOST.stat()
    save(ROOT/"baseline.json",dict(sha256=expected,mode=stat.S_IMODE(s.st_mode),uid=s.st_uid,gid=s.st_gid))
    print(json.dumps({"prepared":True,"baseline_sha256":expected,"clip_uploaded":False}))
def grant(expires):
    return {"expires":int(expires),"secret":secrets.token_hex(32)}
def path_for(g,obj):
    require(obj in OBJECTS,"OBJECT_UNKNOWN")
    # Standard nginx secure_link digest, bound to exactly one fixed object and expiration.
    sig=base64.urlsafe_b64encode(hashlib.md5(f'{g["expires"]}|{obj}|{g["secret"]}'.encode()).digest()).decode().rstrip("=")
    return f'{PREFIX}/{g["expires"]}/{sig}/{obj}'
def validate_grant(g):
    require(type(g.get("expires")) is int and re.fullmatch(r"[a-f0-9]{64}",g.get("secret","")),"GRANT_INVALID")
def deny():
    return f"""location = {PREFIX} {{
    access_log off; error_log /dev/null crit;
    return 404;
}}
location ^~ {PREFIX}/ {{
    access_log off; error_log /dev/null crit;
    return 404;
}}
"""
def locations(grants):
    text=deny()
    for g in grants:
        validate_grant(g)
        for obj in OBJECTS:
            path=path_for(g,obj);sig=path.split("/")[-2];ctype="application/json" if obj=="control.otv" else "video/mp4"
            text+=f"""location = {path} {{
    access_log off;
    error_log /dev/null crit;
    secure_link "{sig},{g["expires"]}";
    secure_link_md5 "$secure_link_expires|{obj}|{g["secret"]}";
    if ($secure_link = "") {{ return 404; }}
    if ($secure_link = "0") {{ return 410; }}
    if ($request_uri != "{path}") {{ return 404; }}
    limit_except GET {{ deny all; }}
    alias {ROOT/obj};
    autoindex off;
    disable_symlinks on from={ROOT};
    types {{ }}
    default_type {ctype};
    max_ranges 1;
    add_header Cache-Control "private, no-store, max-age=0" always;
    add_header Referrer-Policy "no-referrer" always;
    add_header X-Content-Type-Options "nosniff" always;
}}
"""
    return text.encode()
def index_for(g):
    d=[{"name":"APE Control 04 - 720p30","category":"APE CONTROL TEMPORAL","info":{"duration":60,"ttl":g["expires"]},"video":"https://"+HOST+path_for(g,"marker.mp4")}]
    save(INDEX,d,0o640,grp.getgrnam("www-data").gr_gid)
def request(path,port=443,ip="127.0.0.1",method="GET",headers=None,mode="small",tls=True):
    require(path.startswith("/") and "\r" not in path and "\n" not in path,"BAD_REQUEST_PATH")
    c=http.client.HTTPSConnection(HOST,port,timeout=8,context=ssl.create_default_context()) if tls else http.client.HTTPConnection(HOST,port,timeout=8)
    c._create_connection=lambda addr,timeout,source_address=None:socket.create_connection((ip,port),timeout,source_address)
    try:
        c.request(method,path,headers=headers or {})
        r=c.getresponse()
        result={"status":r.status,"type":r.getheader("Content-Type"),"length":r.getheader("Content-Length"),"range":r.getheader("Content-Range"),"cache":r.getheader("Cache-Control")}
        if mode=="hash" and r.status==200:
            h=hashlib.sha256();n=0
            for chunk in iter(lambda:r.read(262144),b""):
                n+=len(chunk);require(n<=EXPECTED_BYTES,"VIDEO_TOO_LARGE");h.update(chunk)
            result.update(sha256=h.hexdigest(),bytes=n)
        else:
            data=r.read(16385)
            require(len(data)<=16384,"UNEXPECTED_BODY")
            result["body"]=data
        return result
    finally:c.close()
def probe(g,port=443,expired=None,full=True):
    a,b=(path_for(g,x) for x in OBJECTS)
    results={}
    def ck(name,condition):require(condition,"PROBE_"+name.upper());results[name]=True
    x=request(a,port)
    ck("index_200",x["status"]==200 and (x["type"] or "").startswith("application/json"))
    d=json.loads(x["body"]);ck("index_one_exact_object",len(d)==1 and d[0]["video"]=="https://"+HOST+b and d[0]["name"]=="APE Control 04 - 720p30")
    ck("index_no_store","no-store" in (x["cache"] or ""))
    x=request(b,port,method="HEAD")
    ck("mp4_head",x["status"]==200 and x["type"]=="video/mp4" and x["length"]==str(EXPECTED_BYTES))
    x=request(b,port,headers={"Range":"bytes=0-4095"})
    with CLIP.open("rb") as f:head=f.read(4096)
    ck("range_206",x["status"]==206 and x["range"]==f"bytes 0-4095/{EXPECTED_BYTES}" and x["body"]==head and x["length"]=="4096")
    ck("range_invalid_416",request(b,port,headers={"Range":f"bytes={EXPECTED_BYTES}-"})["status"]==416)
    ck("video_no_store","no-store" in (x["cache"] or ""))
    if full:
        x=request(b,port,mode="hash");ck("full_sha256",x["status"]==200 and x["bytes"]==EXPECTED_BYTES and x["sha256"]==EXPECTED_SHA)
    ck("unsigned_index_denied",request(PREFIX+"/control.otv",port)["status"]==404)
    ck("unsigned_video_denied",request(PREFIX+"/marker.mp4",port)["status"]==404)
    ck("directory_denied",request(PREFIX+"/",port)["status"]==404)
    ck("cross_object_denied",request(a.rsplit("/",1)[0]+"/marker.mp4",port)["status"]==404)
    ck("wrong_signature_denied",request(b.rsplit("/",2)[0]+"/"+"A"*22+"/marker.mp4",port)["status"]==404)
    ck("query_denied",request(b+"?extra=1",port)["status"]==404)
    ck("post_denied",request(a,port,method="POST")["status"] in (403,405))
    ck("unknown_object_denied",request(a.rsplit("/",1)[0]+"/other.mp4",port)["status"]==404)
    if expired:ck("expired_410",request(path_for(expired,"marker.mp4"),port)["status"]==410 and request(path_for(expired,"control.otv"),port)["status"]==410)
    return results
def stage():
    clip_ok()
    require(not STAGE.exists() and not (ROOT/"staging-receipt.json").exists(),"EXISTING_STAGING")
    STAGE.mkdir(mode=0o700)
    g=grant(time.time()+180);expired=grant(time.time()-10)
    index_for(g)
    snippet=STAGE/"routes.conf";atomic(snippet,locations([g,expired]))
    with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
    conf=STAGE/"nginx.conf"
    config=f"""user www-data;
worker_processes 1;
error_log /dev/null crit;
pid {STAGE/'nginx.pid'};
events {{ worker_connections 32; }}
http {{
    access_log off;
    sendfile on;
    server {{
        listen 127.0.0.1:{port} ssl;
        server_name {HOST};
        ssl_certificate {CERT/'fullchain.pem'};
        ssl_certificate_key {CERT/'privkey.pem'};
        ssl_protocols TLSv1.2 TLSv1.3;
        include {snippet};
        location / {{ return 404; }}
    }}
}}
""".encode()
    atomic(conf,config)
    cmd=["nginx","-p",str(STAGE)+"/","-c",str(conf)]
    started=False
    try:
        run(cmd+["-t"],"STAGING_CONFIG_INVALID")
        run(cmd,"STAGING_START_FAILED");started=True
        checks=probe(g,port,expired=expired)
        atomic(snippet,deny().encode())
        run(cmd+["-t"],"STAGING_REVOKE_CONFIG_INVALID");run(cmd+["-s","reload"],"STAGING_REVOKE_RELOAD")
        for _ in range(20):
            time.sleep(.2)
            if request(path_for(g,"control.otv"),port)["status"]==404 and request(path_for(g,"marker.mp4"),port)["status"]==404:break
        else:raise Gate("STAGING_REVOKE_FAILED")
        checks["revoked_both_404"]=True
    finally:
        if started:
            run(cmd+["-s","quit"],"STAGING_STOP_FAILED")
            for _ in range(25):
                with socket.socket() as sock:
                    sock.settimeout(.2)
                    if sock.connect_ex(("127.0.0.1",port))!=0:break
                time.sleep(.2)
            else:raise Gate("STAGING_LISTENER_REMAINS")
    checks["staging_listener_closed"]=True
    save(ROOT/"staging-receipt.json",{"schema":"ape.owned.lab.staging/1","checks":checks,"clip_sha256":EXPECTED_SHA,"bytes":EXPECTED_BYTES,"tls_verified":True})
    # Staging secrets are expired/revoked, delete exact staging tree after stopping.
    shutil.rmtree(STAGE)
    INDEX.unlink(missing_ok=True)
    print(json.dumps({"staging":"PASS","checks":checks},sort_keys=True))
def restore_vhost():
    b=json.loads((ROOT/"baseline.json").read_bytes());raw=VHOST.read_bytes();original=BACKUP.read_bytes()
    require(hashlib.sha256(original).hexdigest()==b["sha256"],"BACKUP_DRIFT")
    if INCLUDE in raw:
        require(raw.count(INCLUDE)==1,"INCLUDE_AMBIGUOUS")
        # Remove only our line; preserve any concurrent unrelated change.
        atomic(VHOST,raw.replace(INCLUDE,b"",1),stat.S_IMODE(VHOST.stat().st_mode),VHOST.stat().st_uid,VHOST.stat().st_gid)
    run(["nginx","-t"],"REVOKE_CONFIG_INVALID")
    run(["systemctl","reload","nginx"],"REVOKE_RELOAD_FAILED")
    if SNIPPET.exists():SNIPPET.unlink()
    return hashlib.sha256(VHOST.read_bytes()).hexdigest()==b["sha256"]
def activate():
    clip_ok()
    r=json.loads((ROOT/"staging-receipt.json").read_bytes());require(r["clip_sha256"]==EXPECTED_SHA and all(r["checks"].values()),"STAGING_NOT_APPROVED")
    original=BACKUP.read_bytes();require(VHOST.read_bytes()==original and not os.path.lexists(SNIPPET) and not META.exists(),"PRODUCTION_DRIFT")
    g=grant(time.time()+TTL);save(META,g);index_for(g)
    atomic(SNIPPET,locations([g]))
    b=json.loads((ROOT/"baseline.json").read_bytes())
    try:
        atomic(VHOST,original.replace(ANCHOR,ANCHOR+INCLUDE,1),b["mode"],b["uid"],b["gid"])
        run(["nginx","-t"],"PRODUCTION_CONFIG_INVALID")
        run(["systemctl","reload","nginx"],"PRODUCTION_RELOAD_FAILED")
        # Wait for the new worker generation, without exposing the link.
        for _ in range(20):
            time.sleep(.25)
            if request(path_for(g,"control.otv"))["status"]==200:break
        else:raise Gate("PRODUCTION_ROUTE_UNAVAILABLE")
        checks=probe(g)
        checks["http_plain_denied"]=request(path_for(g,"control.otv"),80,tls=False)["status"]==404 and request(path_for(g,"marker.mp4"),80,tls=False)["status"]==404
        require(checks["http_plain_denied"],"PLAINTEXT_NOT_DENIED")
        for route,key in (("/ape/ott/osd-health","ready"),("/ape/ott/grain/health","ready")):
            x=request(route);require(x["status"]==200 and json.loads(x["body"]).get(key) is True,"EXISTING_HEALTH_CHANGED")
        checks["existing_health_preserved"]=True
        save(ROOT/"production-receipt.json",{"schema":"ape.owned.lab.https/1","checks":checks,"clip_sha256":EXPECTED_SHA,"bytes":EXPECTED_BYTES,"expires_unix":g["expires"],"tls_verified":True})
        print(json.dumps({"production_https":"PASS","checks":checks,"ttl_s":TTL},sort_keys=True))
    except Exception:
        restore_vhost();META.unlink(missing_ok=True);INDEX.unlink(missing_ok=True)
        raise
def get_grant():
    safe_root();g=json.loads(META.read_bytes());validate_grant(g);require(g["expires"]>time.time(),"GRANT_EXPIRED");return g
def verify():
    g=get_grant()
    print(json.dumps({"remaining_s":int(g["expires"]-time.time()),"checks":probe(g,full=False)},sort_keys=True))
def revoke():
    safe_root()
    g=json.loads(META.read_bytes()) if META.exists() else None
    if g:validate_grant(g)
    exact=restore_vhost()
    if g:
        for _ in range(25):
            time.sleep(.2)
            if request(path_for(g,"control.otv"))["status"]==404 and request(path_for(g,"marker.mp4"))["status"]==404:break
        else:raise Gate("PRODUCTION_REVOKE_NOT_VERIFIED")
    for route in ("/ape/ott/osd-health","/ape/ott/grain/health"):
        x=request(route);require(x["status"]==200 and json.loads(x["body"]).get("ready") is True,"HEALTH_AFTER_REVOKE")
    # No active or public test files remain. Preserve only redacted receipts outside this function if needed.
    for p in (CLIP,INDEX,META):p.unlink(missing_ok=True)
    print(json.dumps({"revoked":True,"old_urls_404":bool(g),"baseline_vhost_sha_restored":exact,"clip_and_grant_removed":True,"existing_health_preserved":True}))
def main():
    p=argparse.ArgumentParser();p.add_argument("action",choices=("prepare","stage","activate","verify","url","revoke"));p.add_argument("--expected-vhost-sha");p.add_argument("--object",choices=OBJECTS,default="control.otv");a=p.parse_args()
    require(os.geteuid()==0,"ROOT_REQUIRED")
    if a.action=="prepare":prepare(a.expected_vhost_sha)
    elif a.action=="stage":stage()
    elif a.action=="activate":activate()
    elif a.action=="verify":verify()
    elif a.action=="url":print("https://"+HOST+path_for(get_grant(),a.object)) # capture privately; never log
    elif a.action=="revoke":revoke()
if __name__=="__main__":
    try:main()
    except Gate as e:print("BLOCKED",str(e));raise SystemExit(2)
    except Exception as e:print("BLOCKED",type(e).__name__);raise SystemExit(3)
