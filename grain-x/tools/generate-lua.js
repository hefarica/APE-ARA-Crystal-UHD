'use strict';
const fs=require('fs'),path=require('path'),{ROOT,C,read,ids}=require('./core');
const doc=read(path.join(ROOT,'generated','profiles.json'));
const rows=['-- Generated from grain_contract.json and profiles.json; do not edit.','return { classes = {'];
for(const [cls,floor] of Object.entries(C.invariants.bpp_floor.value_by_class))rows.push('  ["'+cls+'"] = { bpp_floor = '+floor+', temporal = '+(cls==='G3_upscale')+', cas = '+C.class_presets[cls].sharpen.strength+' },');
rows.push('}, profiles = {');for(const id of ids)rows.push('  ["'+id+'"] = "'+doc.profiles[id].grain.class+'",');rows.push('} }','');
const out=rows.join('\n'),f=path.join(ROOT,'lua','profiles-data.lua');
if(process.argv.includes('--verify')){if(fs.readFileSync(f,'utf8').replace(/\r\n/g,'\n')!==out)throw Error('Lua data drift');console.log('Lua data matches SSOT');}else fs.writeFileSync(f,out);
