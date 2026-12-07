"""Run the independent level-3 and clean-input validation from the pinned lab."""
import json
import benchmark as b
m=json.loads((b.ROOT/'lab-evidence.json').read_bytes())
assert m['policy_sha256']==b.hashfile(b.ROOT/'policy.json')
r=b.trial('hd720-independent-level3','P4',1280,720,30,12,10,20261208,(3,),'libx265')
ref,src,roi,dt,paths=b.fixtures(1280,720,30,8,10,808,None)
out=b.D/'clean-test.raw'
b.process(ref,out,'P4',1280,720,30,3,'yuv420p10le',8)
stats=b.evaluate(ref,ref,out,1280,720,8,dt,roi)
out.unlink()
for p in set(paths+[src,ref]):p.unlink(missing_ok=True)
val={'schema':'ape.crystal.antigrain.independent/1','lab_sha256':b.hashfile(b.ROOT/'lab-evidence.json'),'record':r,'clean_reference':stats,'live_authorized':False,'clean_policy':'bypass_if_no_noise_evidence'}
p=b.ROOT/'independent-validation.json'
if p.exists():raise FileExistsError('Use a separate lab copy; never overwrite pinned evidence.')
p.write_text(json.dumps(val,indent=2))
print('INDEPENDENT',b.hashfile(p),flush=True)
