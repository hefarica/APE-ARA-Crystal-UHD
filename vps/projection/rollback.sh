#!/usr/bin/env bash
# ═══════════════════════════════════════════════════════════════════════════════
# Rollback r2+r3 · retira el post-paso y los probes nuevos, restaura los legacy.
#
# QUITA: drop-in 10-projection-post.conf, wrapper ape-light-post.sh, modulo
#        gate_projection.py.
# RESTAURA desde el ultimo backup: gate_ape_crystal_flow.sh y, si se parcheo,
#        ape-module-watchdog.sh (bytes exactos de antes de instalar).
#
# NO revierte el CONTENIDO de la proyeccion (las cabeceras inyectadas son
# validas): para volver a una sin cabeceras, `ape-list-light.sh` la regenera o
# se restaura `<proyeccion>.bak-presync-<ts>`.
#
# IDEMPOTENTE. Solo `daemon-reload`; no arranca ni reinicia servicios.
# ═══════════════════════════════════════════════════════════════════════════════
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then echo "root required" >&2; exit 1; fi

DROPIN=/etc/systemd/system/ape-list-light.service.d/10-projection-post.conf
PULSE=/opt/ape-pulse
BACKUP="$(ls -1d /var/backups/ape-projection-* 2>/dev/null | sort | tail -1 || true)"

if [ -f "$DROPIN" ]; then rm -f "$DROPIN"; echo "drop-in retirado"; else echo "drop-in ya ausente"; fi
rm -f "$PULSE/ape-light-post.sh" "$PULSE/gate_projection.py"
echo "wrapper y modulo retirados"

for name in gate_ape_crystal_flow.sh ape-module-watchdog.sh; do
  if [ -n "$BACKUP" ] && [ -f "$BACKUP/$name" ]; then
    cp -a "$BACKUP/$name" "$PULSE/$name"
    echo "restaurado $name desde $BACKUP"
  else
    echo "AVISO: sin backup de $name; si estaba parcheado, restaurar desde el repo legacy" >&2
  fi
done

systemctl daemon-reload
echo "rollback OK (la proyeccion servida no se toca)"
