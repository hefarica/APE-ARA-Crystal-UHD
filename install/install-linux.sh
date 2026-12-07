#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo 'Run with sudo'; exit 1; }
command -v python3 >/dev/null
command -v systemctl >/dev/null
[[ -d /run/systemd/system ]] || { echo 'systemd is required'; exit 1; }
root="$(cd "$(dirname "$0")/.." && pwd)"
dest=/opt/ape-crystal-uhd-api
envfile=/etc/ape-crystal-uhd-api.env
unit=/etc/systemd/system/ape-crystal-uhd-api.service
state=/var/lib/ape-crystal-uhd-api
if [[ -e "$dest" || -e "$envfile" || -e "$unit" || -e "$state" ]]; then echo 'Existing installation found; refusing overwrite'; exit 1; fi
python3 -c 'import sys,socket; assert sys.version_info >= (3,10); s=socket.socket(); s.bind(("127.0.0.1",8875)); s.close()'
id ape-crystal-uhd >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin ape-crystal-uhd
install -d -m 0750 -o root -g ape-crystal-uhd "$dest"
install -d -m 0700 -o ape-crystal-uhd -g ape-crystal-uhd "$state"
for f in "$root"/server/*.py "$root"/server/*.json; do install -m 0640 -o root -g ape-crystal-uhd "$f" "$dest/"; done
install -m 0640 -o root -g ape-crystal-uhd "$root/config/Crystal-UHD-Visual-API.json" "$dest/Crystal-UHD-Visual-API.json"
umask 077
python3 - "$envfile" "$state" <<'PY'
import secrets,sys,pathlib
p=pathlib.Path(sys.argv[1]); state=pathlib.Path(sys.argv[2])
keys={k:secrets.token_urlsafe(48) for k in ('APE_WRITE_TOKEN','APE_READ_TOKEN','APE_AGENT_TOKEN')}
keys.update(APE_STORE=str(state),APE_PORT='8875',APE_ARA_TOKEN_FILE=str(state/'ara-device.token'))
with p.open('x') as f:
 for k,v in keys.items():f.write(k+'='+v+'\n')
with (state/'ara-device.token').open('x') as f:f.write(secrets.token_urlsafe(48)+'\n')
PY
chown ape-crystal-uhd:ape-crystal-uhd "$state/ara-device.token"
cat > "$unit" <<'UNIT'
[Unit]
Description=APE Crystal UHD independent API bridge
After=network.target
[Service]
User=ape-crystal-uhd
Group=ape-crystal-uhd
WorkingDirectory=/opt/ape-crystal-uhd-api
EnvironmentFile=/etc/ape-crystal-uhd-api.env
ExecStart=/usr/bin/python3 /opt/ape-crystal-uhd-api/server.py
Restart=on-failure
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=/var/lib/ape-crystal-uhd-api
[Install]
WantedBy=multi-user.target
UNIT
chmod 0644 "$unit"
systemctl daemon-reload
systemctl enable --now ape-crystal-uhd-api
python3 - <<'PY'
import time,urllib.request,json
for _ in range(30):
 try:
  with urllib.request.urlopen('http://127.0.0.1:8875/ape/ott/osd-health',timeout=1) as r:
   if json.load(r).get('ready'): print('API ready on loopback:8875');break
 except OSError:time.sleep(.5)
else:raise SystemExit('API not ready; inspect systemctl status')
PY
echo 'Tokens are local only. Configure TLS and authorized ARA device enrollment separately.'
