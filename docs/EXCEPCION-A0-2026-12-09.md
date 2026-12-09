# Excepción A0 · Activación manual envuelta de `vps/projection` (2026-12-09)

- **Motivo (P0)**: auditoría r1/t22 — `ape-list-light.service` pasaba al post un
  nombre con epoch obsoleto (`APE_LISTA_1794100720046_CABLEADA_LIGHT.m3u8`), la
  unidad fallaba cada 5 min (`FATAL[2]`) y la proyección servida quedaba sin las
  4 cabeceras (PROFILE-TEMPLATE/LAB-METADATA/GOVERNANCE/ENGINE); el gate [11]
  hacía `skip` sobre un fichero inexistente y no protegía nada.
- **Alcance**: `vps/projection/**` + `tools/projection/gate_projection.py` en el
  VPS 178.156.147.234. No toca generador, listas de proveedor, OTT ni device.
- **Autoriza**: el operador (directiva A0 de 2026-12-09: «Activa hoy, pero
  envuelto»). A0 ejecuta esta excepción como capitán.
- **Punto de entrada único**: `vps/projection/activate-r2.sh --activate`
  (7 fases, idempotencia, verificación, rollback automático). Prohibido
  `install.sh` directo y cualquier edición manual del VPS.
- **Caduca**: cuando CI/CD despliegue `vps/projection`; entonces el pipeline
  llamará al mismo envoltorio y esta excepción se retira.
- **Recibos**: `/var/lib/ape/projection-activation.json` y
  `work/stability-console/r2/` (evidencia), con hashes de los 9 ficheros,
  backup, gate antes/después, cabeceras, latencia y estado óptico.
- **Rollback**: `vps/projection/rollback.sh`; automático si F5/F6 fallan.
