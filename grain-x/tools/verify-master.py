#!/usr/bin/env python3
"""Bind the public official master to the private active master without exposing auth."""
import hashlib,json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
BINDING=ROOT/'contracts/master-binding.json'
IDS={f'P{i}{s}' for i in range(6) for s in ('','.5')}
def hash_bytes(b):return hashlib.sha256(b).hexdigest()
def canonical(j):return json.dumps(j,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def check(f):
 raw=f.read_bytes();d=json.loads(raw)
 assert set(d['profiles'])==IDS
 meta=d['_meta']['integrity'];original=meta['self_sha256'];meta['self_sha256']=''
 assert hash_bytes(canonical(d))==original,'master self integrity mismatch'
 for p in d['profiles'].values():
  h=p.get('headerOverrides',{})
  h.pop('Proxy-Authorization',None)
 return hash_bytes(raw),hash_bytes(canonical(d))
def main():
 mode=sys.argv[1]
 path=pathlib.Path(sys.argv[2])
 raw,normalized=check(path)
 if mode=='generate':
  if path.name!='APE-Fusion-Premium-OTT-API.json':raise SystemExit('wrong master name')
  BINDING.write_text(json.dumps({'schema':'ape.grain.master-binding/1','repository':'hefarica/APE-ARA-Crystal-UHD','path':'server/APE-Fusion-Premium-OTT-API.json','public_master_sha256':raw,'normalized_master_sha256':normalized,'ignored_paths':['/profiles/*/headerOverrides/Proxy-Authorization','/_meta/integrity/self_sha256'],'profile_count':12},indent=2)+'\n')
 else:
  b=json.loads(BINDING.read_text())
  assert b['repository']=='hefarica/APE-ARA-Crystal-UHD' and b['profile_count']==12
  assert normalized==b['normalized_master_sha256'],'active master differs in non-secret parameters'
  if mode=='public':assert raw==b['public_master_sha256'],'official master raw SHA mismatch'
  elif mode!='live':raise SystemExit('invalid mode')
  print('MASTER VERIFIED',mode,'12/12 profiles, normalized sha256',normalized)
if __name__=='__main__':main()
