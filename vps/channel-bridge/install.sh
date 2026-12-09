#!/bin/bash
# APE Channel Master bridge installer. Idempotent, backup + rollback.
# Deploy the code first (AURE reconcile); this script only wires the service.
set -euo pipefail
umask 077

HERE="$(cd "$(dirname "$0")" && pwd)"
APP=/opt/ape-ott-api
UNIT=/etc/systemd/system/ape-channel-bridge.service
SNIP=/etc/nginx/snippets/ape-channel-bridge.conf
SITE=/etc/nginx/sites-enabled/default
KEY=/etc/ape-channel-bridge.key
LOCAL=/etc/ape-channel-bridge.local.token
TS=$(date -u +%Y%m%dT%H%M%SZ)
BACKUP=/root/ape-channel-bridge-backup-$TS

log() { echo "[ape-channel-bridge] $*"; }
die() { echo "[ape-channel-bridge] ERROR: $*" >&2; exit 1; }

[ "$(id -u)" = 0 ] || die "root required"
for f in channel_bridge.py channel_master.py LAB-Maestro-v9.4.2.json APE-Fusion-Premium-OTT-API.json; do
  test -f "$APP/$f" || die "$APP/$f missing (run AURE reconcile first)"
done
test -f /var/lib/ape-ott-api/xtream-accounts.json || die "Xtream registry missing"
getent group ape-ott-api >/dev/null || die "group ape-ott-api missing"
mkdir -p "$BACKUP"

# Secrets: generated once, never printed, never overwritten.
if [ ! -s "$KEY" ]; then head -c 48 /dev/urandom | base64 | tr -d '\n' > "$KEY"; fi
chown root:root "$KEY"; chmod 600 "$KEY"
if [ ! -s "$LOCAL" ]; then head -c 48 /dev/urandom | base64 | tr -d '\n' > "$LOCAL"; fi
chown root:ape-ott-api "$LOCAL"; chmod 640 "$LOCAL"

for f in "$UNIT" "$SNIP" "$SITE" "$LOCAL" "$KEY"; do
  [ -f "$f" ] && cp -a "$f" "$BACKUP/"
done
install -o root -g root -m 0644 "$HERE/ape-channel-bridge.service" "$UNIT"
install -o root -g root -m 0644 "$HERE/ape-channel-bridge.conf" "$SNIP"

if ! grep -q 'snippets/ape-channel-bridge.conf' "$SITE"; then
  python3 - "$SITE" <<'PY'
import sys
path = sys.argv[1]
src = open(path, encoding="utf-8").read()
marker = "include snippets/ape-ott-api.conf;"
line = "    include snippets/ape-channel-bridge.conf;"
if line.strip() in src:
    sys.exit(0)
if marker not in src:
    raise SystemExit("nginx marker missing")
open(path, "w", encoding="utf-8").write(src.replace(marker, marker + "\n" + line, 1))
PY
fi
if ! nginx -t >/dev/null 2>&1; then
  log "nginx -t failed; restoring site config"
  cp -a "$BACKUP/default" "$SITE" 2>/dev/null || true
  nginx -t >/dev/null 2>&1 || true
  exit 1
fi

systemctl daemon-reload
systemctl enable --now ape-channel-bridge.service >/dev/null
systemctl reload nginx

STATE=/tmp/ape-channel-bridge-state.json
ok=0
for _ in $(seq 1 45); do
  if curl -fsS --max-time 3 -H "X-APE-Bridge-Token: $(cat "$LOCAL")" \
      http://127.0.0.1:8792/state > "$STATE" 2>/dev/null; then ok=1; break; fi
  sleep 2
done
if [ "$ok" != 1 ]; then
  log "bridge not answering; service status follows"
  systemctl status --no-pager ape-channel-bridge | tail -20 || true
  exit 1
fi
python3 - "$STATE" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
if d.get("schema") != "ape.channel.bridge.state/1":
    raise SystemExit("schema")
if d.get("channels", 0) < 100:
    raise SystemExit(f"channels {d.get('channels')} (floor)")
print(f"channels={d['channels']} profiles={d['profiles']} "
      f"accounts_ok={d['accounts_ok']} error={d.get('last_error')}")
PY

# API proxy health with the existing read token (no secrets printed).
ENVF=/etc/ape-ott-api.env
if [ -f "$ENVF" ]; then
  R=$(grep -E '^APE_READ_TOKEN=' "$ENVF" | cut -d= -f2- | tr -d '"')
  if [ -n "$R" ]; then
    code=$(curl -sS -o /tmp/ape-master-state.json -w '%{http_code}' --max-time 10 \
      -H "Authorization: Bearer $R" http://127.0.0.1:8765/ape/ott/master/state || true)
    log "api master/state http=$code"
    [ "$code" = 200 ] || log "WARNING: API proxy not 200; check the API service"
  fi
fi

# Token + single-channel fragment on the first channel (warning only).
CH=$(curl -fsS --max-time 5 -H "X-APE-Bridge-Token: $(cat "$LOCAL")" \
  'http://127.0.0.1:8792/channels?limit=1' 2>/dev/null \
  | python3 -c 'import json,sys;print(json.load(sys.stdin)["channels"][0]["id"])' 2>/dev/null || true)
if [ -n "${CH:-}" ]; then
  TURL=$(curl -fsS --max-time 8 -H "X-APE-Bridge-Token: $(cat "$LOCAL")" \
    "http://127.0.0.1:8792/token/$CH?p=P3" 2>/dev/null \
    | python3 -c 'import json,sys;print(json.load(sys.stdin)["url"])' 2>/dev/null || true)
  if [ -n "${TURL:-}" ]; then
    TOKEN=${TURL##*/}; TOKEN=${TOKEN%.m3u8}
    if curl -fsS --max-time 10 "https://iptv-ape.duckdns.org/ape/ch/$TOKEN.m3u8" \
        -o /tmp/ape-fragment.m3u8 2>/dev/null; then
      python3 - <<'PY'
text = open("/tmp/ape-fragment.m3u8", encoding="utf-8").read()
if text.count("#EXTINF") != 1:
    raise SystemExit("fragment is not single-channel")
print("fragment=OK single_channel=1")
PY
      log "fragment OK ($CH)"
    else
      log "WARNING: fragment not available for $CH (provider/CDN); bridge is up"
    fi
  fi
fi

log "installed; backup at $BACKUP"
