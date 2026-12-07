#!/usr/bin/env python3
"""Promote the preverified private Unified/OSD release, retaining rollback."""
import contextlib, fcntl, hashlib, json, os, pathlib, pwd, tempfile, urllib.request, zipfile
ROOT=pathlib.Path("/var/lib/ape-ott-api/unified-release")
ID="689-ee6e922647a7"
PREVIOUS="688-6da6e2efee89"
STAGE=ROOT/(".staged-"+ID)
DEST=ROOT/ID
EXPECTED={
 "schema":"ape.unified.release/1",
 "package_name":"com.ape.crystalagent",
 "version_code":689,
 "version_name":"3.13.2-grain-x-689",
 "signer_sha256":"1935b44070faa3a59386ebe3c83aeedf5b834d4b0bd4bed0c256439adc08faf2",
 "apk_sha256":"ee6e922647a765d43ff6cbc1efe92268efa07189c51875cfb22358bfcf961bf6",
 "apk_bytes":48800852,
 "osd_version_code":8,
 "osd_sha256":"651d0159d196d5ad87f2ba3ed477b88150a6277851b0278fb5a16cea7b885589",
 "osd_bytes":33250,
 "zip_sha256":"66b861ac4aa1307353b4c389286629f842be36c72242106743db0840c2e90c4c",
 "zip_bytes":25125172,
 "server_commit":"436e712a27b6c72a9101f5a246b2bd5fe7e02bb2",
 "grain_vps_commit":"10154519a2d7c86378fb75a315d67aba9352e8a8",
 "live_ott_filters_verified":False,
}
FILES={"APE Unified.apk":("apk_sha256","apk_bytes"),"APE Live OSD 8.apk":("osd_sha256","osd_bytes"),"APE Unified Software.zip":("zip_sha256","zip_bytes")}
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**kw):return None
opener=urllib.request.build_opener(NoRedirect())
def digest(f):
 h=hashlib.sha256();n=0
 for b in iter(lambda:f.read(1024*1024),b""):
  h.update(b);n+=len(b)
 return h.hexdigest(),n
def check_dir(d):
 if d.is_symlink() or not d.is_dir():raise RuntimeError("release directory unavailable")
 m=json.loads((d/"manifest.json").read_text())
 for k,v in EXPECTED.items():
  if m.get(k)!=v:raise RuntimeError("manifest mismatch "+k)
 for name,(h,n) in FILES.items():
  p=d/name
  if p.is_symlink() or not p.is_file():raise RuntimeError("file unavailable "+name)
  with p.open("rb") as f:
   if digest(f)!=(EXPECTED[h],EXPECTED[n]):raise RuntimeError("digest mismatch "+name)
 with zipfile.ZipFile(d/"APE Unified Software.zip") as z:
  if z.testzip() is not None:raise RuntimeError("zip integrity")
  for n,h,size in (("Install/APE Unified.apk","apk_sha256","apk_bytes"),("Install/APE Live OSD 8.apk","osd_sha256","osd_bytes")):
   with z.open(n) as f:
    if digest(f)!=(EXPECTED[h],EXPECTED[size]):raise RuntimeError("embedded APK mismatch")
 return m
def set_pointer(value,uid,gid):
 fd,name=tempfile.mkstemp(prefix=".current-",dir=ROOT)
 try:
  with os.fdopen(fd,"w",encoding="ascii") as f:
   f.write(value+"\n");f.flush();os.fsync(f.fileno())
  os.chown(name,uid,gid);os.chmod(name,0o400);os.replace(name,ROOT/"current")
  d=os.open(ROOT,os.O_DIRECTORY);os.fsync(d);os.close(d)
 finally:
  with contextlib.suppress(FileNotFoundError):os.unlink(name)
def get(url,t):
 req=urllib.request.Request(url,headers={"Authorization":"Bearer "+t,"Accept-Encoding":"identity","Cache-Control":"no-cache"})
 return opener.open(req,timeout=15)
def check_api(m,t):
 with get("https://iptv-ape.duckdns.org/ape/ott/unified-manifest",t) as r: remote=json.loads(r.read(16385))
 if remote!=m:raise RuntimeError("HTTPS manifest mismatch")
 with get("http://127.0.0.1:8765/ape/ott/unified-apk",t) as r:
  if digest(r)!=(m["apk_sha256"],m["apk_bytes"]):raise RuntimeError("API binary mismatch")
 print("Official authenticated HTTPS manifest and APK readback verified")
def main():
 if os.geteuid()!=0:raise RuntimeError("root required")
 uid=pwd.getpwnam("ape-ott-api").pw_uid;gid=pwd.getpwnam("ape-ott-api").pw_gid
 receipt=json.loads(pathlib.Path("/opt/ape-grain-x/INSTALL-RECEIPT.json").read_text())
 if receipt.get("commit")!=EXPECTED["grain_vps_commit"] or receipt.get("api_verified") is not True or receipt.get("profile_count")!=12:raise RuntimeError("GRAIN-X deployment gate")
 t=pathlib.Path("/etc/ape-ott-ara-device.token").read_text().strip()
 if not t:raise RuntimeError("device API auth unavailable")
 with (ROOT/".promotion.lock").open("a") as lock:
  fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  current=(ROOT/"current").read_text().strip()
  if current not in (PREVIOUS,ID):raise RuntimeError("unexpected prior release; no promotion")
  if DEST.exists():m=check_dir(DEST)
  else:
   m=check_dir(STAGE)
   for p in STAGE.iterdir():
    if p.is_symlink() or not p.is_file() or p.name not in {*FILES,"manifest.json"}:raise RuntimeError("unexpected staged file")
    os.chown(p,uid,gid);os.chmod(p,0o400)
   os.chown(STAGE,uid,gid);os.chmod(STAGE,0o700);os.replace(STAGE,DEST)
  try:
   if current!=ID:set_pointer(ID,uid,gid)
   check_api(m,t)
  except BaseException:
   if current!=ID:set_pointer(current,uid,gid)
   raise
  print(json.dumps({"schema":"ape.unified.promotion/1","version_code":689,"osd_version":8,"release":ID,"server_commit":EXPECTED["server_commit"],"grain_vps_commit":EXPECTED["grain_vps_commit"],"api_verified":True,"previous_release":PREVIOUS}))
if __name__=="__main__":main()
