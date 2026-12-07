'use strict';
const fs=require('fs'),path=require('path'),{ROOT,ids,read,sha,compile,checkOptions,materialize}=require('./core');
const src=path.resolve(process.argv[2]||path.join(ROOT,'..','server','APE-Fusion-Premium-OTT-API.json'));
const dest=path.resolve(process.argv[3]||path.join(ROOT,'generated'));
if(src===dest||dest===path.dirname(src))throw Error('refuse source overwrite');
const M=read(path.join(ROOT,'contracts','profile_map.json')),base=read(src).profiles;
if(Object.keys(base).length!==12||M.entries.length!==12||new Set(M.entries.map(e=>e.id)).size!==12||ids.some(i=>!base[i]||!M.entries.some(e=>e.id===i)))throw Error('incomplete profile map');
const raw=fs.readFileSync(src);
const plan=ids.map(id=>{const e=M.entries.find(x=>x.id===id),g=compile(e.class);if(!e.reasons.length)throw Error('missing map reason '+id);checkOptions(materialize(g,1920,1080));if(Object.hasOwn(base[id],'grain'))throw Error('source already has grain '+id);return {id,base_profile_sha256:sha(JSON.stringify(base[id])),classification_basis:'operator_design_mapping_not_content_measurement',grain:g}});
console.log(plan.map(x=>x.id+' '+x.grain.class+' '+x.grain.chain).join('\n'));
if(process.argv.includes('--dry-run')){console.log('12 planned / 0 failed');process.exit(0);}
const doc={schema:'ape.grain.profiles/1',source_sha256:sha(raw),profile_count:12,profiles:Object.fromEntries(plan.map(x=>[x.id,x]))};
fs.mkdirSync(dest,{recursive:true});const file=path.join(dest,'profiles.json'),tmp=file+'.tmp';
fs.writeFileSync(tmp,JSON.stringify(doc,null,2)+'\n',{flag:'wx'});fs.renameSync(tmp,file);
console.log('12 published overlays / 0 failed; original SHA '+doc.source_sha256);
