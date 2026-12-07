#!/usr/bin/env bash
set -euo pipefail
bundle="$1"
expected="$2"
[[ "$expected" =~ ^[a-f0-9]{40}$ ]]
[[ "$(cat "$bundle/COMMIT")" = "$expected" ]]
(cd "$bundle" && sha256sum --strict -c SHA256SUMS >/dev/null)
test "$(id -u)" = 0
[[ "$(cat "$bundle/SOURCE_REPO")" = hefarica/APE-ARA-Crystal-UHD ]]
python3 "$bundle/tools/verify-master.py" live /opt/ape-ott-api/APE-Fusion-Premium-OTT-API.json
command -v node >/dev/null; command -v ffmpeg >/dev/null; command -v lua >/dev/null
test -r /etc/ape-ott-ara-device.token
root=/opt/ape-grain-x
install -d -m 0755 "$root" "$root/releases"
exec 9>"$root/.deploy.lock"; flock -n 9
site="$(readlink -f /etc/nginx/sites-enabled/default)"
unit=/etc/systemd/system/ape-grain-x.service
snippet=/etc/nginx/snippets/ape-grain-x.conf
prior="$(readlink "$root/current" || true)"
backup="$(mktemp -d "$root/backup.XXXXXXXX")"
chmod 0700 "$backup"
cp -a "$site" "$backup/site"
[[ ! -e "$unit" ]] || cp -a "$unit" "$backup/unit"
[[ ! -e "$snippet" ]] || cp -a "$snippet" "$backup/snippet"
was_active="$(systemctl is-active ape-grain-x.service || true)"
was_enabled="$(systemctl is-enabled ape-grain-x.service 2>/dev/null || true)"
rollback(){
  rc=$?; trap - ERR; set +e
  cp -a "$backup/site" "$site"
  if [[ -e "$backup/unit" ]]; then cp -a "$backup/unit" "$unit"; else rm -f "$unit"; fi
  if [[ -e "$backup/snippet" ]]; then cp -a "$backup/snippet" "$snippet"; else rm -f "$snippet"; fi
  systemctl stop ape-grain-x.service
  if [[ -n "$prior" ]]; then ln -sfn "$prior" "$root/current"; else rm -f "$root/current"; fi
  systemctl daemon-reload
  if [[ "$was_enabled" = enabled ]]; then systemctl enable ape-grain-x.service; else systemctl disable ape-grain-x.service; fi
  if [[ "$was_active" = active ]]; then systemctl start ape-grain-x.service; fi
  nginx -t && systemctl reload nginx
  echo "GRAIN deployment failed and rollback attempted rc=$rc" >&2
  exit "$rc"
}
trap rollback ERR
release="$root/releases/$expected"
if [[ -d "$release" ]]; then (cd "$release" && sha256sum --strict -c SHA256SUMS >/dev/null); else
  stage="$(mktemp -d "$root/releases/.stage.XXXXXXXX")"
  cp -a "$bundle/." "$stage/"
  chmod 0755 "$stage"
  chmod -R a+rX "$stage"
  chown -R root:root "$stage"
  mv "$stage" "$release"
fi
(cd "$release" && node tools/generate-lua.js --verify && lua lua/test.lua && APE_GRAIN_LUA_GATE=1 nice -n 15 node tools/verify-release.js && nice -n 15 node tools/verify_grain.js generated/profiles.json)
install -m 0644 "$release/deploy/ape-grain-x.service" "$unit"
install -m 0644 "$release/deploy/nginx-grain-x.conf" "$snippet"
python3 - "$site" <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]);s=p.read_text(); line='    include snippets/ape-grain-x.conf;'
if line not in s:
 anchor='    include snippets/ape-ott-api.conf;'
 if s.count(anchor)!=1:raise SystemExit('nginx anchor changed; refuse')
 p.write_text(s.replace(anchor,anchor+'\n'+line))
PY
nginx -t
ln -sfn "releases/$expected" "$root/.current-new"
mv -Tf "$root/.current-new" "$root/current"
systemctl daemon-reload
systemctl enable ape-grain-x.service
systemctl restart ape-grain-x.service
for i in $(seq 1 15); do curl -fsS --max-time 2 http://127.0.0.1:8778/ape/ott/grain/health > "$backup/health.json" && break; sleep 1; done
python3 - "$backup/health.json" "$expected" <<'PY'
import json,sys
j=json.load(open(sys.argv[1])); assert j['ready'] and j['commit']==sys.argv[2] and j['profile_count']==12
PY
systemctl reload nginx
for i in $(seq 1 20); do
  if curl -fsS --max-time 4 -H 'Cache-Control: no-cache' https://iptv-ape.duckdns.org/ape/ott/grain/health > "$backup/https-health.json" &&
    python3 -c 'import json,sys; j=json.load(open(sys.argv[1])); assert j["ready"] and j["commit"]==sys.argv[2]' "$backup/https-health.json" "$expected"; then break; fi
  sleep 1
done
python3 - "$backup/https-health.json" "$expected" <<'PY'
import json,sys
j=json.load(open(sys.argv[1])); assert j['ready'] and j['commit']==sys.argv[2] and j['profile_count']==12 and j['live_ott_filters_verified']==False
PY
# Read token only within trusted VPS process; never pass it on command line or log.
python3 - "$expected" <<'PY'
import urllib.request, pathlib, json,sys
t=pathlib.Path('/etc/ape-ott-ara-device.token').read_text().strip()
base='https://iptv-ape.duckdns.org/ape/ott/grain/'
headers={'Authorization':'Bearer '+t}
def get(route,body=None):
 return json.load(urllib.request.urlopen(urllib.request.Request(base+route,data=None if body is None else json.dumps(body).encode(),headers={**headers,'Content-Type':'application/json'}),timeout=10))
j=get('config');assert j['commit']==sys.argv[1] and len(j['profiles'])==12
q={'profile_id':'P3','content_class':'G1_light','source':{'width':1920,'height':1080,'fps':25,'bitrate_bps':6000000,'range':'SDR','bit_depth':8,'progressive':True},'output':{'width':1920,'height':1080,'fps':25,'video_bitrate_bps':6000000},'renderer':'ffmpeg_transcode'}
p=get('plan',q);assert p['decision']=='CANDIDATE' and p['applied']==False
print('GRAIN authenticated API GET/POST verified; 12 profiles')
PY
# Verify pre-existing API did not disappear.
curl -fsS --max-time 10 https://iptv-ape.duckdns.org/ape/ott/osd-health >/dev/null
printf '{"schema":"ape.grain.install/1","repository":"hefarica/APE-ARA-Crystal-UHD","master_binding_verified":true,"commit":"%s","profile_count":12,"api_verified":true,"live_ott_filters_verified":false,"other_services_restarted":false}\n' "$expected" > "$root/INSTALL-RECEIPT.json"
trap - ERR
cat "$root/INSTALL-RECEIPT.json"
