'use strict';
const {spawnSync}=require('child_process');
const path=require('path'),{ROOT,ids,read,materialize,validate}=require('../tools/core');
const DOC=read(path.join(ROOT,'generated','profiles.json'));
if(DOC.profile_count!==12||Object.keys(DOC.profiles).length!==12||ids.some(id=>!DOC.profiles[id]||validate(DOC.profiles[id].grain).length))throw Error('invalid release');
const positive=x=>typeof x==='number'&&Number.isFinite(x)&&x>0;
function plan(q){
 if(!q||typeof q!=='object'||!ids.includes(q.profile_id))throw Error('invalid profile');
 const g=DOC.profiles[q.profile_id].grain,s=q.source||{},o=q.output||{};
 const base={schema:'ape.grain.plan/1',profile_id:q.profile_id,class:g.class,bpp_floor:g.bpp_floor,applied:false,source_sha256:DOC.source_sha256};
 const ret=(decision,more={})=>({...base,decision,...more});
 if(q.renderer!=='ffmpeg_transcode')return ret('BYPASS_COPY');
 if(q.content_class!==g.class)return ret('UNCLASSIFIED');
 if(s.range!=='SDR'||s.bit_depth!==8||s.progressive!==true)return ret('BYPASS_FORMAT');
 if(![s.width,s.height,s.fps,s.bitrate_bps,o.width,o.height,o.fps,o.video_bitrate_bps].every(positive))return ret('NO_DATA');
 if(s.fps!==o.fps)return ret('BYPASS_CADENCE');
 if(g.temporal_denoise.enabled&&(s.fps>=50||q.high_motion===true))return ret('BYPASS_MOTION');
 const source_bpp=s.bitrate_bps/(s.width*s.height*s.fps),output_bpp=o.video_bitrate_bps/(o.width*o.height*o.fps);
 if(process.env.APE_GRAIN_LUA_GATE==='1'){const r=spawnSync('lua',[path.join(ROOT,'lua','gate-cli.lua'),q.profile_id,String(o.video_bitrate_bps),String(o.width),String(o.height),String(o.fps)],{encoding:'utf8',timeout:1000});if(r.status!==0)throw Error('Lua gate unavailable');const verdict=r.stdout.trim().split('\t')[0];if(verdict!==(output_bpp<g.bpp_floor?'GRAIN_RISK':'OK'))throw Error('Lua gate mismatch');}
 if(output_bpp<g.bpp_floor)return ret('GRAIN_RISK',{source_bpp,output_bpp});
 return ret('CANDIDATE',{source_bpp,output_bpp,chain:materialize(g,o.width,o.height),requires_verified_renderer:true});
}
module.exports={plan,DOC};
