#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# ape-light-post.sh — post-paso de la proyeccion OTT (r2, 2026-12-09)
#
# POR QUE EXISTE (medido en r1/t22, B4/C3)
#   `ape-list-light.service` pasaba a `ape-light-sync-image-module.sh` un nombre
#   con epoch hardcodeado (`APE_LISTA_1794100720046_CABLEADA_LIGHT.m3u8`) que el
#   productor dejo de escribir (`ape-list-light.sh:83` produce
#   `ape_jit_latest_CABLEADA_LIGHT.m3u8`). El post-paso moria con
#   `FATAL[2] no hay lista LIGHT legible` cada 5 min, la unidad quedaba en
#   `failed` y la proyeccion servida se quedaba SIN las 4 cabeceras
#   (GOVERNANCE, ENGINE, LAB-METADATA, PROFILE-TEMPLATE).
#
# QUE HACE
#   1) resuelve la proyeccion ACTUAL (arg > APE_LIGHT_FILE > la mas reciente
#      `*_CABLEADA_LIGHT.m3u8` del directorio; nunca un nombre con epoch fijo);
#   2) en modo apply, llama al inyector legacy con ESA ruta explicita;
#   3) VERIFICA con `gate_projection.py` (tags + 4 cabeceras + frescura) y
#      devuelve su codigo: la unidad falla si la proyeccion no queda completa;
#   4) deja recibo atomico en /var/lib/ape/projection-post.json.
#
# MODO --check: no inyecta y NO escribe recibo; solo resuelve y verifica.
#
# USO
#   ape-light-post.sh [--check] [ruta_proyeccion]
#   APE_LISTS_DIR (def /var/www/lists) · APE_LIGHT_FILE · APE_SYNC_SCRIPT
#   APE_GATE_PROJECTION (def /opt/ape-pulse/gate_projection.py)
#   APE_POST_RECEIPT (def /var/lib/ape/projection-post.json)
#
# EXIT: 0 PASS · 1 la proyeccion no cumple el invariante · 2 sin proyeccion /
#       inyector ausente o fallido.
# ═══════════════════════════════════════════════════════════════════════════════
set -uo pipefail

LISTS="${APE_LISTS_DIR:-/var/www/lists}"
SYNC="${APE_SYNC_SCRIPT:-/opt/ape-pulse/ape-light-sync-image-module.sh}"
GATE="${APE_GATE_PROJECTION:-/opt/ape-pulse/gate_projection.py}"
RECEIPT="${APE_POST_RECEIPT:-/var/lib/ape/projection-post.json}"
LOG="${APE_POST_LOG:-/var/log/ape-light-post.log}"

MODE=apply
if [ "${1:-}" = "--check" ]; then MODE=check; shift; fi
TARGET="${1:-${APE_LIGHT_FILE:-}}"

log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a "$LOG" >&2; }
die() { local code="$1"; shift; log "FATAL[$code] $*"; exit "$code"; }

[ -r "$GATE" ] || die 2 "no existe el gate $GATE"
command -v python3 >/dev/null 2>&1 || die 2 "python3 no disponible"

# ── 1. resolver la proyeccion actual (el gate es la unica fuente de la regla) ──
if [ -z "$TARGET" ]; then
  TARGET=$(APE_LISTS_DIR="$LISTS" python3 "$GATE" --dir "$LISTS" --json 2>/dev/null \
    | python3 -c 'import json,sys
try: print(json.load(sys.stdin).get("file") or "")
except Exception: print("")' 2>/dev/null)
fi
[ -n "$TARGET" ] || die 2 "sin proyeccion *_CABLEADA_LIGHT.m3u8 en $LISTS"
[ -r "$TARGET" ] || die 2 "proyeccion ilegible: $TARGET"
log "modo=$MODE proyeccion=$(basename "$TARGET")"

# ── 2. inyectar gobierno/plantillas/plan Prisma (solo en apply) ────────────────
SYNC_RC=0
if [ "$MODE" = apply ]; then
  [ -r "$SYNC" ] || die 2 "no existe el inyector $SYNC"
  bash "$SYNC" "$TARGET" || SYNC_RC=$?
  if [ "$SYNC_RC" -ne 0 ]; then
    # fail-closed: el inyector ya no publica a medias; se declara y se sale
    log "FATAL[$SYNC_RC] el inyector fallo; la proyeccion NO se declara buena"
    write_receipt_error=1
  fi
fi

# ── 3. verificar el invariante completo ───────────────────────────────────────
GATE_OUT=$(python3 "$GATE" --file "$TARGET" --json 2>/dev/null); GATE_RC=$?
[ -n "$GATE_OUT" ] || GATE_OUT='{"status":"N/D","summary":"gate sin salida"}'

if [ "${write_receipt_error:-0}" -eq 1 ] && [ "$GATE_RC" -eq 0 ]; then
  GATE_RC=4   # el inyector fallo aunque el fichero quedo bien: no es exito
fi

# ── 4. recibo atomico (nunca en --check) ──────────────────────────────────────
if [ "$MODE" = apply ]; then
  mkdir -p "$(dirname "$RECEIPT")" 2>/dev/null || true
  TMP=$(mktemp "${RECEIPT}.tmp.XXXXXX" 2>/dev/null) || TMP=""
  if [ -n "$TMP" ]; then
    python3 - "$TMP" "$TARGET" "$MODE" "$GATE_RC" "$SYNC_RC" "$GATE_OUT" <<'PY' 2>/dev/null || true
import json, sys, time
path, target, mode, gate_rc, sync_rc, gate_out = sys.argv[1:7]
try:
    gate = json.loads(gate_out)
except Exception:
    gate = {"status": "N/D", "summary": "gate output invalido"}
doc = {"schema": "ape.projection.post/1", "at_unix": int(time.time()),
       "mode": mode, "file": target, "gate_exit": int(gate_rc),
       "sync_exit": int(sync_rc), "gate": gate}
open(path, "w", encoding="utf-8").write(json.dumps(doc, sort_keys=True, ensure_ascii=False) + "\n")
PY
    chmod 0640 "$TMP" 2>/dev/null || true
    mv -f "$TMP" "$RECEIPT" 2>/dev/null || rm -f "$TMP"
  fi
fi

printf '%s\n' "$GATE_OUT" | python3 -c 'import json,sys
try: d=json.load(sys.stdin)
except Exception: d={}
print("ape-light-post: %s %s" % (d.get("status","N/D"), d.get("summary","")))' 2>/dev/null || true

exit "$GATE_RC"
