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

## 8 · t31 · Activación A0: plantillas, fichero servido y cabeceras reales

La activación envuelta de r2 falló en F3 y el rollback la revirtió. Diagnóstico
medido y corrección en esta rama (base `r2/activation`):

**1) El post elegía la copia equivocada.** `resolve()` cogía «la
`*_CABLEADA_LIGHT.m3u8` más reciente», que a las 23:00 era
`APE_LISTA_…_XTREAM_CABLEADA_LIGHT.m3u8` (12,4 MB, otra copia) mientras la URL
servida `/lists/ape_jit_latest_CABLEADA_LIGHT.m3u8` apunta a
`ape_jit_latest_CABLEADA_LIGHT.m3u8` (21,1 MB). Ahora se resuelve **el fichero
servido**: `$1` → `APE_SERVED_FILE`/`APE_LIGHT_FILE` → `APE_SERVED_URL`
(`/lists/<n>` → `<LISTS>/<n>`) → `streamlink.m3u8` → LIGHT servida estable →
solo entonces la más reciente. El envoltorio además **falla si la `--url` no
corresponde al fichero** que va a tocar.

**2) Las plantillas no se pueden exigir a la LIGHT (medido).** El productor real
es `node /opt/ape-pulse/ape-profile-project.js light <light> <ph> --origin <src> --gz`
(el mismo que usa `list-publish.php` paso 4). Ejecutado en t31 sobre la LIGHT de
los dos pipelines: **`"verificado": false`, `"error": "reconstruccion_no_coincide"`,
exit 5** (y `formas: 1`, `tpl: 1`). Su propia doctrina es no declarar nada si la
reconstrucción no es byte-exacta, así que inyectar sus plantillas sería publicar
metadata no verificada. Consecuencia: el contrato es **por tipo de artefacto**
  - **LIGHT**: tags + 0 APE en cuerpo + `GOVERNANCE==1` + `ENGINE==1` +
    `LAB-METADATA>=1`; `PROFILE-TEMPLATE` = **N/D declarado** (SKIP, no falla).
  - **PLACEHOLDER** (`*_PLACEHOLDER*` o el destino de `streamlink.m3u8`): además
    `PROFILE-TEMPLATE>=1` y `PROFILE-INDEX==1` (es el artefacto que
    `list-publish.php` produce **y verifica**).
  Si se quiere la URL con plantillas hay que servir el PLACEHOLDER de
  `list-publish.php` (o arreglar el proyector para que verifique); no se finge.

**3) Las «4 cabeceras» son líneas del m3u8, no cabeceras HTTP.** nginx no emite
`X-APE-{PROFILE-TEMPLATE,LAB-METADATA,GOVERNANCE,ENGINE}` (medido: `add_header`
solo existe para `X-APE-Mode/Meta-Mode/List-Source/Jit-Source/…`). F5 pasa a
descargar el cuerpo de `--url` y exigir las líneas del contrato del artefacto
(3/3 en LIGHT, 4/4 en PLACEHOLDER), no cabeceras inexistentes.

**4) Enlaces servidos.** Si el artefacto servido es `streamlink.m3u8`, el post
resuelve el **destino** antes de inyectar: el inyector hace `mv` y sustituiría el
enlace por un fichero. El recibo declara `served_link`.

**Pruebas (sin VPS):** `tests/test-projection-gate.py` 19 (LIGHT vs PLACEHOLDER,
resolución servida, hash del espejo del inyector) y `tests/test-projection-served.py`
5 con el **inyector real** contra un JIT de fixture: `--check` no escribe; apply
añade gov/eng/lab y declara `tpl=N/D`; segunda pasada idempotente; placeholder sin
plantillas falla; `streamlink` se resuelve a su destino y el enlace sobrevive;
`APE_SERVED_URL` mapea al fichero correcto.

---

## 9 · t32 · Proyector de plantillas: la falsa invariante `exthttp == extinf`

Medido en el VPS (flujo canonico en /tmp, sin tocar producción): el proyector
**reconstruye el cuerpo byte a byte** (`lineas_distintas = 0`, sha256 por canal
iguales en las 3 muestras) y aun así devolvía `ok:false` / exit 5 porque su
condición de éxito exigía **un `#EXTHTTP` por canal**:

```js
ok: mismatches === 0 && ott.ape_fuera_cabecera === 0 && ott.extm3u_primera &&
    ott.extinf === ott.shimott && ott.exthttp === ott.extinf && ott.urls === ott.extinf
```

Una lista sin `#EXTHTTP` (la de hoy: `exthttp = 0`) no podía verificar **nunca**.

**Parche 0004** (`vps/projection/patches/0004-projector-exthttp.patch`, una línea):
`ott.exthttp === ott.extinf` → `ott.exthttp <= ott.extinf`. El cuerpo ya se prueba
canal a canal; 0 EXTHTTP es válido.

Resultado medido (canónico: `ape-list-project.sh` → projector `light --origin`):

| proyector | exit | ok | verificado | lineas_distintas | tpl |
|---|---|---|---|---|---|
| legacy | 5 | false | false | 0 | 1 |
| **parcheado** | **0** | **true** | **true** | **0** | **1** (idx=1, 26.525 canales) |

**Dictamen para la LIGHT servida** (medido): alimentar el proyector con la LIGHT
de pipeline 1 y su `_CABLEADA` da `canales_distintos = lineas_distintas = 26.525`
(exactamente **1 línea por canal**): esa LIGHT no es una proyección pura de su
origen (lleva `#EXTSHIMOTT` añadido y gov/eng/lab del post), así que **no se puede
verificar contra él**. Consecuencia: el **4/4 real** se consigue sirviendo el
**PLACEHOLDER** que produce `list-publish.php` (`streamlink.m3u8`) con el proyector
ya parcheado; la LIGHT servida mantiene **3/3 + tpl N/D declarado** (t31).

Instalación: `install.sh` aplica el parche con **verificación de base** (sha256 del
espejo `legacy/`), backup, `node --check` y marcador `t32 2026-12-09` (idempotente);
`rollback.sh` restaura el proyector original. Evidencia completa:
`vps/projection/legacy/t32-dictum.json` y `work/stability-console/t32/`.
