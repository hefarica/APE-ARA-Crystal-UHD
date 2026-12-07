'use strict';
const fs=require('fs'),path=require('path'),{ROOT,ids,read,sha}=require('./core');
const src=path.resolve(process.argv[2]||path.join(ROOT,'..','server','APE-Fusion-Premium-OTT-API.json'));
const raw=fs.readFileSync(src),p=read(src).profiles;
if(!p||Object.keys(p).length!==12||ids.some(id=>!p[id]))throw Error('wrong profile family');
const rows=ids.map(id=>{const s=p[id].settings,m=/^(\d+)x(\d+)$/.exec(s.resolution);if(!m||!Number.isFinite(Number(s.fps))||!Number.isFinite(Number(s.bandwidth_target))||Number(s.bandwidth_target)<=0)throw Error('unconfirmed schema '+id);return {id,width:Number(m[1]),height:Number(m[2]),fps:Number(s.fps),bitrate_bps:Number(s.bandwidth_target),fuse_bps:Number(s.bandwidth_floor),source_profile_sha256:sha(JSON.stringify(p[id]))}});
const map={schema:'ape.grain.schema-map/1',source:path.basename(src),source_sha256:sha(raw),files:rows.length,confirmed:{width:'settings.resolution split x [0]',height:'settings.resolution split x [1]',fps:'Number(settings.fps)',bitrate:'Number(settings.bandwidth_target) [design bps, not measured]'},rows};
const dest=process.argv[3];if(dest)fs.writeFileSync(dest,JSON.stringify(map,null,2)+'\n');console.log(JSON.stringify(map,null,2));
