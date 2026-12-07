'use strict';
const {ROOT,ids,read,validate,execute,compile,P,sha}=require('./core'),path=require('path'),fs=require('fs');
const p=read(path.resolve(process.argv[2]||path.join(ROOT,'generated','profiles.json')));
if(p.profile_count!==12||Object.keys(p.profiles).length!==12||ids.some(id=>!p.profiles[id]))throw Error('expected exactly 12 canonical profiles');
let n=0;
for(const id of ids){const row=p.profiles[id];if(row.id!==id)throw Error('id mismatch');const g=row.grain,e=validate(g);if(e.length)throw Error(id+' '+e.join(';'));if(JSON.stringify(g)!==JSON.stringify(compile(g.class)))throw Error(id+' differs from preset');execute(g);console.log('PASS '+id+' '+g.class);n++}
for(const cls of Object.keys(P)){execute(compile(cls),1920,1080,12);console.log('CLASS PASS '+cls+' 12 frames')}
console.log(n+' PASS / 0 FAIL (synthetic graph, not live OTT certification)');
