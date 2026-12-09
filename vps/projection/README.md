# r2 · Proyeccion OTT: post-paso sin nombre con epoch y gate [11] con cabeceras

Reparacion P0 de la auditoria r1 (t22): **B4** (la unidad falla y la proyeccion
servida no lleva las 4 cabeceras) + **C3** (el gate [11] no las mira).

## 1 · Causa raiz medida

`/etc/systemd/system/ape-list-light.service` (VPS, medido 2026-12-09):

```
ExecStart=/bin/bash /opt/ape-pulse/ape-list-light.sh
ExecStartPost=/bin/bash /opt/ape-pulse/ape-light-sync-image-module.sh /var/www/lists/APE_LISTA_1794100720046_CABLEADA_LIGHT.m3u8
```

- El productor escribe `OUT="$LISTS/${BASE}_LIGHT.m3u8"` (`ape-list-light.sh:83`)
  con `BASE=ape_jit_latest_CABLEADA` → **`ape_jit_latest_CABLEADA_LIGHT.m3u8`**.
- El nombre con epoch (`1794100720046` = 2026-11-07) **ya no se produce**: solo
  queda su `.stamp`. El post-paso moria con
  `FATAL[2] no hay lista LIGHT legible en /var/www/lists` y la unidad quedaba
  `failed` **cada 5 min**.
- Consecuencia: la proyeccion real (21.120.177 B, 26.525 canales, 26.525 tags,
  0 APE) tenia **0** de las 4 cabeceras (`PROFILE-TEMPLATE`, `LAB-METADATA`,
  `GOVERNANCE`, `ENGINE`) — medido en r1.
- El gate [11] (`gate_ape_crystal_flow.sh:171-193`) contaba tags y APE de cuerpo,
  pero (a) apuntaba al mismo nombre obsoleto → `skip`, y (b) no miraba cabeceras.

**No es un problema de datos**: los endpoints que alimentan la inyeccion estan
vivos (medido 2026-12-09): `http://127.0.0.1:3099/image/lineup` → **200**, 14.351.606 B;
`/image/prisma/emit-all` → **200**, 14.748 B. Solo faltaba la ruta.

## 2 · Que instala

| Fichero del repo | Destino en el VPS | Que hace |
|---|---|---|
| `tools/projection/gate_projection.py` | `/opt/ape-pulse/gate_projection.py` | Gate [11] completo: tags + 4 cabeceras + `.stamp` + frescura. Una sola fuente, con tests. `--json`, exit 0/1/2 |
| `vps/projection/ape-light-post.sh` | `/opt/ape-pulse/ape-light-post.sh` | Resuelve la proyeccion **actual** (arg → `APE_LIGHT_FILE` → la mas reciente `*_CABLEADA_LIGHT.m3u8`), llama al inyector legacy con esa ruta, verifica y deja recibo. `--check` no escribe |
| `vps/projection/ape-list-light.service.d/10-projection-post.conf` | `/etc/systemd/system/ape-list-light.service.d/` | `ExecStartPost=` (reset) + `ExecStartPost=/bin/bash /opt/ape-pulse/ape-light-post.sh` |
| `vps/projection/patches/0001-gate-11-projection.patch` | parche de `/opt/ape-pulse/gate_ape_crystal_flow.sh` | [11] delega en el modulo; si el modulo falta, cae a un chequeo inline que **tambien** exige las 4 cabeceras y **deriva** el fichero |

El inyector legacy (`/opt/ape-pulse/ape-light-sync-image-module.sh`) **no se
modifica**: se le pasa la ruta correcta. Su logica (JIT → GOVERNANCE/ENGINE/plan
Prisma → cabecera + cuerpo intacto → conteos antes/despues → backup e instalacion
atomica) queda como esta.

## 3 · Promocion (A0)

```bash
# en el repo, tras revisar el diff de la rama r2/projection-post
sudo bash vps/projection/install.sh          # instala + daemon-reload + verify wiring + --check
sudo bash vps/projection/install.sh --activate   # + UNA pasada (productor + post) y verificacion
```

Esperado tras `--activate`:

```
WIRING OK: { path=/bin/bash ; argv[]=/bin/bash /opt/ape-pulse/ape-light-post.sh ; ... }
ape-light-post: PASS 21120xxxB · 26525 canales · 26525 tags · 0 APE · gov=1 eng=1 lab=1 tpl=1 · Ns
```

y `systemctl status ape-list-light.service` deja de mostrar `failed`.
Recibo del post: `/var/lib/ape/projection-post.json` (`ape.projection.post/1`).

## 4 · Verificacion (sin VPS)

```bash
python tests/test-projection-gate.py                    # 13 tests de fixtures + CLI
python tools/projection/gate_projection.py --json       # sobre el VPS: la proyeccion actual
bash -n vps/projection/install.sh vps/projection/rollback.sh vps/projection/ape-light-post.sh
```

Prueba con la proyeccion **real** (copia read-only, sha256 `bd998ef9…`, 26.525/26.525/0):
el gate nuevo da **FAIL** por las 4 cabeceras (antes: `skip`), y tras el post
(simulado con stub local, porque el inyector real necesita el JIT) da **PASS** con
`gov=1 eng=1 lab=1 tpl=1`, 26.525 canales y 0 APE. Evidencia en
`work/stability-console/r2/`.

## 5 · Riesgos y rollback

- **Cambio de contenido servido**: el post anade ~31 lineas `LAB-METADATA` + 4
  cabeceras (medido con stub: +188 B sobre 21.120.177 B). No toca URLs, canales,
  tags `#EXTSHIMOTT` ni el cuerpo (el inyector verifica los conteos antes/despues
  y hace backup `.bak-presync-<ts>`).
- **JIT requerido**: si `/image/lineup` o `/image/prisma/emit-all` no responden,
  el inyector sale 3 y el wrapper propaga el fallo (fail-closed): la unidad
  vuelve a `failed`, pero **no** deja una proyeccion a medias (el inyector no
  publica). Diferencia con el estado anterior: antes fallaba por una ruta
  inexistente; ahora solo puede fallar por el JIT, que hoy responde 200.
- **Gate mas estricto**: una proyeccion sin cabeceras pasa de `skip` a `FAIL`.
  Es intencional (C3); si el pipeline legitimo dejara de inyectar, el gate lo dice.
- **Rollback**: `bash vps/projection/rollback.sh` restaura el gate desde backup,
  retira drop-in y herramientas (`daemon-reload`). El contenido inyectado es
  valido y no se revierte; para volver a una proyeccion sin cabeceras, el
  productor la regenera (`ape-list-light.sh`) o se restaura `.bak-presync-<ts>`.

## 6 · Fuera de alcance

No toca el generador, las listas de proveedor, `ape-jit`, OTT ni el device; no
hace deploy (A0 promueve por commit/push/CI/CD); no arranca servicios salvo el
`--activate` explicito.

---

## 7 · r3 (t27) · Probes vivos: canary y ruta de la proyección

**Causa medida (r1/t22)**: `canary-resolve.php` se retiró el **2026-11-04** (quedan 4
`.bak`); el watchdog y el gate [4] seguían probándolo → **1319 de los 1580 404** del
día y veredicto `DEGRADADO` eterno (**1331/1331** ejecuciones, **0 OK** en el
journal). El canary útil hoy: `/resolve.php` → **400** (vivo, pide parámetros) y
`/prisma/api/ape-gate-status.php` → **200** (medido 2026-12-09).

**Qué añade este carril** (sobre r2; el [11] ya lo cambia r2):

| Fichero | Qué hace |
|---|---|
| `patches/0002-watchdog-probes.patch` | módulo `canary` = `/resolve.php` (2xx/3xx/400/405/411/422; 404 = ausente) **y** `ape-gate-status.php` = 200; módulo `proyeccion` delega en `gate_projection.py` (fallback inline con las 4 cabeceras); flags combinables `--dry-run --json` |
| `patches/0003-gate-4-canary.patch` | gate **[4]** con los mismos dos endpoints vivos (se aplica **después** de 0001) |
| `legacy/` + `legacy/SHA256SUMS` | espejo exacto de los ficheros legacy del VPS (hashes medidos) + hash del gate **ya parcheado por r2**: el instalador verifica la base antes de parchear y se niega si cambió |
| `tests/test-watchdog-probes.py` | 13 tests: estáticos (endpoint muerto fuera, vivos dentro, sin epoch, marcadores distintos, cadena 0001→0003 con hash) + funcionales (fixture HTTP: canary live=ok, 404=fail; pulse 451=sin-muestra; proyección con/sin cabeceras, delegado y fallback) |

**Instalar** (A0): `bash vps/projection/install.sh` aplica 0001 → 0003 → 0002 en
orden, con backup y verificación de hash; imprime el `WATCHDOG (dry-run)` real.
`--activate` sigue siendo la pasada real del post de r2.

**Evidencia con probes reales** (`work/stability-console/r3/evidence.log`):
- watchdog **legacy**: `canary fail 404 (endpoint ausente)` y `proyeccion ok` **con 0
  cabeceras** (el punto ciego) → `DEGRADADO`;
- watchdog **parcheado** sobre la proyección de producción: `canary ok`
  (`resolve.php=400 gate-status=200`) y `proyeccion fail gov=0 eng=0 lab=0 tpl=0` →
  el veredicto pasa a señalar el defecto real;
- watchdog **parcheado** sobre la proyección tras el post de r2: **`verdict=OK
  fallos=0`** (26.525 canales / 26.525 tags / 0 APE / gov=eng=lab=tpl=1);
- gate parcheado: `canary PASS`, `proyeccion FAIL` sobre el fichero de producción.

**Riesgos**: el canary deja de depender del proveedor (el 451 de `/pulse/27` sigue
clasificado como `sin-muestra`, no como fallo); el gate y el watchdog comparten el
mismo criterio de proyección (sin duplicar globs). Rollback: `rollback.sh` restaura
ambos ficheros legacy desde el backup del instalador.
