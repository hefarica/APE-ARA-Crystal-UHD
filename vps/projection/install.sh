#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# Instalador r2+r3 · post-paso de proyeccion, gate [11] con cabeceras y probes
# vivos (canary) en el watchdog y en el gate.
#
# CAMBIA EN EL VPS (solo ficheros; no toca generador, listas ni proveedor):
#   /opt/ape-pulse/gate_projection.py                      (r2)
#   /opt/ape-pulse/ape-light-post.sh                       (r2)
#   /etc/systemd/system/ape-list-light.service.d/10-projection-post.conf  (r2)
#   /opt/ape-pulse/gate_ape_crystal_flow.sh                (0001 r2 + 0003 r3 [4])
#   /opt/ape-pulse/ape-module-watchdog.sh                  (0002 r3)
#
# FAIL-CLOSED: antes de cada parche se verifica el sha256 del fichero base contra
# `vps/projection/legacy/SHA256SUMS` (incluido el gate ya parcheado por r2). Si el
# arbol cambio, se niega: hay que regenerar el parche contra los bytes nuevos.
# IDEMPOTENTE: cada parche se detecta por su marcador. NO arranca ni reinicia
# servicios: solo `daemon-reload`.
#
#   bash vps/projection/install.sh              instala + verifica (--check y watchdog --dry-run)
#   bash vps/projection/install.sh --activate   ademas: UNA pasada de ape-list-light
#
# ROLLBACK: vps/projection/rollback.sh
# ═══════════════════════════════════════════════════════════════════════════════
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
if [ "$(id -u)" -ne 0 ]; then echo "root required" >&2; exit 1; fi

TS="$(date -u +%Y%m%dT%H%M%SZ)"
BACKUP="/var/backups/ape-projection-$TS"
PULSE=/opt/ape-pulse
GATE_TOOL="$PULSE/gate_projection.py"
POST="$PULSE/ape-light-post.sh"
GATE="$PULSE/gate_ape_crystal_flow.sh"
WATCHDOG="$PULSE/ape-module-watchdog.sh"
DROPIN_DIR=/etc/systemd/system/ape-list-light.service.d
DROPIN="$DROPIN_DIR/10-projection-post.conf"
PATCH1="$ROOT/vps/projection/patches/0001-gate-11-projection.patch"
PATCH2="$ROOT/vps/projection/patches/0002-watchdog-probes.patch"
PATCH3="$ROOT/vps/projection/patches/0003-gate-4-canary.patch"
SUMS="$ROOT/vps/projection/legacy/SHA256SUMS"

for file in "$ROOT/tools/projection/gate_projection.py" \
            "$ROOT/vps/projection/ape-light-post.sh" \
            "$ROOT/vps/projection/ape-list-light.service.d/10-projection-post.conf" \
            "$PATCH1" "$PATCH2" "$PATCH3" "$SUMS"; do
  [ -f "$file" ] || { echo "falta $file" >&2; exit 1; }
done
command -v python3 >/dev/null 2>&1 || { echo "python3 requerido" >&2; exit 1; }
command -v systemctl >/dev/null 2>&1 || { echo "systemctl requerido" >&2; exit 1; }
command -v patch >/dev/null 2>&1 || { echo "patch requerido" >&2; exit 1; }

install -d -m 0700 "$BACKUP"
install -d -m 0755 "$PULSE" "$DROPIN_DIR"

verify_hash() { # path, nombre_en_SHA256SUMS
  local path="$1" name="$2" want got
  want="$(grep -E "  ${name}\$" "$SUMS" | awk '{print $1}')"
  [ -n "$want" ] || { echo "SHA256SUMS sin $name" >&2; exit 1; }
  got="$(sha256sum "$path" | awk '{print $1}')"
  if [ "$want" != "$got" ]; then
    echo "BASE CAMBIO: $path" >&2
    echo "  esperado $want" >&2
    echo "  medido   $got" >&2
    echo "  regenerar el parche contra los bytes nuevos antes de instalar" >&2
    exit 2
  fi
}

# ── 1. herramientas (una sola fuente: el repo) ────────────────────────────────
install -m 0644 "$ROOT/tools/projection/gate_projection.py" "$GATE_TOOL"
install -m 0755 "$ROOT/vps/projection/ape-light-post.sh" "$POST"

# ── 2. drop-in del post-paso ──────────────────────────────────────────────────
if [ -f "$DROPIN" ]; then cp -a "$DROPIN" "$BACKUP/"; fi
install -m 0644 "$ROOT/vps/projection/ape-list-light.service.d/10-projection-post.conf" "$DROPIN"

# ── 3. gate [11]: 0001 (r2) y despues 0003 (r3 [4]) ──────────────────────────
if [ ! -f "$GATE" ]; then
  echo "AVISO: $GATE no existe; solo se instala el lado proyeccion" >&2
else
  if grep -q 'r2 2026-12-09' "$GATE"; then
    echo "gate [11]: ya parcheado (r2)"
  else
    verify_hash "$GATE" gate_ape_crystal_flow.sh
    cp -a "$GATE" "$BACKUP/gate_ape_crystal_flow.sh"
    patch -p1 -d / --forward --batch --no-backup-if-mismatch < "$PATCH1"
    echo "gate [11]: parcheado (backup en $BACKUP)"
  fi
  if grep -q 'r3-gate4 2026-12-09' "$GATE"; then
    echo "gate [4] canary: ya parcheado (r3)"
  else
    verify_hash "$GATE" gate_ape_crystal_flow.sh.r2
    patch -p1 -d / --forward --batch --no-backup-if-mismatch < "$PATCH3"
    echo "gate [4] canary: parcheado"
  fi
  bash -n "$GATE" || { echo "gate parcheado NO es bash valido" >&2; exit 1; }
fi

# ── 4. watchdog: 0002 (r3) ───────────────────────────────────────────────────
if [ ! -f "$WATCHDOG" ]; then
  echo "AVISO: $WATCHDOG no existe; solo se instala el lado proyeccion/gate" >&2
elif grep -q 'r3-watchdog 2026-12-09' "$WATCHDOG"; then
  echo "watchdog probes: ya parcheado (r3)"
else
  verify_hash "$WATCHDOG" ape-module-watchdog.sh
  cp -a "$WATCHDOG" "$BACKUP/ape-module-watchdog.sh"
  patch -p1 -d / --forward --batch --no-backup-if-mismatch < "$PATCH2"
  echo "watchdog probes: parcheado (backup en $BACKUP)"
fi
[ -f "$WATCHDOG" ] && bash -n "$WATCHDOG" || { echo "watchdog parcheado NO es bash valido" >&2; exit 1; }

# ── 5. systemd: solo recarga de unidades ──────────────────────────────────────
systemctl daemon-reload

# ── 6. verificacion (read-only) ───────────────────────────────────────────────
ACT="$(systemctl show -p ExecStartPost --value ape-list-light.service 2>/dev/null || true)"
case "$ACT" in
  *ape-light-post.sh*) echo "WIRING OK: $ACT" ;;
  *) echo "WIRING FAIL: ExecStartPost='$ACT'" >&2; exit 1 ;;
esac

PENDING=0
if "$POST" --check; then
  echo "PROYECCION OK: tags + 4 cabeceras"
else
  echo "PROYECCION PENDIENTE: lo corrige --activate (o el proximo timer)" >&2
  PENDING=1
fi

if [ -f "$WATCHDOG" ]; then
  echo "WATCHDOG (dry-run, solo lectura):"
  bash "$WATCHDOG" --dry-run --json 2>/dev/null | python3 -c 'import json,sys
try: d=json.load(sys.stdin)
except Exception: print("  N/D: sin JSON"); raise SystemExit(0)
print("  verdict=%s fallos=%s" % (d.get("verdict"), d.get("fallos")))
for row in d.get("modulos", []):
    print("   %-16s %-11s %s" % (row.get("module"), row.get("status"), row.get("detail","")[:90]))
' || true
fi

if [ "${1:-}" = "--activate" ]; then
  echo "activando UNA pasada: systemctl start ape-list-light.service"
  systemctl start ape-list-light.service
  "$POST" --check
  PENDING=0
fi

echo "backup: $BACKUP"
[ "$PENDING" = 0 ] || exit 3
