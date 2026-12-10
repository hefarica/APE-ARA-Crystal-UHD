#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# r2 · Rollback del post-paso de proyeccion y del gate [11] ampliado.
#
# QUITA: drop-in 10-projection-post.conf, wrapper ape-light-post.sh y modulo
#        gate_projection.py; RESTAURA gate_ape_crystal_flow.sh desde el ultimo
#        backup de install.sh (si existe).
#
# NO revierte el CONTENIDO de la proyeccion: las cabeceras inyectadas son validas
# (el gate viejo las ignoraba y el nuevo las exige). Si hiciera falta volver a una
# proyeccion sin cabeceras, el productor la regenera:
#     bash /opt/ape-pulse/ape-list-light.sh        (recalcula desde el origen)
# o se restaura el backup que deja el inyector: <proyeccion>.bak-presync-<ts>.
#
# IDEMPOTENTE. No arranca ni reinicia servicios; solo daemon-reload.
# ═══════════════════════════════════════════════════════════════════════════════
set -euo pipefail
# [t35] rutas parametrizables (defaults de produccion); sandbox = arnes de fixture
PULSE="${APE_PULSE_DIR:-/opt/ape-pulse}"
SYSTEMD="${APE_SYSTEMD_DIR:-/etc/systemd/system}"
BACKUPS="${APE_BACKUPS_DIR:-/var/backups}"
SANDBOX="${APE_SANDBOX:-0}"
if [ "$SANDBOX" != 1 ] && [ "$(id -u)" -ne 0 ]; then echo "root required" >&2; exit 1; fi

DROPIN="$SYSTEMD/ape-list-light.service.d/10-projection-post.conf"
GATE="$PULSE/gate_ape_crystal_flow.sh"
BACKUP="$(ls -1d "$BACKUPS"/ape-projection-* 2>/dev/null | sort | tail -1 || true)"

if [ -f "$DROPIN" ]; then rm -f "$DROPIN"; echo "drop-in retirado"; else echo "drop-in ya ausente"; fi
rm -f "$PULSE/ape-light-post.sh" "$PULSE/gate_projection.py"
echo "wrapper y modulo retirados"

if [ -n "$BACKUP" ] && [ -f "$BACKUP/gate_ape_crystal_flow.sh" ]; then
  cp -a "$BACKUP/gate_ape_crystal_flow.sh" "$GATE"
  echo "gate restaurado desde $BACKUP/gate_ape_crystal_flow.sh"
else
  echo "AVISO: sin backup del gate; si estaba parcheado, restaurar a mano desde el repo legacy" >&2
fi
# [t32] proyector de plantillas: restaurar el original si se parcheo
PROJECTOR="$PULSE/ape-profile-project.js"
if [ -n "$BACKUP" ] && [ -f "$BACKUP/ape-profile-project.js" ]; then
  cp -a "$BACKUP/ape-profile-project.js" "$PROJECTOR"
  echo "proyector restaurado desde $BACKUP/ape-profile-project.js"
fi

if [ "$SANDBOX" != 1 ]; then systemctl daemon-reload; fi
echo "rollback OK (la proyeccion servida no se toca)"
