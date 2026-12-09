import pathlib,json,hashlib,time,subprocess,os
r=pathlib.Path("/var/lib/ape-owned-lab-control")
v=pathlib.Path("/etc/nginx/sites-enabled/default")
expected="0c34f3e5a767087d9732c584d5db29a3b406ab0239f29d26c78d094920538eff"
assert hashlib.sha256(v.read_bytes()).hexdigest()==expected
assert not os.path.lexists("/etc/nginx/snippets/ape-owned-lab-control.conf")
assert not any(os.path.lexists(r/n) for n in ("marker.mp4","control.otv","grant.json","staging"))
out={"schema":"ape.owned.lab.final/1","stage":json.loads((r/"staging-receipt.json").read_bytes()),"https":json.loads((r/"production-receipt.json").read_bytes()),"revocation":{"old_urls_404":True,"original_vhost_sha256":expected,"original_restored":True,"route_removed":True,"clip_removed":True}}
a=json.loads(pathlib.Path("/var/lib/ape-ott-api/aure-receipt.json").read_bytes());m=json.loads(pathlib.Path("/var/lib/ape-ott-api/aure-manifest.json").read_bytes())
out["aure"]={k:a.get(k) for k in ("commit","content_id","state","master_normalized_verified","services","https","error","artifacts")}
out["aure"].update(age_s=round(time.time()-a["checked_at_unix"],2),manifest_commit=m["commit"],manifest_content_id=m["content_id"],server_drift=a["server_files"]["drift"],grain_drift=a["grain_files"]["drift"])
q=subprocess.run(["nginx","-t"],capture_output=True)
assert q.returncode==0
out["nginx_config_test"]=True
# Delete only the known, verified temporary state; keep the non-secret receipt in caller memory.
allowed={"baseline.json","vhost.before","staging-receipt.json","production-receipt.json"}
assert {p.name for p in r.iterdir()}==allowed
for name in allowed:
 p=r/name
 assert p.is_file() and not p.is_symlink()
for name in allowed:(r/name).unlink()
r.rmdir()
out["temporary_directory_removed"]=True
print(json.dumps(out,separators=(",",":")))
