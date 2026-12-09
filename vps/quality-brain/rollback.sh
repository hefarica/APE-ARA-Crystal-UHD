#!/usr/bin/env bash
# Remove the Quality Brain unit. Keeps its state and token ledger for inspection.
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then echo "root required" >&2; exit 1; fi
systemctl disable --now ape-quality-brain.service 2>/dev/null || true
rm -f /etc/systemd/system/ape-quality-brain.service
systemctl daemon-reload
echo "ape-quality-brain removed; state kept at /var/lib/ape-ott-api/brain-state.json"
