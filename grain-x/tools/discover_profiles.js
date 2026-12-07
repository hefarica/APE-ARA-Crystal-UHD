'use strict';
const path=require('path'),{ROOT,read,ids,P}=require('./core');
const m=read(path.join(ROOT,'contracts','profile_map.json')),s=read(path.join(ROOT,'contracts','schema_map.json'));
if(m.entries.length!==12||s.rows.length!==12||new Set(m.entries.map(e=>e.id)).size!==12||ids.some(id=>!m.entries.some(e=>e.id===id&&P[e.class]&&e.reasons.length)||!s.rows.some(r=>r.id===id)))throw Error('incomplete map');
for(const id of ids){const e=m.entries.find(x=>x.id===id),r=s.rows.find(x=>x.id===id);console.log(id,e.class,'design-bpp='+ (r.bitrate_bps/(r.width*r.height*r.fps)).toFixed(5),e.reasons.join(';'))}
console.log('12/12 explicit mappings; no live content classification inferred');
