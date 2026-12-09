#!/usr/bin/env bash
# Install the APE Quality Brain service. Idempotent; removes nothing but its unit.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
if [ "$(id -u)" -ne 0 ]; then echo "root required" >&2; exit 1; fi
if [ ! -f "$ROOT/server/quality_brain.py" ] || [ ! -f "$ROOT/server/quality_brain_service.py" ]; then
  echo "brain sources missing under $ROOT/server" >&2; exit 1
fi
install -d -m 0700 /var/lib/ape-quality-brain
install -m 0644 "$ROOT/vps/quality-brain/ape-quality-brain.service" /etc/systemd/system/ape-quality-brain.service
systemctl daemon-reload
systemctl enable ape-quality-brain.service >/dev/null
systemctl restart ape-quality-brain.service
for _ in $(seq 1 30); do
  if [ -s /var/lib/ape-ott-api/brain-state.json ]; then break; fi
  sleep 0.5
done
python3 - "$@" <<'PY'
import json, sys, time
path = "/var/lib/ape-ott-api/brain-state.json"
try:
    doc = json.load(open(path, encoding="utf-8"))
except (OSError, ValueError) as exc:
    raise SystemExit(f"BRAIN FAIL state: {type(exc).__name__}")
if doc.get("schema") != "ape.brain.state/1":
    raise SystemExit("BRAIN FAIL schema")
advice = doc.get("advice") or {}
if advice.get("decision") not in (
        "HOLD", "OBSERVE", "RAISE_BUFFER", "RETRY_BACKOFF", "FAILOVER_TS",
        "FAILOVER_SOURCE", "DOWNGRADE_PROFILE", "RECOVER_ZAP",
        "HOLD_AUDIO_ROUTE", "HOLD_NATIVE", "SURFACE_ERROR", "TRIAGE"):
    raise SystemExit("BRAIN FAIL decision")
if time.time() - int(doc.get("at_unix", 0)) > 60:
    raise SystemExit("BRAIN FAIL stale")
budget = doc.get("budget") or {}
print("BRAIN OK", advice.get("decision"), advice.get("reason_code"),
      "llm", (doc.get("llm") or {}).get("enabled"),
      "remaining_tokens", budget.get("remaining_tokens"))
PY
systemctl --no-pager --lines=5 status ape-quality-brain.service | head -12
