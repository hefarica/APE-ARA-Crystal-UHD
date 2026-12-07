'use strict';
const fs=require('fs'),path=require('path'),{ROOT,read}=require('./core');
const dir=path.resolve(process.argv[2]||path.join(ROOT,'generated')),p=path.join(dir,'profiles.json');
if(process.argv.includes('--verify')){if(fs.existsSync(p)){read(p);console.error('overlay still present');process.exit(1)}console.log('original untouched; overlay absent');process.exit(0)}
if(!fs.existsSync(p)){console.log('no overlay');process.exit(0)}
if(process.argv.includes('--dry-run')){console.log('DRY remove generated overlay only');process.exit(0)}
read(p);fs.renameSync(p,p+'.rollback-'+Date.now());console.log('overlay deactivated; original profiles unchanged');
