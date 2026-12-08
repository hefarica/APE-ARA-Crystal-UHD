#!/usr/bin/env python3
"""AURE manifest from a trusted Git tree. The active private master is never published."""
import argparse,json,re,sys
from pathlib import Path
def build(root,commit):
    root=Path(root).resolve();sys.path.insert(0,str(root/"server"))
    from aure_core import policy,canonical,sha,digest
    if not re.fullmatch("[a-f0-9]{40}",commit):raise ValueError("commit")
    p=policy(json.loads((root/"config/APE-System-Policy.json").read_bytes()))
    files={}
    for f in sorted(root.rglob("*")):
        rel=f.relative_to(root).as_posix()
        if any(x in (".git","__pycache__",".gradle","build") for x in f.relative_to(root).parts) or rel.endswith((".pyc",".apk",".log")):continue
        if f.is_symlink():raise ValueError("archive symlink")
        if f.is_file():files[rel]=digest(f)
    master="server/APE-Fusion-Premium-OTT-API.json"
    b=json.loads((root/"grain-x/contracts/master-binding.json").read_bytes())
    if files[master]!=b["public_master_sha256"]:raise ValueError("master binding")
    state={"policy":p,"server":{k:v for k,v in files.items() if k.startswith("server/") and k!=master and k.count("/")==1 and k.endswith((".py",".json"))},"grain":{k:v for k,v in files.items() if k.startswith("grain-x/")},"master_normalized_sha256":b["normalized_master_sha256"]}
    return {"schema":"ape.aure.manifest/1","repository":"hefarica/APE-ARA-Crystal-UHD","commit":commit,"content_id":sha(canonical(state)),**state,"repository_file_count":len(files),"repository_files":files}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root");p.add_argument("commit");p.add_argument("output");x=p.parse_args();m=build(x.root,x.commit);Path(x.output).write_text(json.dumps(m,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    print("AURE_MANIFEST",m["commit"],m["content_id"],len(m["server"]),len(m["grain"]),len(m["repository_files"]))
