#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# activate-r2.sh — envoltorio ÚNICO de activación de la proyección (A0, 2026-12-09)
#
# POR QUÉ EXISTE
#   El P0 B4/C3 (auditoría r1/t22) exige activar ya, pero el VPS no tiene CI/CD
#   para vps/projection. Este envoltorio es el único punto de entrada: hace lo
#   mismo que hará el CI (recibos, idempotencia, verificación) con rollback
#   automático. Cuando exista CI, llamará a este mismo script y la ruta manual
#   desaparece.
#
# FASES (aborta en la primera que falle; F7 corre SIEMPRE)
#   F1 PRECHEQUEO    root, bash, systemd, disco, ficheros, unidad, gate
#   F2 RECIBO PREVIO sha256 de los 9 ficheros r2, playlist viva, gate, backup
#   F3 INSTALACIÓN   install.sh --activate (a log)
#   F4 IDEMPOTENCIA  segunda pasada; hashes instalados idénticos
#   F5 VERIFICACIÓN  gate [11] PASS + 4 cabeceras + smoke/latencia HTTP
#   F6 PUERTA ÓPTICA recibo externo (zap+captura); si falta → N/D
#   F7 CIERRE        receipt o rollback automático (F3/F5/F6 fallan)
#
# USO
#   activate-r2.sh --activate [--url URL] [--file PLAYLIST] [--optical RECEIPT]
#                   [--receipt PATH] [--log PATH]
#   Variables: APE_PLAYLIST_URL, APE_PLAYLIST_FILE, APE_OPTICAL_RECEIPT,
#              APE_ACTIVATION_RECEIPT, APE_ACTIVATION_LOG
#
# EXIT: 0 PASS · 3 N/D (sin óptica) · 4 ROLLED_BACK · 2 prechequeo/instalación
# ═══════════════════════════════════════════════════════════════════════════════
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
ACT=0
URL="${APE_PLAYLIST_URL:-}"
FILE="${APE_PLAYLIST_FILE:-}"
OPTICAL="${APE_OPTICAL_RECEIPT:-}"
RECEIPT="${APE_ACTIVATION_RECEIPT:-/var/lib/ape/projection-activation.json}"
LOG="${APE_ACTIVATION_LOG:-/var/log/ape-projection-activate.log}"
while [ $# -gt 0 ]; do
  case "$1" in
    --activate) ACT=1 ;;
    --url) URL="$2"; shift ;;
    --file) FILE="$2"; shift ;;
    --optical) OPTICAL="$2"; shift ;;
    --receipt) RECEIPT="$2"; shift ;;
    --log) LOG="$2"; shift ;;
    -h|--help) sed -n '1,60p' "$0"; exit 0 ;;
    *) echo "arg desconocido: $1" >&2; exit 2 ;;
  esac
  shift
done

mkdir -p "$(dirname "$LOG")" 2>/dev/null || true
exec > >(tee -a "$LOG") 2>&1

TS="$(date -u +%Y%m%dT%H%M%SZ)"
FAILED=""
ROLLED=""
GATE_BEFORE="N/D"
GATE_AFTER="N/D"
HEADERS="N/D"
LATENCY_MS="N/D"
OPTICAL_STATUS="N/D"
OPTICAL_REASON="sin recibo óptico"
HASHES="{}"
BACKUP_HASH="N/D"
FILES=(
  "AGENTS.md"
  "tests/test-projection-gate.py"
  "tools/projection/gate_projection.py"
  "vps/projection/README.md"
  "vps/projection/ape-light-post.sh"
  "vps/projection/ape-list-light.service.d/10-projection-post.conf"
  "vps/projection/install.sh"
  "vps/projection/patches/0001-gate-11-projection.patch"
  "vps/projection/patches/0004-projector-exthttp.patch"
  "vps/projection/legacy/ape-profile-project.js"
  "vps/projection/legacy/t32-dictum.json"
  "vps/projection/legacy/SHA256SUMS"
  "tests/test-projector-verified.py"
  "vps/projection/rollback.sh"
)
GATE_TOOL="$ROOT/tools/projection/gate_projection.py"
POST="$ROOT/vps/projection/ape-light-post.sh"
INSTALL="$ROOT/vps/projection/install.sh"
ROLLBACK="$ROOT/vps/projection/rollback.sh"
DROPIN="/etc/systemd/system/ape-list-light.service.d/10-projection-post.conf"
GATE11="/opt/ape-pulse/gate_ape_crystal_flow.sh"

log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
die() { local c="$1"; shift; log "FATAL[$c] $*"; exit "$c"; }

# ── F7: cierre (siempre). Rollback automático si F3/F5/F6 fallaron. ─────────
close_receipt() {
  local rc=$?
  if [ "$ACT" -eq 1 ] && [ -z "$ROLLED" ] && [ -n "$FAILED" ]; then
    log "F7: fallo en fase(s) $FAILED → rollback automático"
    if [ -x "$ROLLBACK" ] || [ -f "$ROLLBACK" ]; then
      bash "$ROLLBACK" >>"$LOG" 2>&1; local rb=$?
      [ "$rb" -eq 0 ] && ROLLED="si" || ROLLED="parcial($rb)"
    else
      ROLLED="sin-rollback"
    fi
    local g
    g=$(python3 "$GATE_TOOL" --file "$FILE" --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin).get("status","N/D"))' 2>/dev/null || echo N/D)
    [ "$g" = "PASS" ] || log "F7: el rollback no devolvió el gate a PASS ($g); requiere atención manual"
  fi
  mkdir -p "$(dirname "$RECEIPT")" 2>/dev/null || true
  python3 - "$RECEIPT" "$TS" "$ROOT" "$FILE" "$URL" "$GATE_BEFORE" "$GATE_AFTER" \
    "$HEADERS" "$LATENCY_MS" "$OPTICAL_STATUS" "$OPTICAL_REASON" "$FAILED" "$ROLLED" \
    "$HASHES" "$BACKUP_HASH" "$rc" <<'PY' 2>/dev/null || true
import json, sys
(path, ts, root, playlist, url, gate_before, gate_after, headers, latency,
 optical, optical_reason, failed, rolled, hashes, backup, rc) = sys.argv[1:17]
try: hashes = json.loads(hashes)
except Exception: hashes = {}
status = "ROLLED_BACK" if rolled else ("N/D" if failed else ("N/D" if optical == "N/D" else "PASS"))
doc = {
  "schema": "ape.projection.activation/1",
  "at": ts,
  "root": root,
  "exception": "docs/EXCEPCION-A0-2026-12-09.md",
  "playlist": playlist,
  "url": url or None,
  "gate_before": gate_before,
  "gate_after": gate_after,
  "headers": headers,
  "latency_ms": latency,
  "optical": {"status": optical, "reason": optical_reason},
  "hashes": hashes,
  "backup": backup,
  "failed_phases": [x for x in failed.split(",") if x],
  "rolled_back": rolled or None,
  "status": status,
  "exit": int(rc) if str(rc).lstrip("-").isdigit() else None,
}
open(path, "w", encoding="utf-8").write(json.dumps(doc, sort_keys=True, ensure_ascii=False) + "\n")
print("activation-receipt: %s" % path)
PY
  log "F7: receipt=$RECEIPT status=${ROLLED:+ROLLED_BACK}${ROLLED:-ok} failed=${FAILED:-none}"
}
trap close_receipt EXIT

log "═══ F1 PRECHEQUEO ═══"
[ "$(id -u)" -eq 0 ] || die 2 "root requerido"
[ -f "$INSTALL" ] || die 2 "falta $INSTALL"
[ -f "$ROLLBACK" ] || die 2 "falta $ROLLBACK"
[ -f "$GATE_TOOL" ] || die 2 "falta $GATE_TOOL"
[ -f "$POST" ] || die 2 "falta $POST"
command -v python3 >/dev/null || die 2 "python3 requerido"
command -v systemctl >/dev/null || die 2 "systemctl requerido"
command -v curl >/dev/null || die 2 "curl requerido (F5)"
[ -x /bin/bash ] && [ "${BASH_VERSINFO[0]}" -ge 4 ] || die 2 "bash >= 4 requerido"
df -Pk /opt /etc /var >/dev/null 2>&1 || die 2 "no se pudo leer disco"
[ -f "$DROPIN" ] && log "drop-in previo presente (se respaldará)" || log "drop-in previo ausente"
systemctl cat ape-list-light.service >/dev/null 2>&1 || die 2 "unidad ape-list-light.service ausente"
log "F1 OK (root, bash, systemd, disco, ficheros)"

log "═══ F2 RECIBO PREVIO ═══"
for f in "${FILES[@]}"; do
  [ -f "$ROOT/$f" ] || die 2 "falta fichero r2: $f"
  sha=$(sha256sum "$ROOT/$f" | awk '{print $1}')
  HASHES=$(HASHES="$HASHES" F="$f" S="$sha" python3 -c 'import json,os;d=json.loads(os.environ["HASHES"]);d[os.environ["F"]]=os.environ["S"];print(json.dumps(d,sort_keys=True))')
done
if [ -f "$ROOT/vps/projection/manifest.sha256" ]; then
  ( cd "$ROOT" && sha256sum -c vps/projection/manifest.sha256 ) >>"$LOG" 2>&1 \
    || die 2 "manifiesto r2 no coincide (¿edición no versionada de vps/projection?)"
  log "manifiesto r2: 9/9 hashes OK"
fi
if [ -z "$FILE" ]; then
  FILE=$(APE_LISTS_DIR="${APE_LISTS_DIR:-/var/www/lists}" python3 "$GATE_TOOL" --dir "${APE_LISTS_DIR:-/var/www/lists}" --json 2>/dev/null | python3 -c 'import json,sys
try: print(json.load(sys.stdin).get("file") or "")
except Exception: print("")' 2>/dev/null)
fi
[ -n "$FILE" ] || die 2 "sin proyección *_CABLEADA_LIGHT.m3u8 (--file/APE_PLAYLIST_FILE)"
[ -r "$FILE" ] || die 2 "proyección ilegible: $FILE"
# [t31] mapeo URL -> fichero: si se pasa --url, su fichero DEBE ser el artefacto que
# se va a tocar; si no, la cabecera se quedaria en otra copia (bug de la F3 de A0).
if [ -n "$URL" ]; then
  URL_NAME="${URL%%\?*}"; URL_NAME="${URL_NAME##*/}"
  case "$URL_NAME" in
    ''|*/*) die 2 "URL sin nombre de fichero: $URL" ;;
  esac
  URL_FILE="${APE_LISTS_DIR:-/var/www/lists}/$URL_NAME"
  if [ "$(readlink -f "$URL_FILE" 2>/dev/null)" != "$(readlink -f "$FILE")" ]; then
    die 2 "la URL no corresponde al artefacto: $URL -> $URL_FILE != $FILE"
  fi
  log "F2 mapeo URL OK: $URL -> $FILE"
fi
GATE_BEFORE=$(python3 "$GATE_TOOL" --file "$FILE" --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin).get("status","N/D"))' 2>/dev/null || echo N/D)
KIND=$(python3 "$GATE_TOOL" --file "$FILE" --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin).get("kind","UNKNOWN"))' 2>/dev/null || echo UNKNOWN)
PLAYLIST_SHA=$(sha256sum "$FILE" | awk '{print $1}')
BACKUP_DIR="/var/backups/ape-projection-$TS"
mkdir -p "$BACKUP_DIR" || die 2 "no se pudo crear backup $BACKUP_DIR"
cp -a "$DROPIN" "$BACKUP_DIR/" 2>/dev/null || true
cp -a "$GATE11" "$BACKUP_DIR/" 2>/dev/null || true
BACKUP_HASH=$(sha256sum "$BACKUP_DIR"/* 2>/dev/null | sha256sum | awk '{print $1}')
log "F2 OK playlist=$FILE sha256=$PLAYLIST_SHA gate_before=$GATE_BEFORE backup=$BACKUP_DIR/$BACKUP_HASH"
[ "$ACT" -eq 1 ] || { log "F2 sin --activate: solo prechequeo/recibo"; exit 0; }

log "═══ F3 INSTALACIÓN ═══"
if ! bash "$INSTALL" --activate >>"$LOG" 2>&1; then FAILED="F3"; die 2 "install.sh --activate falló (ver log)"; fi
log "F3 OK"

log "═══ F4 IDEMPOTENCIA ═══"
h1=$(sha256sum /opt/ape-pulse/gate_projection.py /opt/ape-pulse/ape-light-post.sh "$DROPIN" 2>/dev/null | sha256sum | awk '{print $1}')
if ! bash "$INSTALL" >>"$LOG" 2>&1; then FAILED="F4"; die 4 "segunda pasada falló"; fi
h2=$(sha256sum /opt/ape-pulse/gate_projection.py /opt/ape-pulse/ape-light-post.sh "$DROPIN" 2>/dev/null | sha256sum | awk '{print $1}')
[ "$h1" = "$h2" ] || { FAILED="F4"; die 4 "idempotencia rota: $h1 != $h2"; }
log "F4 OK hashes=$h1"

log "═══ F5 VERIFICACIÓN ═══"
GATE_AFTER=$(python3 "$GATE_TOOL" --file "$FILE" --json 2>/dev/null | python3 -c 'import json,sys;print(json.load(sys.stdin).get("status","N/D"))' 2>/dev/null || echo N/D)
[ "$GATE_AFTER" = "PASS" ] || { FAILED="F5"; die 4 "gate [11] no PASS: $GATE_AFTER"; }
if [ -n "$URL" ]; then
  # [t31] Las 4 "cabeceras" son LINEAS del m3u8 (#EXT-X-APE-...), no cabeceras HTTP:
  # nginx no emite X-APE-{PROFILE-TEMPLATE,LAB-METADATA,GOVERNANCE,ENGINE} (medido).
  # Se exige lo que el artefacto tiene por contrato: gov/eng/lab siempre; tpl solo
  # en PLACEHOLDER (en LIGHT es N/D declarado: el proyector no verifica).
  GATE_JSON=$(python3 "$GATE_TOOL" --file "$FILE" --json 2>/dev/null || true)
  GOV=$(printf '%s' "$GATE_JSON" | python3 -c 'import json,sys;print(json.load(sys.stdin)["headers"]["governance"])' 2>/dev/null || echo 0)
  ENG=$(printf '%s' "$GATE_JSON" | python3 -c 'import json,sys;print(json.load(sys.stdin)["headers"]["engine"])' 2>/dev/null || echo 0)
  LAB=$(printf '%s' "$GATE_JSON" | python3 -c 'import json,sys;print(json.load(sys.stdin)["headers"]["lab_metadata"])' 2>/dev/null || echo 0)
  REQ=3; OKN=0
  if [ "${GOV:-0}" -ge 1 ] 2>/dev/null; then OKN=$((OKN+1)); else FAILED="F5"; die 4 "governance ausente (gate headers)"; fi
  if [ "${ENG:-0}" -ge 1 ] 2>/dev/null; then OKN=$((OKN+1)); else FAILED="F5"; die 4 "engine ausente (gate headers)"; fi
  if [ "${LAB:-0}" -ge 1 ] 2>/dev/null; then OKN=$((OKN+1)); else FAILED="F5"; die 4 "lab-metadata ausente (gate headers)"; fi
  if [ "$KIND" = "PLACEHOLDER" ]; then
    REQ=4
    TPL=$(printf '%s' "$GATE_JSON" | python3 -c 'import json,sys;print(json.load(sys.stdin)["headers"]["profile_template"])' 2>/dev/null || echo 0)
    if [ "${TPL:-0}" -ge 1 ] 2>/dev/null; then OKN=$((OKN+1)); else FAILED="F5"; die 4 "profile-template ausente (placeholder)"; fi
  elif [ "$KIND" = "LIGHT" ]; then
    log "F5 tpl=N/D declarado para LIGHT (no es proyeccion pura de su origen; ver t32-dictum.json)"
  fi
  LAT_START=$(date +%s%3N)
  curl -sS -o /dev/null --max-time 15 "$URL" 2>/dev/null || { FAILED="F5"; die 4 "smoke HTTP falló: $URL"; }
  LAT_END=$(date +%s%3N)
  LATENCY_MS=$((LAT_END - LAT_START))
  HEADERS="$OKN/$REQ"
  log "F5 OK gate=PASS lineas=$HEADERS kind=$KIND latency_ms=$LATENCY_MS"
else
  HEADERS="N/D(sin --url)"
  log "F5 gate=PASS; cabeceras N/D (sin --url): la activación no podrá declararse PASS"
  FAILED="F5-URL"
  die 3 "F5 requiere --url para verificar las 4 cabeceras"
fi

log "═══ F6 PUERTA ÓPTICA ═══"
if [ -n "$OPTICAL" ] && [ -f "$OPTICAL" ]; then
  OPTICAL_STATUS=$(python3 - "$OPTICAL" <<'PY' 2>/dev/null || echo N/D
import json,sys
try:
    d=json.load(open(sys.argv[1]))
    print(d.get("status") or d.get("verdict") or "N/D")
except Exception:
    print("N/D")
PY
)
  [ "$OPTICAL_STATUS" = "PASS" ] && log "F6 PASS ($OPTICAL)" || { OPTICAL_REASON="recibo óptico no PASS"; FAILED="F6"; die 3 "óptica no PASS: $OPTICAL_STATUS"; }
else
  OPTICAL_STATUS="N/D"; OPTICAL_REASON="sin captura óptica (F6)"
  log "F6 N/D: sin recibo óptico; la activación queda N/D (gate verde no basta)"
  die 3 "F6 N/D: sin captura óptica"
fi

log "F7 CIERRE: PASS (gate verde + 4 cabeceras + óptica PASS)"
exit 0
