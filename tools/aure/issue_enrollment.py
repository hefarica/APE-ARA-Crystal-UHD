#!/usr/bin/env python3
"""Local administrator enrollment. Execute as the APE service account; keep output private."""
import argparse,os,sys,uuid
from pathlib import Path
parser=argparse.ArgumentParser()
parser.add_argument("--device-id",default=None)
parser.add_argument("--ttl",type=int,default=600)
x=parser.parse_args()
sys.path.insert(0,"/opt/ape-ott-api")
from aure_identity import Identity
if os.geteuid()==0:raise SystemExit("Run as ape-ott-api, not root")
print(Identity(Path("/var/lib/ape-ott-api")).issue(x.device_id or uuid.uuid4().hex,x.ttl))
