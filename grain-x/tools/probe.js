'use strict';
const path=require('path'),{ROOT,read}=require('./core');
const schema=read(path.join(ROOT,'contracts','schema_map.json'));
function probe(id){const r=schema.rows.find(r=>r.id===id);if(!r)return null;return {...r,bpp:r.bitrate_bps/(r.width*r.height*r.fps),bitrate_kind:'design_not_measured'}}
module.exports={probe,coverage:()=>({ok:schema.rows.length===12&&Object.values(schema.confirmed).every(Boolean)})};
