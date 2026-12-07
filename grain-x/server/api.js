'use strict';
const http=require('http'),fs=require('fs'),crypto=require('crypto'),path=require('path');
const {plan,DOC}=require('./planner');
const token=fs.readFileSync(process.env.APE_GRAIN_TOKEN_FILE||'/etc/ape-ott-ara-device.token','utf8').trim();
if(!/^[A-Za-z0-9_-]{32,128}$/.test(token))throw Error('invalid dedicated device token');
const commit=process.env.APE_GRAIN_COMMIT||fs.readFileSync(path.join(__dirname,'..','COMMIT'),'utf8').trim();
if(!/^[a-f0-9]{40}$/.test(commit))throw Error('invalid release');
const auth=h=>{const a=Buffer.from(h.authorization||''),b=Buffer.from('Bearer '+token);return a.length===b.length&&crypto.timingSafeEqual(a,b)};
const base='/ape/ott/grain/';
function json(res,code,x){res.writeHead(code,{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store, private','X-Content-Type-Options':'nosniff','Connection':'close'});res.end(JSON.stringify(x)+'\n')}
const server=http.createServer({requestTimeout:10000,headersTimeout:5000,maxHeaderSize:8192},(req,res)=>{
 const url=req.url;
 if(req.method==='GET'&&url===base+'health')return json(res,200,{schema:'ape.grain.health/1',ready:true,commit,profile_count:12,live_ott_filters_verified:false});
 if(!auth(req.headers))return json(res,404,{error:'NOT_FOUND'});
 if(req.method==='GET'&&url===base+'config')return json(res,200,{...DOC,commit,live_ott_filters_verified:false});
 if(req.method==='POST'&&url===base+'plan'){
  if(req.headers['transfer-encoding']||!/^application\/json(?:;|$)/i.test(req.headers['content-type']||''))return json(res,415,{error:'JSON_REQUIRED'});
  const n=Number(req.headers['content-length']);if(!Number.isInteger(n)||n<1||n>8192)return json(res,413,{error:'SIZE'});
  let len=0;const chunks=[];req.on('data',c=>{len+=c.length;if(len>n){req.destroy();return;}chunks.push(c)});
  req.on('end',()=>{try{if(len!==n)throw Error('length');const p=plan(JSON.parse(Buffer.concat(chunks).toString('utf8')));console.log('GRAIN profile='+p.profile_id+' verdict='+p.decision+' bpp='+(p.output_bpp??'NA')+' floor='+p.bpp_floor);json(res,200,{...p,commit})}catch{json(res,400,{error:'INVALID_PLAN'})}});return;
 }
 return json(res,404,{error:'NOT_FOUND'});
});
server.maxConnections=16;
server.listen(Number(process.env.APE_GRAIN_PORT||8778),'127.0.0.1',()=>console.log('GRAIN API ready '+commit));
