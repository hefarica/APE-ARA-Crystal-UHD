#!/usr/bin/env node
'use strict';
const fs=require('fs'),path=require('path'),{spawnSync}=require('child_process');
const dir=process.argv[2];if(!dir)throw Error('fixture directory required');
let pass=0,fail=0;
for(const f of fs.readdirSync(dir).filter(x=>x.endsWith('.json'))){
 const g=JSON.parse(fs.readFileSync(path.join(dir,f),'utf8')).grain;
 const r=spawnSync('ffmpeg',['-hide_banner','-loglevel','error','-threads','1','-filter_threads','1','-f','lavfi','-i','testsrc2=s=1920x1080:d=1','-vf',g.chain,'-frames:v','1','-f','null','-'],{encoding:'utf8',timeout:30000});
 console.log((r.status===0?'PASS':'FAIL')+' '+f+' exit='+r.status);
 if(r.status===0)pass++;else{fail++;console.error(r.stderr||r.error);}
}
console.log(pass+' PASS / '+fail+' FAIL');process.exit(fail||!pass?1:0);
