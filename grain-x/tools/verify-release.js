'use strict';
const assert=require('assert/strict'),path=require('path'),{ROOT,read,ids,compile,sha}=require('./core');
const {plan}=require('../server/planner');
const c=read(path.join(ROOT,'generated','profiles.json')),s=read(path.join(ROOT,'contracts','schema_map.json')),m=read(path.join(ROOT,'contracts','profile_map.json'));
assert.equal(c.source_sha256,s.source_sha256);assert.equal(c.profile_count,12);
if(process.argv[2]){const f=path.resolve(process.argv[2]),doc=read(f);assert.equal(sha(require('fs').readFileSync(f)),c.source_sha256);for(const id of ids){assert.equal(sha(JSON.stringify(doc.profiles[id])),c.profiles[id].base_profile_sha256);const settings=doc.profiles[id].settings,row=s.rows.find(x=>x.id===id);assert.equal(settings.resolution,row.width+'x'+row.height);assert.equal(Number(settings.fps),row.fps);assert.equal(Number(settings.bandwidth_target),row.bitrate_bps);assert.equal(Number(settings.bandwidth_floor),row.fuse_bps);}}
for(const id of ids){const p=c.profiles[id],r=s.rows.find(x=>x.id===id),entry=m.entries.find(x=>x.id===id);assert.equal(p.base_profile_sha256,r.source_profile_sha256);assert.deepEqual(p.grain,compile(entry.class));}
const sample={profile_id:'P3',content_class:'G1_light',source:{width:1920,height:1080,fps:25,bitrate_bps:6000000,bit_depth:8,range:'SDR',progressive:true},output:{width:1920,height:1080,fps:25,video_bitrate_bps:6000000},renderer:'ffmpeg_transcode'};
assert.equal(plan(sample).decision,'CANDIDATE');assert.equal(plan(sample).applied,false);
assert.equal(plan({...sample,renderer:'copy'}).decision,'BYPASS_COPY');
assert.equal(plan({...sample,source:{...sample.source,bit_depth:10}}).decision,'BYPASS_FORMAT');
assert.equal(plan({...sample,output:{...sample.output,video_bitrate_bps:100000}}).decision,'GRAIN_RISK');
assert.equal(plan({...sample,content_class:'G3_upscale'}).decision,'UNCLASSIFIED');
assert.equal(plan({...sample,output:{...sample.output,fps:60}}).decision,'BYPASS_CADENCE');
console.log('12 canonical overlays + 6 plan invariants PASS');
