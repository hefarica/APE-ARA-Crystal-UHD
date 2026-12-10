#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# r2 · Instalador del post-paso de proyeccion y del gate [11] ampliado.
#
# QUE CAMBIA EN EL VPS (solo ficheros; no toca generador ni listas de proveedor)
#   1) /opt/ape-pulse/gate_projection.py        (desde tools/projection/, r2)
#   2) /opt/ape-pulse/ape-light-post.sh         (wrapper, r2)
#   3) /etc/systemd/system/ape-list-light.service.d/10-projection-post.conf
#      (resetea ExecStartPost: fuera el nombre con epoch)
#   4) parche de /opt/ape-pulse/gate_ape_crystal_flow.sh ([11] delega en el modulo)
#
# IDEMPOTENTE: instalar dos veces deja lo mismo (el parche se detecta por marcador).
# NO arranca ni reinicia servicios: un `daemon-reload` es imprescindible para que el
# drop-in exista, y nada mas.
#
#   bash vps/projection/install.sh              instala y verifica cableado + --check
#   bash vps/projection/install.sh --activate   ademas: UNA pasada de la unidad
#                                               (productor + post) y verificacion
#
# ROLLBACK: vps/projection/rollback.sh (restaura unit/gate y retira herramientas).
# ═══════════════════════════════════════════════════════════════════════════════
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
if [ "${APE_SANDBOX:-0}" != 1 ] && [ "$(id -u)" -ne 0 ]; then
  echo "root required (APE_SANDBOX=1 solo para el arnes de fixture)" >&2; exit 1; fi

TS="$(date -u +%Y%m%dT%H%M%SZ)"
# [t35] mismas rutas parametrizables que el envoltorio (defaults de produccion)
PULSE="${APE_PULSE_DIR:-/opt/ape-pulse}"
SYSTEMD="${APE_SYSTEMD_DIR:-/etc/systemd/system}"
BACKUPS="${APE_BACKUPS_DIR:-/var/backups}"
LISTS="${APE_LISTS_DIR:-/var/www/lists}"
SANDBOX="${APE_SANDBOX:-0}"
BACKUP="$BACKUPS/ape-projection-$TS"
GATE_TOOL="$PULSE/gate_projection.py"
POST="$PULSE/ape-light-post.sh"
GATE="$PULSE/gate_ape_crystal_flow.sh"
# [t32] proyector de plantillas: su falsa invariante (exthttp==extinf) hacia que
# rechazara listas sin EXTHTTP aunque el cuerpo se reconstruyera byte a byte.
PROJECTOR="$PULSE/ape-profile-project.js"
DROPIN_DIR="$SYSTEMD/ape-list-light.service.d"
DROPIN="$DROPIN_DIR/10-projection-post.conf"
PATCH="$ROOT/vps/projection/patches/0001-gate-11-projection.patch"
PATCH_PROJ="$ROOT/vps/projection/patches/0004-projector-exthttp.patch"
SUMS="$ROOT/vps/projection/legacy/SHA256SUMS"

for file in "$ROOT/tools/projection/gate_projection.py" \
            "$ROOT/vps/projection/ape-light-post.sh" \
            "$ROOT/vps/projection/ape-list-light.service.d/10-projection-post.conf" \
            "$PATCH" "$PATCH_PROJ" "$SUMS"; do
  [ -f "$file" ] || { echo "falta $file" >&2; exit 1; }
done
command -v python3 >/dev/null 2>&1 || { echo "python3 requerido" >&2; exit 1; }
if [ "$SANDBOX" != 1 ]; then
  command -v systemctl >/dev/null 2>&1 || { echo "systemctl requerido" >&2; exit 1; }
fi

verify_hash() { # path, nombre_en_SHA256SUMS
  local path="$1" name="$2" want got
  want="$(grep -E "  ${name}\$" "$SUMS" | awk '{print $1}')"
  [ -n "$want" ] || { echo "SHA256SUMS sin $name" >&2; exit 1; }
  got="$(sha256sum "$path" | awk '{print $1}')"
  if [ "$want" != "$got" ]; then
    echo "BASE CAMBIO: $path (esperado $want, medido $got)" >&2
    echo "  regenerar vps/projection/patches/0004-projector-exthttp.patch" >&2
    exit 2
  fi
}

install -d -m 0700 "$BACKUP"
install -d -m 0755 "$PULSE" "$DROPIN_DIR"

# 1) herramientas (una sola fuente: el repo)
install -m 0644 "$ROOT/tools/projection/gate_projection.py" "$GATE_TOOL"
install -m 0755 "$ROOT/vps/projection/ape-light-post.sh" "$POST"

# 1b) [t32] proyector: corregir la falsa invariante, verificada contra su base
if [ ! -f "$PROJECTOR" ]; then
  echo "AVISO: $PROJECTOR no existe; solo se instala el lado proyeccion" >&2
elif grep -q 't32 2026-12-09' "$PROJECTOR"; then
  echo "proyector: ya parcheado (t32)"
else
  command -v patch >/dev/null 2>&1 || { echo "patch requerido para el proyector" >&2; exit 1; }
  verify_hash "$PROJECTOR" ape-profile-project.js
  cp -a "$PROJECTOR" "$BACKUP/ape-profile-project.js"
  patch -p1 -d / --forward --batch --no-backup-if-mismatch < "$PATCH_PROJ"
  command -v node >/dev/null 2>&1 && { node --check "$PROJECTOR" || { echo "proyector parcheado NO es JS valido" >&2; exit 1; }; }
  echo "proyector: parcheado (backup en $BACKUP/ape-profile-project.js)"
fi

# 2) drop-in del post-paso
if [ -f "$DROPIN" ]; then cp -a "$DROPIN" "$BACKUP/"; fi
install -m 0644 "$ROOT/vps/projection/ape-list-light.service.d/10-projection-post.conf" "$DROPIN"

# 3) gate [11]: delegacion en el modulo (idempotente por marcador)
if [ ! -f "$GATE" ]; then
  echo "AVISO: $GATE no existe; el drop-in y el wrapper siguen siendo validos" >&2
elif grep -q 'r2 2026-12-09' "$GATE"; then
  echo "gate [11]: ya parcheado (marcador r2 presente)"
else
  command -v patch >/dev/null 2>&1 || { echo "patch requerido para el gate" >&2; exit 1; }
  cp -a "$GATE" "$BACKUP/gate_ape_crystal_flow.sh"
  patch -p1 -d / --forward --batch --no-backup-if-mismatch < "$PATCH"
  echo "gate [11]: parcheado; backup en $BACKUP/gate_ape_crystal_flow.sh"
fi

# 4) systemd: solo recarga de unidades (necesaria para el drop-in)
if [ "$SANDBOX" != 1 ]; then systemctl daemon-reload; fi

# 5) verificacion del cableado y del wrapper (el --check es read-only)
if [ "$SANDBOX" = 1 ]; then
  ACT="$(cat "$DROPIN" 2>/dev/null | tr "\n" " ")"
else
  ACT="$(systemctl show -p ExecStartPost --value ape-list-light.service 2>/dev/null || true)"
fi
case "$ACT" in
  *ape-light-post.sh*) echo "WIRING OK: $ACT" ;;
  *) echo "WIRING FAIL: ExecStartPost='$ACT'" >&2; exit 1 ;;
esac
if "$POST" --check; then
  echo "INVARIANTE OK: la proyeccion actual ya cumple tags + 4 cabeceras"
  PENDING=0
else
  echo "INVARIANTE PENDIENTE: la proyeccion actual aun no cumple (lo corrige --activate)" >&2
  PENDING=1
fi

if [ "${1:-}" = "--activate" ]; then
  if [ "$SANDBOX" = 1 ]; then
    echo "SANDBOX: se omite systemctl start (el arnes ejecuta el post directamente)"
    APE_LISTS_DIR="$LISTS" APE_GATE_PROJECTION="$GATE_TOOL" APE_POST_RECEIPT="$BACKUPS/post-sandbox.json" APE_POST_LOG="$BACKUPS/post-sandbox.log" "$POST" || true
  else
    systemctl start ape-list-light.service
  fi
  "$POST" --check
  PENDING=0
fi

echo "backup: $BACKUP"
echo "siguiente: bash vps/projection/install.sh --activate   (o esperar al timer de ape-list-light)"
[ "$PENDING" = 0 ] || exit 3
