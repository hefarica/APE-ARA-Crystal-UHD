# EVIDENCE · Índice de evidencia y anexo de puertas

**Documento:** `docs/cartucho/EVIDENCE.md` · **Versión:** **1.1.0** · **Corte:** 2026-12-10
**Ronda 2 (t54):** corrige la revisión d6 — D6-01 (recibo r2 vigente vs histórico),
D6-02 (los cinco hermanos ya están commiteados), D6-05 (registro A0 con 8 filas) y las
bajas D6-07 (componentes del 701), D6-08 (§0.2 del SSOT), D6-09 (hash CRLF vs blob LF) y
D6-10 (fuentes regenerables EVD-01/EVD-02).
**Ámbito:** ala documental del cartucho/maestra (d5). Catálogo de cada afirmación que hacen
`README.md`, `SSOT.md`, `SOP.md` y este índice, con su fuente reproducible, su **nivel de
autoridad**, su fecha y **qué NO prueba**.
**Estado del repo al corte:** `main` = `3458e93`; los documentos hermanos viven en ramas
aisladas (§6). Este fichero también.

> Regla de oro: **una afirmación sin fila en este índice no es una afirmación del cartucho**.
> Si no hay fuente, se escribe `N/D` y se abre una laguna en §5. No se rellena con memoria.

---

## 1 · Cómo leer una fila

Cada fila del catálogo (§3) tiene seis columnas:

| Columna | Significado |
|---|---|
| **ID** | Identificador estable (`EV-nn`). Se cita desde el resto de documentos. |
| **Afirmación** | Lo que el documento dice, en una línea. |
| **Fuente** | Dónde está la prueba: `fichero:línea`, test, comando o commit. Si la ruta no está en `main`, se prefija la rama (`rama@commit:ruta`). |
| **Nivel** | `E0` config escrita · `E1` prueba estática/test · `E2` medición · `E3` recibo de producción. |
| **Fecha / frescura** | Cuándo se midió y cuándo caduca (§4). |
| **Qué NO prueba** | El límite explícito. Sin esta columna la fila no vale. |

### 1.1 · Niveles y no transitividad

Igual que `SSOT.md` **§0.2** (rama `docs/d1-ssot` = `7899269`, líneas **21-38**):

1. **Jerarquía:** `E3 > E2 > E1 > E0` para el mismo hecho y ámbito.
2. **No transitividad:** `E0` (escrito) + `E1` (test) **no** ascienden a `E2`; un `HTTP 200`
   (`E2`) **no** asciende a `E3` ni a «filtro aplicado»; «recibo» es solo `E3`.
3. **N/D no es verde:** un hecho no medido se escribe `N/D` con razón. Un `N/D` **no** se
   convierte en «cumple» por ausencia de error.

### 1.2 · Convención de rutas

- Rutas sin prefijo = **presentes en `main` (`3458e93`)**.
- `rama@commit:ruta` = fichero que **solo existe en esa rama** (no fusionado).
- `work/…` = artefacto de evidencia fuera del repo (recibos de tareas), con su sha256 cuando
  aplica.
- No se escribe ninguna URL de proveedor ni credencial: solo el nombre lógico del servicio.

---

## 2 · Fuentes primarias citadas

| ID d0 | Fuente | Nivel d0 | Uso en este índice |
|---|---|---|---|
| `DOC-01` | `AGENTS.md` | N0 doctrina | reglas no negociables, libro SSOT, verificación obligatoria |
| `DOC-06` | `docs/QUALITY-BRAIN.md` | N0 doctrina | SLOs y límites del cerebro (§6) |
| `API-03` | `server/quality_brain.py` | N2 estático | decisión determinista, frescura, privacidad |
| `APK-02` | `devices/unified-700/quality-master.json` | N1 contrato | asset de la médula (12/84/60/13, `not_applied`) |
| `APK-04` | `devices/unified-700/build-evidence.json` | N3 laboratorio | identidad y firma del APK 700 |
| `MAT-10` / `MAT-11` | `config/Quality-Directive-Contract.v1.json` / `.schema.json` | N1 contrato | contrato tipado s5 |
| `PRJ-03` | recibo de activación de proyección — **vigente** `work/a0/vps-activation-2026-12-10T0246Z.json` (sha256 `81325bcc…`, `20261210T024617Z`) · **histórico** `work/a0/vps-projection-activation.json` (sha256 `137bae8f…`) | N4 producción | gate/F5/F6 de la activación r2 **vigente** (`EV-17`..`EV-19`). El `ROLLED_BACK` es el intento **histórico** R2/t26 (`failed_phases=[F3]`), no la baseline |
| `VPS-16` | `vps/projection/legacy/t32-dictum.json` | N3 laboratorio | dictamen LIGHT vs origen (t32) |

El inventario completo (101 fuentes, niveles N0–N4, hash y «qué NO prueba») está en
`work/docs-wing/d0/sources.json` (d0 = t35) y se cita por ID.

> **D6-10 · fuentes regenerables.** `EVD-01` (`work/a0/REGISTER.md`) y `EVD-02`
> (`work/a0/register.json`) son artefactos que **se regeneran** con
> `python work/a0/build-register.py`; el hash de `sources.json` caduca con cada regeneración
> y no es una medición de estado. Para esas dos filas vale la fecha de generación del
> registro (`generated_at`), no el sha256 del inventario; el resto de fuentes mantiene su
> hash verificado. Este índice cita el registro por contenido y fecha, no por hash fijo.

---

## 3 · Catálogo de afirmaciones

### 3.1 · APK (700 instalada, 701 construida)

| ID | Afirmación | Fuente | Nivel | Fecha / frescura | Qué NO prueba |
|---|---|---|---|---|---|
| `EV-01` | **APK 700**: `sha256 c1702e8c…`, 68.565.242 B, `versionCode 700`, `4.0.8-unified-700-quality-spine`, asset `41040d33…` (`self_sha256 eb5a667c…`) | `devices/unified-700/build-evidence.json` (`APK-04`); re-medido en `work/a0/a0-3-evidence.json` | `E2` | 2026-12-09T21:52Z · estable (artefacto) | que la médula **se ejecute** (ver `EV-05`) |
| `EV-02` | **700 instalada byte-idéntica**: `sha256` del `base.apk` en el device = `c1702e8c…`, 68.565.242 B, `lastUpdateTime 2026-12-09 17:09:07` | `adb shell sha256sum` + `dumpsys package` → `work/a0/a0-3-evidence.json` | `E3` | 2026-12-10T03:0xZ | que el proceso resultante funcione; solo identidad de bytes |
| `EV-03` | **Firma pineada** `1935b44070faa3a59386ebe3c83aeedf5b834d4b0bd4bed0c256439adc08faf2` (v2, `CN=Android Debug`) para 700 y 701; misma identidad que los 69x | `devices/unified-700/build-evidence.json`; `rama fix/t5-b1-agent-service-701@bd001ee:devices/unified-701/build-evidence.json`; REA sobre el 699 | `E2` | 2026-12-09/10 | **autenticidad**: no se verifica cadena ni revocación; «firmado» ≠ «confiable» |
| `EV-04` | **APK 701 construida y NO instalada**: `sha256 6d575171…`, 68.565.510 B, `versionCode 701`, `4.0.9-unified-701-agent-service`, asset `93e60b89…`, manifiesto con **6 servicios y 1 receptor** (700 tenía 5 y 0), con `AgentService` y `BootReceiver` | identidad y firma: `fix/t5-b1-agent-service-701@bd001ee:devices/unified-701/build-evidence.json` (ese recibo **no** trae conteos de componentes: `comparison=null`); conteos de componentes: `aapt2 dump xmltree` sobre el APK 701 (medido: `service=6`, `receiver=1`, `activity=7`, `provider=3`) + declaración en `fix/t5-b1-agent-service-701@bd001ee:devices/unified-701/agent-service-source-receipt.json` (`AgentService` service, `BootReceiver` receiver) | `E2` | 2026-12-09T23:08Z | que `AgentService` **arranque** en un device: no está instalada |
| `EV-05` | **T5-B1: la médula del 700 no se ejecuta.** `AgentService` (único llamador de `QualityMasterAsset.load`, `BrainClient` y `PlaybackGuardRunner.start`) no está declarado en el manifiesto del 700; `dumpsys activity services` solo lista `OttListener` y `OttCompanionMonitor` | `work/review-t5/t5-findings.json` (`T5-B1`, blocker) + manifiesto medido (`aapt2 dump xmltree`, 5 servicios) | `E2` | 2026-12-09T22:3xZ | que 701 lo arregle: **no instalada** (deuda `G-04`) |
| `EV-06` | **Entrega nativa declarada**: `delivery.filters = not_applied`, `stages_are_reference = true`, `video_filter_emitted = false`, `vpp_phase = 1` en el asset 700 | `devices/unified-700/quality-master.json` (`APK-02`) · 701: asset `93e60b89…` | `E0`+`E1` | asset 700 (700 estable) | que **no** haya un filtro aplicado por otra vía (VPP/OTT); «declarado» ≠ «verificado en píxeles» |

### 3.2 · Cerebro determinista (candidata `t41/brain-honest`)

> Al corte, `main` **no** contiene estos cambios: son la candidata `t41/brain-honest` = `1345352`,
> verificada por t46 (PASS). Las filas citan esa rama, no `main`.

| ID | Afirmación | Fuente | Nivel | Fecha / frescura | Qué NO prueba |
|---|---|---|---|---|---|
| `EV-07` | **12/12 decisiones cubiertas**: `reachability()` devuelve las 12 claves de `DECISIONS`; 5 `reachable` con el productor real (`HOLD`, `HOLD_AUDIO_ROUTE`, `OBSERVE`, `RAISE_BUFFER`, `TRIAGE`) y 7 `N/D` **con razón** (`NOT_IMPLEMENTED`, `PROBE_NOT_MEASURED`×3, `PLAYER_FREEZE_NOT_MEASURED`, `LLM_TRIAGE_ONLY`, `GATE_ONLY`) | `t41@1345352:server/quality_brain.py:257` (`reachability`); sonda independiente `work/verify-t46/probe.py` (18/18 PASS) | `E1`+`E2` | 2026-12-10 | comportamiento en producción: **no desplegado**; el mapa mide alcanzabilidad *desde hechos* (la puerta puede emitir `SURFACE_ERROR`/`HOLD_NATIVE`) |
| `EV-08` | **SLOs honestos**: `§6` reescrita a lo medido; «100 % clasificados» y «recuperación ≤ 3 s» se declaran **no afirmados**; congelación detectada sin recuperación automática; búfer = **objetivo `N/D`** | `t41@1345352:docs/QUALITY-BRAIN.md:195-218`; `DocClaims` en `t41@1345352:tests/test-quality-brain.py` | `E0`+`E1` | 2026-12-10 | el SLO de búfer (no hay ventana ni recibo); la óptica |
| `EV-09` | **5xx se clasifica** `TRIAGE/UPSTREAM_5XX` sin prometer recuperación; 4xx conserva `RETRY_BACKOFF`/`FAILOVER_SOURCE` con backoff medido; `retry_*`/`zap_*` son `wired:declared` en la 700 | `t41@1345352:server/quality_brain.py:71` (`_is_5xx`), `:209-213`; `work/verify-t46/probe.py` V9/V10 | `E1`+`E2` | 2026-12-10 | que exista reintento **cableado** en el APK (no lo está) |
| `EV-10` | **Frescura OTT con TTL 30 s**: `updated_at_unix` → `facts.publication.updated_at_unix`; superado el TTL → `OBSERVE/STALE_MEASUREMENT` con `settings={}`; sin medición → `OBSERVE/NO_FRESH_MEASUREMENT` | `t41@1345352:server/quality_brain.py:52,187`; `:122` del servicio; productor `server/ott_session.py:333`; probe V6-V8 | `E1`+`E2` | 2026-12-10 | la cadencia real de publicación del device (**`N/D`** en producción) |
| `EV-11` | **`at_unix` fuera del digest**: se elimina antes de digerir (`facts_digest` estable) y `contract_violations()` lo reporta | `t41@1345352:server/quality_brain.py:49,143`; probe V5b/V11 | `E1` | 2026-12-10 | que el espejo del APK deje de añadirlo (T5-B5 del lado device) |
| `EV-12` | **Frontera LLM**: `platform` excluida; `device_id`/IPs/rutas/URLs redactadas (`[device]/[ip]/[path]/[url]`) y declaradas en `privacy` | `t41@1345352:server/quality_brain.py:314,318,338`; `tests/test-quality-llm.py` (`Privacy`); probe V12/V13 | `E1` | 2026-12-10 | qué hace el proveedor del modelo con el prompt; que el LLM esté activado (no lo está por defecto) |
| `EV-13` | **Sin escritura en `policy_deltas`; VPP fase 1 intacto**: 0 sentencias de escritura; `VPP_WRITE_IMPLEMENTED = False`; el efecto publicado declara `policy_deltas=NOT_WRITTEN`, `vpp_phase=1`, `system_settings=false` | `server/brain_advice.py:81`; grep de escrituras = 0; probe V14/V16 | `E1`+`E2` | 2026-12-10 | otros procesos del VPS; que nadie externo escriba la tabla |

### 3.3 · Proyección (LIGHT, PLACEHOLDER, gate y activación)

| ID | Afirmación | Fuente | Nivel | Fecha / frescura | Qué NO prueba |
|---|---|---|---|---|---|
| `EV-14` | **La LIGHT servida no es verificable contra su origen.** Origen `ape_jit_latest_CABLEADA`: 9.509.841 B / 53.051 líneas / 26.525 `#EXTINF` / **0 `#EXTSHIMOTT`** / gov 0. LIGHT servida: 21.128.656 B / 79.609 líneas / 26.525 `#EXTINF` / **26.525 `#EXTSHIMOTT`** / gov 1 | `VPS-16` (`vps/projection/legacy/t32-dictum.json`, rama `t35/unified-projection@4ecfb3a`) + medición t33 (`work/verify-t4` y resumen en `work/a0/register.json`) | `E2` | 2026-12-09T23:5xZ (LIGHT se regenera cada ~5 min) | la línea exacta que difiere: `lineas_distintas = 26.525` es **dato del constructor** (t32), no re-ejecutado por t33 |
| `EV-15` | **El 4/4 solo se sostiene sirviendo el PLACEHOLDER.** Sobre la LIGHT: 3/3 (`gov/eng/lab`) + `tpl N/D` declarado; sobre PLACEHOLDER: 4/4 + índice | `VPS-16` (`consequence`); `docs/cartucho/README.md:74` (rama `docs/d3-readme@500301b`) | `E1`+`E2` | 2026-12-09 | que el PLACEHOLDER exista hoy: `N/D`, **no** está en el directorio de listas (deuda `G-10`) |
| `EV-16` | **`tpl` es `N/D` en LIGHT** (no es un fallo del gate): el gate [11] pide gov/eng/lab siempre y `tpl` solo para PLACEHOLDER | gate por tipo: `t35@4ecfb3a:vps/projection/activate-r2.sh:244-250`; `docs/cartucho/README.md:74` | `E1` | 2026-12-09 | que una LIGHT pueda llegar a 4/4 sin cambiar el contrato |
| `EV-17` | **Gate [11] PASS y cabeceras 3/3** en la activación r2 **vigente**: `gate_before/after PASS`, `headers 3/3`, `latency_ms 100`, `F5 PASS` | recibo **vigente** `work/a0/vps-activation-2026-12-10T0246Z.json` (sha256 `81325bccffe1a107…`, `at=20261210T024617Z`) = `/var/lib/ape/projection-activation.json`; registro A0 `R7` | `E3` | 2026-12-10T02:46Z | la puerta **óptica** (`F6`) y la calidad de imagen |
| `EV-18` | **`F6` (puerta óptica) sigue `N/D`**: el recibo vigente no trae captura; `activate-r2.sh` exige recibo externo zap+fotograma | recibo vigente `work/a0/vps-activation-2026-12-10T0246Z.json` (`optical.status = N/D`, `reason` sin captura; `rolled_back = null`); `t35@4ecfb3a:vps/projection/activate-r2.sh:311-327` | `E3` | 2026-12-10T02:46Z | presentación real; sin fotograma **no hay cierre óptico** (deuda `G-06`) |
| `EV-19` | **La activación r2 es línea base conocida y aceptada** (no «mutación fuera de plan»): la ejecutó el capitán/A0 bajo la excepción autorizada por el operador; instaló `ab8a744` | `docs/EXCEPCION-A0-2026-12-09.md` (en `ab8a744` y `4ecfb3a`; no en `main`); recibo `20261210T024617Z`; `sha256sum` de `/opt/ape-pulse/*` = `76a33f13…`/`004b308d…`; registro A0 `R7`. El recibo **histórico** `work/a0/vps-projection-activation.json` (sha256 `137bae8f…`, `status=ROLLED_BACK`, `rolled_back=si`, `failed_phases=[F3]`) es el intento **R2/t26**, no esta baseline | `E3` | 2026-12-10T02:46Z | que la candidata `4ecfb3a` esté desplegada: **no lo está** (deuda `G-02`) |
| `EV-20` | **Linaje resuelto**: `ab8a744` (r2/activation) es **ancestro** de `t35/unified-projection` (`4ecfb3a`); los 3 fixes de F5 están presentes (gate JSON, mapeo URL→fichero, reintento 6×2 s) | `git merge-base --is-ancestor ab8a744 4ecfb3a` = 0; verificación t43 (diff `+90/−21` en 7 hunks justificado); `work/a0/register.json` A0-D5 cerrada | `E1` | 2026-12-10T03:0xZ | que la rama esté fusionada o desplegada (**no**) |

### 3.4 · Contratos, matriz y derivados

| ID | Afirmación | Fuente | Nivel | Fecha / frescura | Qué NO prueba |
|---|---|---|---|---|---|
| `EV-21` | **Contrato tipado s5** (v1 + esquema + política): `Quality-Directive-Contract.v1.json` `153f60e2…`; `.schema.json` `3d338fb6…`; `Quality-Directive-Policy.v1.json` `8c3be053…`; doc `76e112db…` | rama `policy/s3-emission-guard@1807ada` (`config/…`, `docs/QUALITY-DIRECTIVE-CONTRACT.md`) | `E0`+`E1` | 2026-12-09 | que esté **desplegado**: vive en rama, no en `main` (deuda `G-03`) |
| `EV-22` | **Matriz s2**: `matrix.json` `ee350354…` (`schema ape.rea-matrix/1`), `counts {profiles:12, stages:84, combinations:60, norms:13, codec:13}`; `matrix.csv` `edeefcd0…`; `lab-vs-excel.json` `48302c89…` | `work/visual-policy/matrix/` (t10) | `E1` | 2026-12-09T22:35Z | que cada celda esté **medida**: 60/60 `NOT_VERIFIED` (`docs/cartucho/README.md:120`, rama d3) |
| `EV-23` | **Libro SSOT** `sha256 4892103a…` como procedencia del JSON maestro | `AGENTS.md` §2 (`DOC-01`); `server/LAB-Maestro-v9.4.2.json:2162-2173` | `E0` | estable (libro) | que el JSON derivado coincida hoy: eso lo prueba `EV-24` |
| `EV-24` | **Derivados reproducibles** (con matiz de fin de línea): `make-quality-master.py --check` OK (`self_sha256` 700 `eb5a667c…`; candidata t41 `f6b06808…`) y `make-brain-vectors.py --check` OK (12 casos / 10 negativos / 11 slots). **Ojo CRLF/LF**: el hash del LAB `85100583d1ef485e…` es el del **árbol de trabajo CRLF** (114.209 B) usado para el asset 700; el **blob de Git** (`git show 3458e93:…`) es LF (`5adabf58…`, 112.033 B) y el 701 ya hashea bytes LF. El asset 700 del APK sigue siendo `41040d33…` (`EV-01`), que no cambia por este matiz | `devices/unified-700/make-*.py`; ejecutado en t41/t46 (`work/verify-t46/wt-t46`); `git show` del blob del LAB | `E1` | 2026-12-10 | que el APK instalado lleve **ese** asset: eso es `EV-01`/`EV-02` |
| `EV-25` | **Límite `4K raster ≠ HDMI`**: «4K» es techo de pista/selección (`≤ min(track, 2160)`), no medida de raster activo; el canvas de los `.5` no es el raster de salida | `docs/cartucho/README.md:113,138,161` (rama `docs/d3-readme@500301b`, donde está la distinción pista/canvas/HDMI); `SSOT.md` §4.3 (rama d1, celdas de raster 12×5) | `E0` | 2026-12-09 | **nada de imagen**: es una declaración de límite, no una medición |
| `EV-26` | **CI 2/2 del commit `3458e93`**: «APE API - verification and deployment artifact» (#48414188945) y «APE universal reconciliation and connectivity» (#48414188980) en `success`; el job `reconcile` del segundo quedó `skipped` | `gh run list --commit 3458e93…`; `work/a0/register.json` bloque `a0_3` | `E2` | 2026-12-09T21:53Z | comportamiento en runtime; el `skipped` **no** es un fallo pero tampoco una ejecución |

### 3.5 · Gobernanza (el propio registro)

| ID | Afirmación | Fuente | Nivel | Fecha / frescura | Qué NO prueba |
|---|---|---|---|---|---|
| `EV-27` | **Registro A0**: **8 filas R1–R8**; `retener` = **R1, R2, R7, R8** (`R8` = cerebro t41 `1345352`, rama verificada, no fusionada/desplegada); `continuar` = R3–R6; deudas cerradas **A0-D2 y A0-D5**; abiertas A0-D1, D3, D4, D6, D7, D8, D9, **D10** y A0-T5-B1..B10; **0 entregas cerradas** | `work/a0/register.json` + `REGISTER.md` (generados por `build-register.py`; `generated_at=2026-12-09T22:35:04-05:00` = 2026-12-10T03:35Z) | `E0` | 2026-12-10T03:35Z (**regenerable**: no se cita por hash fijo, ver D6-10) | nada técnico: es gobernanza; `E0` porque es un acto escrito, no una medición |

---

## 4 · Anexo de puertas (estado al corte)

### 4.1 · Gate [11] de proyección

| Tipo de artefacto | Exigencia | Resultado al corte | Fuente |
|---|---|---|---|
| **LIGHT** | `gov ≥ 1`, `eng ≥ 1`, `lab ≥ 1`; `tpl` **N/D declarado** | **3/3** + `tpl N/D` | `EV-15`, `EV-16`, `EV-17` |
| **PLACEHOLDER** | las 3 + `tpl ≥ 1` + índice | **no evaluable hoy**: el placeholder no está en el directorio servido (`N/D`) | `EV-15`, `G-10` |

Semántica: las «4 cabeceras» son **líneas del m3u8** (`#EXT-X-APE-…`), no cabeceras HTTP —
nginx no las emite. Exit del gate: `0` PASS · `1` FAIL · `2` N/D.

### 4.2 · Envoltorio de activación (F1–F7)

| Fase | Qué prueba | Estado en el recibo `20261210T024617Z` |
|---|---|---|
| `F1` prechequeo | root/systemd/disco/ficheros (o sandbox con rutas no productivas) | OK |
| `F2` recibo previo | sha256 de los ficheros, playlist viva, backup; mapeo URL→fichero | OK |
| `F3` instalación | `install.sh --activate` | OK |
| `F4` idempotencia | segunda pasada con hashes idénticos | OK |
| `F5` verificación | gate PASS + cabeceras + prueba de la URL (bytes) | **PASS 3/3**, `same=si`, `latency_ms 100` |
| `F6` puerta óptica | recibo externo (zap+fotograma) | **`N/D`** (`EV-18`) |
| `F7` cierre | recibo o rollback automático | cierre con `status N/D`, `exit 3`, **sin rollback** (`EV-17`, `EV-19`) |

### 4.3 · Otras puertas citadas en los documentos

| Puerta | Qué exige | Estado | Fuente |
|---|---|---|---|
| CI del commit | workflows verdes | 2/2 `success` (1 job `skipped`) | `EV-26` |
| Firma de identidad | `1935b440…` pineada, v2 | cumple en 700 y 701 | `EV-03` |
| `delivery.filters` | `not_applied` en el asset | cumple (700 y 701) | `EV-06` |
| Óptica (§16.5) | fotograma con 3 ROIs + par nativo | **`N/D`** | `EV-18`, `G-06` |
| OSD observado | indicador observado con contrato a0-2 | **`N/D`** | `G-12` |

---

## 5 · Lagunas y sonda que las cierra

| ID | Laguna | Estado | Sonda de cierre (exacta) |
|---|---|---|---|
| `G-01` | glosario: **resuelto** — `docs/cartucho/GLOSSARY.md` existe en la rama `docs/d4-glossary` = `9841b65` (386 líneas, sha256 `94b59aa86b7dc1ca…`); falta solo la fusión | commiteado, no fusionado | fusionar d4 y comprobar que `./GLOSSARY.md` resuelve desde los cinco documentos |
| `G-02` | `vps/projection/*` no está en `main` | rama `t35/unified-projection@4ecfb3a` | fusión autorizada + `verify-all` + activación con F6 |
| `G-03` | contrato s5 / política / motor s8 fuera de `main` | rama `policy/s3-emission-guard@1807ada` | fusión autorizada + `tests/test-quality-*` y `verify-all` |
| `G-04` | **APK 701 construida, no instalada** (T5-B1 abierto en 700) | `EV-04`, `EV-05` | autorización del operador → `adb install` in-place 700→701 → `verify-700.py` → recibo de device con logs de `AgentService` y un `200` de la directiva originado por el dispositivo |
| `G-06` | **puerta óptica `N/D`** | `EV-18` | captura §16.5 (zap congelado, 3 ROIs, par nativo) + recibo `optical.status=PASS` en el recibo de activación |
| `G-07` | README/SSOT decían 692 (histórico) | corregido en ramas d1/d3 | fusión de d1/d3 y verificación de enlaces |
| `G-08` | no había índice de evidencia único | **este documento** | mantener §3 al día; el resto es índice por dominio |
| `G-09` | `lineas_distintas = 26.525` no reproducido (dato del constructor) | `EV-14` | correr el proyector parcheado (`patches/0004`) contra LIGHT+origen en `/tmp` y anotar el número medido |
| `G-10` | **el PLACEHOLDER no existe hoy** en el directorio servido | `EV-15` | `list-publish.php` genera el placeholder + gate 4/4 verificado + `tpl ≥ 1` |
| `G-11` | 60/60 celdas de raster `NOT_VERIFIED` | `EV-22` | medición por celda (E2/E3) con recibo; mientras tanto, no se declara raster activo |
| `G-12` | OSD observado del 700 `N/D` | §4.3 | contrato a0-2 + captura del indicador; declarar `N/D` si no hay |
| `G-13` | SLO de búfer sin ventana ni recibo | `EV-08` | ventana de N muestras frescas + recibo; hasta entonces es objetivo `N/D` |

Sin laguna abierta no hay trabajo: cada `G-xx` tiene sonda y dueño natural en el tablero.

---

## 6 · Documentos hermanos y estado de fusión

| Documento | Rama | Commit | Estado |
|---|---|---|---|
| `SSOT.md` | `docs/d1-ssot` | `7899269` | escrito, sin fusionar |
| `SOP.md` | `docs/d2-sop` | `7390cae` | escrito, sin fusionar |
| `README.md` | `docs/d3-readme` | `500301b` | escrito, sin fusionar |
| `GLOSSARY.md` | `docs/d4-glossary` | `9841b65` | escrito y commiteado (386 líneas, `94b59aa8…`), sin fusionar |
| `EVIDENCE.md` (este) | `docs/d5-evidence` | `25a826e` | escrito, sin fusionar |

**Los cinco están escritos y commiteados** en sus ramas (d1 `7899269`, d2 `7390cae`, d3
`500301b`, d4 `9841b65`, d5 `25a826e`), consolidados en la rama `docs/cartucho-v1`
(**sin pin de commit**); lo único que falta es la **fusión** a `main`. En la rama consolidada los enlaces relativos
`./SSOT.md`, `./SOP.md`, `./GLOSSARY.md` y `./EVIDENCE.md` resuelven; en las ramas de origen
no, y eso es un límite declarado, no un enlace roto por descuido.

---

## 7 · Re-verificación reproducible

```bash
# identidad y firma del 700 (E2)
python devices/unified-700/verify-700.py --apk <ruta_al_700> --out /tmp/700.json

# derivados (E1)
python devices/unified-700/make-quality-master.py --check devices/unified-700/quality-master.json
python devices/unified-700/make-brain-vectors.py  --check devices/unified-700/brain-vectors.json

# cerebro (E1/E2) — en la rama t41/brain-honest
python tests/test-quality-brain.py tests/test-quality-llm.py tests/test-brain-advice.py
python tools/audit/verify-all.py

# proyección (E1/E2) — en la rama t35/unified-projection
sha256sum -c vps/projection/manifest.sha256        # 17/17
python tests/test-projector-verified.py tests/test-projection-gate.py
python tests/test-projection-served.py            # requiere bash/curl (Linux/WSL)

# linaje (E1)
git merge-base --is-ancestor ab8a744 4ecfb3a; echo $?   # 0 = ancestro
```

Ningún comando de arriba instala, despliega ni reinicia nada.

---

## 8 · Frescura y mantenimiento

| Fila | Caduca cuando | Quién la refresca |
|---|---|---|
| `EV-01`, `EV-04` | se reconstruye un APK | build (`verify-700.py`) |
| `EV-02` | se instala otra versión en el device | recibo de instalación |
| `EV-14`, `EV-15` | cambia el pipeline de proyección o se sirve otro artefacto | medición de la LIGHT/PLACEHOLDER |
| `EV-16`, `EV-17`, `EV-18` | nueva activación | recibo `ape.projection.activation/1` |
| `EV-07`…`EV-13` | se fusiona `t41` o cambia el productor | tests + sonda |
| `EV-21`, `EV-22` | se fusiona la rama de política o se regenera la matriz | generadores |
| `EV-26` | nuevo commit en `main` | CI |

**Regla:** una fila con fecha mayor que su caducidad se degrada a `N/D` en el documento que la
cita, hasta que se re-mida. No se hereda verde.

---

## 9 · Lo que este índice NO es

- **No es una homologación.** No certifica calidad de imagen, ni HDR, ni filtros aplicados.
- **No es un SLO.** Recoge lo medido y lo declara `N/D` cuando no lo está.
- **No sustituye a los tests.** Cita dónde están; no los re-ejecuta aquí.
- **No cubre dominios fuera del ala documental** (device, VPP, red del proveedor): esos tienen
  su propio índice y sus propias puertas.
