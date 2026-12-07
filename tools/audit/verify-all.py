#!/usr/bin/env python3
"""Run all official Python test modules in their intended layout; report every failure."""
import pathlib, tempfile, subprocess, sys, shutil, os, json, re
ROOT=pathlib.Path(__file__).resolve().parents[2]
LEGACY={"test-api.py","test-ara-feedback.py","test-codec-policy.py","test-companion-runtime.py","test-crystal-realtime.py","test-frame-pacing.py","test-scot-observation.py","test-continuity.py","test-native-source.py","test-rea-native-plan.py"}
def main():
 rows=[]
 with tempfile.TemporaryDirectory(prefix="ape-full-audit-") as tmp:
  stage=pathlib.Path(tmp)/"server";shutil.copytree(ROOT/"server",stage,ignore=shutil.ignore_patterns("__pycache__"))
  # The pre-repository .original was never tracked. Use only the exact first
  # tracked master as an explicitly identified repository-regression baseline.
  baseline="ffff605d0e5b38939889d690de21d5495c0cfc3c"
  raw=subprocess.check_output(["git","-C",str(ROOT),"show",baseline+":server/APE-Fusion-Premium-OTT-API.json"])
  (stage/"APE-Fusion-Premium-OTT-API.json.original").write_bytes(raw)
  print(json.dumps({"baseline_commit":baseline,"historical_pre_repository_original_available":False}),flush=True)
  env=os.environ.copy();env["PYTHONPATH"]=str(ROOT/"server")
  for p in sorted((ROOT/"tests").glob("test-*.py")):
   run=p
   if p.name in LEGACY:
    run=stage/p.name;shutil.copyfile(p,run)
   r=subprocess.run([sys.executable,str(run)],cwd=ROOT,env=env,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=180)
   output=r.stdout+"\n"+r.stderr
   match=re.search(r"Ran (\d+) tests? in",output)
   count=int(match.group(1)) if match else None
   skip_match=re.search(r"skipped=(\d+)",output);skipped=int(skip_match.group(1)) if skip_match else 0
   row={"module":p.name,"exit_code":r.returncode,"tests":count,"skipped":skipped}
   rows.append(row);print(json.dumps(row),flush=True)
   if r.returncode:print(output[-6000:],flush=True)
 total=sum(x["tests"] or 0 for x in rows)
 summary={"modules":len(rows),"passed_modules":sum(x["exit_code"]==0 for x in rows),"total_tests":total,"skipped":sum(x["skipped"] for x in rows),"failed_modules":[x["module"] for x in rows if x["exit_code"]]}
 print(json.dumps(summary),flush=True)
 return bool(summary["failed_modules"])
if __name__=="__main__":sys.exit(main())
