#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# ape-light-post.sh — post-paso de la proyeccion OTT (r2 · corregido en t31)
#
# QUE CAMBIA EN t31 (activacion A0 fallida en F3)
#   1) El objetivo ya NO es "la *_CABLEADA_LIGHT.m3u8 mas reciente": se resuelve el
#      FICHERO SERVIDO (mapeo URL -> fichero): $1 > APE_SERVED_FILE/APE_LIGHT_FILE >
#      APE_SERVED_URL (/lists/<n> -> <LISTS>/<n>) > streamlink.m3u8 >
#      ape_jit_latest_CABLEADA_LIGHT.m3u8 > la mas reciente. El bug era elegir una
#      copia con otra fecha que la URL publica.
#   2) NO se ejecuta el proyector de plantillas: `ape-profile-project.js` mide
#      `reconstruccion_no_coincide` (exit 5) sobre la LIGHT de los dos pipelines
#      (medido en t31; corregido en t32: el proyector verifica su flujo canonico, pero
#      la LIGHT de pipeline 1 no es proyeccion pura de su origen y no puede verificar).
#      Inyectar sus plantillas seria metadata no verificada. `tpl` queda N/D declarado
#      para la LIGHT; el PLACEHOLDER de `list-publish.php` si exige plantillas.
#   3) El inyector legacy (ape-light-sync-image-module.sh) se sigue usando TAL CUAL,
#      con la ruta explicita; el criterio del gate es el del artefacto.
#
# MODOS
#   ape-light-post.sh [--check] [ruta]
#     --check  resuelve y verifica (NO inyecta, NO escribe recibo)
#     apply    inyecta gov/eng/lab si faltan, verifica y deja recibo atomico
#
# EXIT: 0 PASS · 1 el artefacto no cumple su contrato · 2 sin artefacto / inyector
# ═══════════════════════════════════════════════════════════════════════════════
set -uo pipefail

PULSE="${APE_PULSE_DIR:-/opt/ape-pulse}"
SANDBOX="${APE_SANDBOX:-0}"
LISTS="${APE_LISTS_DIR:-/var/www/lists}"
SYNC="${APE_SYNC_SCRIPT:-$PULSE/ape-light-sync-image-module.sh}"
GATE="${APE_GATE_PROJECTION:-$PULSE/gate_projection.py}"
# [t35] en sandbox no se escribe en /var: recibo y log van al temporal
if [ "$SANDBOX" = 1 ]; then
  RECEIPT="${APE_POST_RECEIPT:-${APE_BACKUPS_DIR:-/tmp}/projection-post.json}"
  LOG="${APE_POST_LOG:-${APE_BACKUPS_DIR:-/tmp}/ape-light-post.log}"
else
  RECEIPT="${APE_POST_RECEIPT:-/var/lib/ape/projection-post.json}"
  LOG="${APE_POST_LOG:-/var/log/ape-light-post.log}"
fi

MODE=apply
if [ "${1:-}" = "--check" ]; then MODE=check; shift; fi
TARGET="${1:-${APE_SERVED_FILE:-${APE_LIGHT_FILE:-}}}"
RESOLVED_FROM="arg"

log() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a "$LOG" >&2; }
die() { local code="$1"; shift; log "FATAL[$code] $*"; exit "$code"; }

[ -r "$GATE" ] || die 2 "no existe el gate $GATE"
command -v python3 >/dev/null 2>&1 || die 2 "python3 no disponible"

# ── 1. mapeo URL servida -> fichero, sin adivinar ────────────────────────────
if [ -z "$TARGET" ] && [ -n "${APE_SERVED_URL:-}" ]; then
  name="${APE_SERVED_URL%%\?*}"; name="${name##*/}"
  case "$name" in
    ''|*/*) die 2 "APE_SERVED_URL no tiene nombre de fichero: $APE_SERVED_URL" ;;
  esac
  TARGET="$LISTS/$name"; RESOLVED_FROM="APE_SERVED_URL"
fi
if [ -z "$TARGET" ]; then
  TARGET=$(APE_LISTS_DIR="$LISTS" python3 "$GATE" --dir "$LISTS" --json 2>/dev/null \
    | python3 -c 'import json,sys
try: print(json.load(sys.stdin).get("file") or "")
except Exception: print("")' 2>/dev/null)
  RESOLVED_FROM="gate(resolve)"
fi
[ -n "$TARGET" ] || die 2 "sin artefacto servido (APE_SERVED_URL/APE_SERVED_FILE)"
[ -e "$TARGET" ] || die 2 "el fichero servido no existe: $TARGET"
# [t31] Si el artefacto servido es un enlace (streamlink.m3u8 -> placeholder), se
# inyecta en el DESTINO: el inyector hace `mv` y sustituiria el enlace por un fichero.
SERVED_LINK=""
if [ -L "$TARGET" ]; then
  SERVED_LINK="$TARGET"
  TARGET="$(readlink -f "$TARGET")" || die 2 "enlace servido roto: $SERVED_LINK"
fi
log "modo=$MODE objetivo=$(basename "$TARGET") origen=$RESOLVED_FROM${SERVED_LINK:+ enlace=$SERVED_LINK}"

gate_json() { python3 "$GATE" --file "$TARGET" --json 2>/dev/null; }
field() { gate_json | python3 -c "import json,sys
try: print(json.load(sys.stdin).get('$1') or '')
except Exception: print('')" 2>/dev/null; }
KIND="$(field kind)"; [ -n "$KIND" ] || KIND=UNKNOWN

# ── 2. inyectar gobierno/ENGINE/plan Prisma (solo en apply y si faltan) ─────
SYNC_RC=0
if [ "$MODE" = apply ]; then
  need=0
  for tag in '#EXT-X-APE-GOVERNANCE:' '#EXT-X-APE-ENGINE:' '#EXT-X-APE-LAB-METADATA:'; do
    grep -q "^$tag" "$TARGET" 2>/dev/null || need=1
  done
  if [ "$need" -eq 1 ]; then
    [ -r "$SYNC" ] || die 2 "no existe el inyector $SYNC"
    bash "$SYNC" "$TARGET" || SYNC_RC=$?
    [ "$SYNC_RC" -eq 0 ] || log "FATAL[$SYNC_RC] el inyector fallo; no se declara bueno"
  else
    log "sin cambios: gov/eng/lab ya presentes"
  fi
fi

# ── 3. verificar contra el contrato del tipo de artefacto ────────────────────
GATE_OUT=$(gate_json); GATE_RC=$?
[ -n "$GATE_OUT" ] || GATE_OUT='{"status":"N/D","summary":"gate sin salida","kind":"UNKNOWN"}'
if [ "$SYNC_RC" -ne 0 ] && [ "$GATE_RC" -eq 0 ]; then GATE_RC=4; fi

# ── 4. recibo atomico (nunca en --check) ─────────────────────────────────────
if [ "$MODE" = apply ]; then
  mkdir -p "$(dirname "$RECEIPT")" 2>/dev/null || true
  TMP=$(mktemp "${RECEIPT}.tmp.XXXXXX" 2>/dev/null) || TMP=""
  if [ -n "$TMP" ]; then
    python3 - "$TMP" "$TARGET" "$KIND" "$MODE" "$RESOLVED_FROM" "$GATE_RC" "$SYNC_RC" "$GATE_OUT" "$SERVED_LINK" <<'PY' 2>/dev/null || true
import json, sys, time
path, target, kind, mode, source, gate_rc, sync_rc, gate_out, served_link = sys.argv[1:10]
try:
    gate = json.loads(gate_out)
except Exception:
    gate = {"status": "N/D", "summary": "gate output invalido"}
doc = {"schema": "ape.projection.post/1", "at_unix": int(time.time()),
       "mode": mode, "file": target, "kind": kind, "resolved_from": source,
       "served_link": served_link or None,
       "gate_exit": int(gate_rc), "sync_exit": int(sync_rc), "gate": gate}
open(path, "w", encoding="utf-8").write(json.dumps(doc, sort_keys=True, ensure_ascii=False) + "\n")
PY
    chmod 0640 "$TMP" 2>/dev/null || true
    mv -f "$TMP" "$RECEIPT" 2>/dev/null || rm -f "$TMP"
  fi
fi

printf '%s\n' "$GATE_OUT" | python3 -c 'import json,sys
try: d=json.load(sys.stdin)
except Exception: d={}
print("ape-light-post: %s [%s] %s" % (d.get("status","N/D"), d.get("kind","?"), d.get("summary","")))' 2>/dev/null || true

exit "$GATE_RC"
