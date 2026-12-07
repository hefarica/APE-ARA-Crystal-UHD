#!/usr/bin/env node
'use strict';
const fs = require('fs'), path = require('path'), { execFileSync } = require('child_process');
const ROOT = path.resolve(__dirname, '..');
const C = JSON.parse(fs.readFileSync(path.join(ROOT, 'contracts', 'grain_contract.json'), 'utf8'));
const DIR = path.resolve(process.argv[2] || 'profiles');
const cache = new Map();
function options(filter) {
  if (cache.has(filter)) return cache.get(filter);
  let set = null;
  try {
    const txt = execFileSync('ffmpeg', ['-hide_banner', '-h', 'filter=' + filter],
      { encoding: 'utf8', stdio: ['pipe', 'pipe', 'pipe'] });
    set = new Set();
    for (const line of txt.split('\n')) {
      const m = /^\s+([A-Za-z0-9_]+)\s+</.exec(line);
      if (m) set.add(m[1]);
    }
  } catch (e) { set = null; }
  cache.set(filter, set);
  return set;
}
let bad = 0, checked = 0;
for (const f of fs.readdirSync(DIR).filter(x => x.endsWith('.json') && !x.includes('.bak-'))) {
  const j = JSON.parse(fs.readFileSync(path.join(DIR, f), 'utf8'));
  if (!j.grain || !j.grain.chain) continue;
  for (const seg of j.grain.chain.split(',')) {
    const [filter, ...rest] = seg.split('=');
    const opts = options(filter);
    if (!opts) { console.error('FILTRO DESCONOCIDO', f, filter); bad++; continue; }
    for (const part of rest.join('=').split(':')) {
      if (!part.includes('=')) continue;
      const name = part.split('=')[0];
      checked++;
      if (!opts.has(name)) { console.error('OPCIÓN INEXISTENTE', f, filter + '.' + name); bad++; }
    }
  }
}
console.log('\n'+checked+' opciones verificadas · '+bad+' inválidas');
process.exit(bad ? 1 : 0);
