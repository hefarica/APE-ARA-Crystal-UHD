'use strict';
const fs=require('fs'),path=require('path'),crypto=require('crypto'),{spawnSync}=require('child_process');
const ROOT=path.resolve(__dirname,'..');
const read=p=>JSON.parse(fs.readFileSync(p,'utf8').replace(/^\uFEFF/,''));
const C=read(path.join(ROOT,'contracts','grain_contract.json'));
const I=C.invariants,P=C.class_presets;
const get=(o,k)=>k.split('.').reduce((v,n)=>v==null?undefined:v[n],o);
const sha=x=>crypto.createHash('sha256').update(x).digest('hex');
const ids=['P0','P0.5','P1','P1.5','P2','P2.5','P3','P3.5','P4','P4.5','P5','P5.5'];
function build(cls){
 const p=P[cls];if(!p)throw Error('unknown class '+cls);
 return {class:cls,denoise:{...p.denoise},temporal_denoise:p.temporal_denoise?{enabled:true,...p.temporal_denoise}:{enabled:false,luma:0,chroma:0},
 deband:p.deband?{...p.deband,blur:I['deband.blur'].value}:null,sharpen:{filter:I['sharpen.filter'].value,strength:p.sharpen.strength},
 grain_readd:p.grain_readd?{alls:p.grain_readd.alls,allf:I['grain_readd.allf'].value}:null,
 bpp_floor:I.bpp_floor.value_by_class[cls],scale_flags:I.scale_flags.value,intermediate:I.intermediate.value};
}
function temporal(g){
 if(!g.temporal_denoise.enabled)return null;
 const pairs=Object.entries(I.chain_map.value).flatMap(([k,ops])=>ops.map((op,i)=>op+'='+Number((get(g,k)*(i%2?I['temporal_denoise.ratio_b'].value:1)).toFixed(6))));
 return 'atadenoise='+pairs.concat('s='+I['temporal_denoise.window'].value,'p='+I['temporal_denoise.planes'].value).join(':');
}
const STEP={
 format:g=>'format='+g.intermediate,
 denoise:g=>Object.values(g.denoise).some(v=>v>0)?'hqdn3d='+['spatial_luma','spatial_chroma','temporal_luma','temporal_chroma'].map(k=>g.denoise[k]).join(':'):null,
 temporal_denoise:temporal,
 deband:g=>g.deband?'deband='+[1,2,3,4].map(n=>n+'thr='+g.deband.thr).concat('range='+g.deband.range,'blur='+(g.deband.blur?1:0)).join(':'):null,
 sharpen:g=>'cas='+g.sharpen.strength,
 scale:g=>'scale=__W__:__H__:flags='+g.scale_flags,
 grain_readd:g=>g.grain_readd&&g.grain_readd.alls>0?'noise=alls='+g.grain_readd.alls+':allf='+g.grain_readd.allf:null,
 format_out:g=>'format=yuv420p'
};
function chain(g){return I.chain_order.value.map(k=>{if(!STEP[k])throw Error('unknown step '+k);return STEP[k](g)}).filter(Boolean).join(',')}
function validate(g){
 const errs=[];
 for(const [k,s] of Object.entries(C.tunables)){
  const v=get(g,k),optional=(k.startsWith('deband.')&&g.deband===null)||(k.startsWith('grain_readd.')&&g.grain_readd===null);
  if(v==null){if(!optional)errs.push(k+' missing');continue;}
  if(s.type==='enum'&&!s.values.includes(v))errs.push(k+' enum');
  if(s.type==='boolean'&&typeof v!=='boolean')errs.push(k+' boolean');
  if(['number','integer'].includes(s.type)&&(typeof v!=='number'||!Number.isFinite(v)||v<s.min||v>s.max||(s.type==='integer'&&!Number.isInteger(v))))errs.push(k+' range/type');
 }
 for(const k of ['sharpen.filter','intermediate','scale_flags','deband.blur','grain_readd.allf']){
  if((k==='deband.blur'&&!g.deband)||(k==='grain_readd.allf'&&!g.grain_readd))continue;
  if(get(g,k)!==I[k].value)errs.push(k+' invariant');
 }
 if(g.bpp_floor!==I.bpp_floor.value_by_class[g.class])errs.push('bpp_floor');
 if(g.denoise.spatial_chroma<g.denoise.spatial_luma||g.denoise.temporal_chroma<g.denoise.temporal_luma)errs.push('chroma < luma');
 if(g.temporal_denoise.enabled!==(g.class==='G3_upscale'))errs.push('temporal class');
 const expected=chain(g);
 if(g.chain!==expected)errs.push('chain not canonical');
 for(const k of I.required_steps.value)if(!STEP[k](g))errs.push('missing '+k);
 if(temporal(g)&&(!Number.isInteger(I['temporal_denoise.window'].value)||I['temporal_denoise.window'].value<5||I['temporal_denoise.window'].value>129||I['temporal_denoise.window'].value%2!==1||I['temporal_denoise.planes'].value!==7||g.temporal_denoise.luma*I['temporal_denoise.ratio_b'].value>5||g.temporal_denoise.chroma*I['temporal_denoise.ratio_b'].value>5))errs.push('temporal options');
 return errs;
}
function compile(cls){const g=build(cls);g.chain=chain(g);const e=validate(g);if(e.length)throw Error(e.join(';'));return g}
function materialize(g,w,h){if(!Number.isInteger(w)||!Number.isInteger(h)||w<2||h<2||w>7680||h>4320||w%2||h%2)throw Error('invalid dimensions');const errors=validate(g);if(errors.length)throw Error(errors.join(';'));return g.chain.replace('__W__',w).replace('__H__',h)}
const cache=new Map();
function options(filter){
 if(cache.has(filter))return cache.get(filter);
 const r=spawnSync('ffmpeg',['-hide_banner','-h','filter='+filter],{encoding:'utf8',timeout:10000});
 if(r.status!==0||!(r.stdout||'').includes('Filter '+filter))throw Error('unknown filter '+filter);
 const opts=new Set([...r.stdout.matchAll(/^\s+([A-Za-z0-9_]+)\s+</gm)].map(m=>m[1]));cache.set(filter,opts);return opts;
}
function checkOptions(c){
 let count=0;for(const seg of c.split(',')){const [f,...rest]=seg.split('=');const opts=options(f);
 for(const p of rest.join('=').split(':'))if(p.includes('=')){const k=p.split('=')[0];if(!opts.has(k))throw Error(f+'.'+k+' unknown');count++}}
 return count;
}
function execute(g,w=1920,h=1080,frames=1){
 const c=materialize(g,w,h);checkOptions(c);
 const r=spawnSync('ffmpeg',['-hide_banner','-loglevel','error','-threads','1','-filter_threads','1','-f','lavfi','-i','testsrc2=s=1920x1080:r=25:d=2','-vf',c,'-frames:v',String(frames),'-f','null','-'],{encoding:'utf8',timeout:120000});
 if(r.status!==0)throw Error(r.stderr||r.error||'ffmpeg failed');return true;
}
module.exports={ROOT,C,I,P,ids,read,sha,build,chain,compile,validate,materialize,checkOptions,execute};
