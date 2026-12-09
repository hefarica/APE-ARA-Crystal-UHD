#!/bin/bash
# Rollback the APE Channel Master bridge wiring. Keeps the generated secrets.
set -euo pipefail
umask 077

UNIT=/etc/systemd/system/ape-channel-bridge.service
SNIP=/etc/nginx/snippets/ape-channel-bridge.conf
SITE=/etc/nginx/sites-enabled/default

log() { echo "[ape-channel-bridge] $*"; }
[ "$(id -u)" = 0 ] || { echo "root required" >&2; exit 1; }

systemctl disable --now ape-channel-bridge.service 2>/dev/null || true
rm -f "$UNIT"
systemctl daemon-reload

if [ -f "$SITE" ] && grep -q 'snippets/ape-channel-bridge.conf' "$SITE"; then
  python3 - "$SITE" <<'PY'
import sys
path = sys.argv[1]
src = open(path, encoding="utf-8").read()
line = "    include snippets/ape-channel-bridge.conf;\n"
if line in src:
    open(path, "w", encoding="utf-8").write(src.replace(line, "", 1))
PY
fi
rm -f "$SNIP"
if nginx -t >/dev/null 2>&1; then
  systemctl reload nginx
  log "nginx reloaded without /ape/ch/"
else
  log "WARNING: nginx -t failed after rollback; inspect $SITE"
  exit 1
fi
log "rolled back (secrets kept in /etc/ape-channel-bridge.*)"
