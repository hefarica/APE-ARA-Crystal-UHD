'use strict';
// Independent trusted-operator worker. No arbitrary URL, shell or device input.
const fs=require('fs'),path=require('path'),{spawnSync}=require('child_process');
const {plan}=require('./planner');
const [spec,input,output]=process.argv.slice(2);
if(!spec||!input||!output||!path.isAbsolute(input)||!path.isAbsolute(output)||fs.existsSync(output)||!fs.statSync(input).isFile())throw Error('usage: spec.json ABS_INPUT ABS_NEW_OUTPUT');
const q=JSON.parse(fs.readFileSync(spec,'utf8')),p=plan(q);
if(p.decision!=='CANDIDATE')throw Error('GRAIN '+p.decision);
const r=spawnSync('ffmpeg',['-nostdin','-hide_banner','-loglevel','error','-n','-threads','1','-filter_threads','1','-i',input,'-map','0:v:0','-map','0:a?','-vf',p.chain,'-c:v','libx264','-preset','veryfast','-b:v',String(q.output.video_bitrate_bps),'-maxrate',String(q.output.video_bitrate_bps),'-bufsize',String(q.output.video_bitrate_bps*2),'-pix_fmt','yuv420p','-fps_mode','passthrough','-c:a','copy',output],{encoding:'utf8',timeout:120000});
if(r.status!==0){if(fs.existsSync(output))fs.unlinkSync(output);throw Error(r.stderr||'render failed')}
console.log(JSON.stringify({...p,applied:true,output_bytes:fs.statSync(output).size,scope:'trusted_local_file_only'}));
