# APE Quality Brain — cerebro determinista y LLM gobernado

Estado: **implementado y operativo** (servicio VPS `ape-quality-brain` + API de solo lectura). El cerebro observa y decide; **no modifica, repara ni reescribe módulos**: su única salida son settings de una allowlist.

## 1. Frontera

- Lee (solo lectura): estado OTT (`/var/lib/ape-ott-api/ott-session-state.json`), LAB integrado, maestro APE, inventario AURE, salud de `ape-pulse`/`ape-jit`/`resolve.php` cuando se conecte.
- Lee (solo lectura, desde 2026-12-09): la **plataforma medida** — `resolve.php`, release de `ape-jit` y su `.reconciled`, `ape-pulse-wrap.js`, `/dev/shm/ape_devstate_*.json`, `policy_deltas` y el flag `APE_4K_BRIDGE_ENABLED` (§2.1, `server/platform_facts.py`).
- Escribe: `brain-state.json` (su decisión) y su ledger de tokens. Nada más.
- El APK no ejecuta PHP/Lua: esos módulos viven en el VPS y el cerebro los opera en solo lectura. Los filtros solo se aplican en la ruta propia OMEGA; sobre OTT no se filtran píxeles.

## 2. Contratos

- `BrainFacts` `ape.brain.facts/1`: `playback`, `publication{buffer_ms, measurement_fresh, age_ms}`, `session{package,state,error}`, `probe{manifest_status,segment_status,ts_status}`, `player{path,freeze}`, `profile{id}`, `buffer_floor_ms`, `attempt`, `platform` (§2.1).
- `Advice` `ape.brain.advice/1`: `decision`, `reason_code`, `evidence[]`, `settings{}`, `deterministic`, `token_cost`, `facts_digest`, `digest`.
- Decisiones: `HOLD`, `OBSERVE`, `RAISE_BUFFER`, `RETRY_BACKOFF`, `FAILOVER_TS`, `FAILOVER_SOURCE`, `DOWNGRADE_PROFILE`, `RECOVER_ZAP`, `HOLD_AUDIO_ROUTE`, `HOLD_NATIVE`, `SURFACE_ERROR`, `TRIAGE`.
- Allowlist de settings: `profile_id`, `buffer_target_ms`, `guard_enabled`, `retry_attempts`, `retry_backoff_ms`, `zap_max_attempts`, `zap_window_s`, `osd_state`, `player_hint`. Cualquier otra clave se rechaza.

### 2.1 `facts.platform` — lo que la plataforma sirve de verdad (`ape.brain.platform/1`)

Observación de **solo lectura** (`server/platform_facts.py`): no escribe, no reinicia y no
edita módulos; solo `stat`, `readlink`, lectura de bytes y SQLite en `mode=ro`. Lo verifica
`tests/test-platform-facts.py` (árbol de fixtures intacto y fuente sin ninguna vía de escritura).

| Hecho | Fuente medida (VPS) | Campos |
|---|---|---|
| `resolve_php` | `/var/www/html/resolve.php` | `sha256`, `size`, `mtime_ms`, `status`, `reason` |
| `pulse_wrap` | `/opt/ape-pulse/ape-pulse-wrap.js` | `sha256`, `size`, `mtime_ms`, `status`, `reason` |
| `jit` | `/opt/ape-jit/current` (symlink) y `/opt/ape-jit/.reconciled` | `release`, `release_dir`, `release_source` (`symlink`\|`meta.json`), `aligned`, `meta{version,channels,at,at_raw,size,mtime_ms}`, `reconciled{at,at_raw,release,list_path,list_size,list_mtime_ms,mtime_ms}` |
| `devstate` | `/dev/shm/ape_devstate_<ip>.json` (log_by_lua de `/omega/open`, `ape_mesh.php:93-99`) + `/dev/shm/ape_dev_ip/<nombre>` | `ip`, `ip_source` (`device_ip`\|`ape_dev_ip`), `selection` (`device_ip`\|`ape_dev_ip`\|`freshest`), `ts`, `channel_id`, `codec_hint`, `resolution_hint`, `content_type`, `files_total`, `fresh_window_s` (300 s, `ape_mesh.php:95`) |
| `policy` | `/opt/netshield/data/conviva.db` (`$CONVIVA_DB_PATH`), tabla `policy_deltas` (`ape_mesh.php:298-330`) | `db_path`, `ttl_default_s` (900), `allowlist_keys` (21, espejo de `ape_ff_settings_ns_map()`), `read_mode` (`ro`\|`ro+immutable`), `consistency` (`locked`\|`quiescent_snapshot`), `device_setting_rows_total`, `last_device_setting{id,created_at,expires_at,target_device_id,priority,source,settings_total,applicable[],dropped[],namespaces[]}` |
| `flags.APE_4K_BRIDGE_ENABLED` | pool PHP-FPM (`/etc/php/8.3/fpm/pool.d/*.conf`) | `effective` (`raw == "1"`, como `ape-feedforward-stream.php:103`), `raw`, `conflict`, `occurrences[{file,line,raw}]`, `brain_process_env` |
| `missing` | — | lista de secciones en `N/D` (p. ej. `["devstate"]`) |

Reglas:

- **N/D, nunca cero.** Cada sección trae `status` (`OBSERVED`\|`N/D`) y un `reason` tipado
  (`missing`, `missing_root`, `missing_dir`, `no_files`, `no_file_for_ip`, `malformed_json`,
  `file_too_large`, `flag_not_declared`, `conflicting_values`, `no_device_setting`, …). Un
  fichero de 0 bytes **sí** es `OBSERVED` (existe y se mide).
- **Sin reloj dentro de `facts`.** `facts_digest` solo cambia si cambian los ficheros o la
  base: así el cooldown del gobernador LLM y el dedupe de la directiva siguen valiendo. La
  edad y la vigencia se derivan con un `now` explícito en la **vista**
  `ape.brain.platform.view/1` (`doc["platform"]` de `brain-state.json`):
  `devstate{age_s,fresh}`, `jit{reconciled_age_s,aligned}`,
  `policy{rows_total,by_type,vigentes_total,device_delta,matched_by}` y
  `flags{effective,raw,brain_process_env}`.
- **Vigencia = la consulta del SSE.** `policy_live()` replica `device-setting` + no expirado
  + `target_device_id` global (`NULL`/`''`/`'*'`) o del device, `ORDER BY id DESC LIMIT 1`
  (`ape_mesh.php:552-558`); `matched_by` declara si casó por `device_id`, `device_name` o
  `global`.
- **Correlación de device.** El productor `pq-profile-sync` etiqueta el delta con el **nombre
  legacy** (`firestick-cali`), no con el id AURE de 32 hex, y la muestra de estado está keyed
  por IP. El puente medido es `/dev/shm/ape_dev_ip/<nombre>` = `IP:ts`; el cerebro acepta
  `--device-name` (y `--device-ip`) y, si no hay puente, declara `selection: freshest` en vez
  de fingir que la muestra es de ese device.
  **No se ata por nombre legacy sin mapa medido** (decisión del capitán, 2026-12-09):
  `firestick-cali` es una etiqueta histórica del productor y el device físico es MiTV-AFMU1;
  sin correspondencia medida, el hecho queda `N/D` (`matched_by: null`) en vez de atribuir
  el delta al device equivocado. Se activará cuando el productor escriba el id AURE o el
  device reporte su nombre, y entonces `matched_by: device_name` con prueba.
- **Hecho crudo vs atribución.** `facts.platform.policy.last_device_setting` publica el último
  delta **global** con su `target_device_id` legacy, pero **no lo atribuye** a nuestro device;
  la atribución sólo existe en la vista (`doc["platform"].policy.device_delta` + `matched_by`)
  y, sin correspondencia medida, es `null`. Así la decisión de no atar no oculta el hecho:
  evita atribuirlo.
- **Unidades declaradas.** `meta.json` y `.reconciled` publican `at` en **milisegundos**
  (coincide con `mtimeMs`): se normaliza a segundos en `at` y el crudo queda en `at_raw`.
- **SQLite bajo `ProtectSystem=strict` (medido).** Con `/` en solo lectura, `mode=ro`
  falla con `unable to open database file`: SQLite abre perezoso y el `O_RDWR` recibe
  `EROFS` en la primera lectura. El lector prueba `mode=ro` con I/O real y, si no puede,
  usa `immutable=1` **con guardas**: sin `-journal`/`-wal`/`-shm` de un escritor en curso
  (`writer_active`) y con tamaño + `mtime_ns` idénticos antes y después
  (`changed_during_read`). Si una guarda no se cumple: N/D, nunca una lectura a medias.
  En la práctica el servicio lee `ro+immutable` / `quiescent_snapshot` y lo declara.

Recibo medido el 2026-12-09 20:5x UTC (solo lectura, sin desplegar nada):

| Dato | Valor |
|---|---|
| `resolve.php` desplegado | 8.728 B, `sha256 3369874f…` = `vps/production_mirror/resolve.php` (el APE 2.0 **sí** está desplegado; `docs/RESOLVE-APE.md` §7 se corrigió el mismo día con la medida y el `31e13a03…` de 42.620 B queda como copia de rollback) |
| `ape-pulse-wrap.js` | 1.650 B, `sha256 dcee5d48…` |
| `ape-jit` | release `20261209204158-7xky` (symlink) y, minutos después, `20261209210658-4jve`: 26.525 canales, `.reconciled` **alineado** (el JIT publica cada pocos minutos: por eso se mide, no se recuerda) |
| `devstate` | En producción `N/D` (`no_files`: el unit no pasa `--device-name`). Medición manual con el puente nombre→IP: `N/D` (`no_file_for_ip`) — hay `ape_dev_ip/firestick-cali` → `181.63.176.21`, pero no `ape_devstate_181.63.176.21.json`; el device no está ruteando por `/omega/open` |
| `policy_deltas` | 27.61x filas; último `device-setting` **global** (no atribuido) id 27613 (`pq-profile-sync`, `firestick-cali`, prioridad 80): 28 settings, **13 aplicables** (levers VPP) y 15 descartados por el allowlist; 2 vigentes |
| `APE_4K_BRIDGE_ENABLED` | `effective: true` (`www.conf:509`, `raw "1"`), `brain_process_env: null`: el cerebro **no** consume ese flag |

### 2.2 `session.error` — el error de MediaSession como hecho (t6)

El payload de `/ape/ott/ott-session` (`ape.ott.media_session/1`) acepta desde el build 700 una
clave **opcional** `session.error`; un payload 699 sin ella sigue siendo válido y el hecho queda
`null` (nunca se inventa). Con ella, `HOLD_AUDIO_ROUTE` y `TRIAGE` dejan de ser inalcanzables con
datos reales.

- Saneado **en el ingreso** (`server/ott_session.py:sanitize_error`): URLs → `[url]`,
  asignaciones `token|secret|password|authorization|cookie|bearer = …` → `[redacted]`, se
  eliminan caracteres de control y se colapsa el espacio; **máximo 160 caracteres**. `""` y
  `null` quedan `None`. No es texto libre sin límite: es una pista de ruta.
- Se persiste en `publication.error` del estado y en la fila `ott-session-events.jsonl`; el
  digest del evento solo incorpora el error cuando existe (los digests 699 no cambian).
- `quality_brain_service.facts_from` lo mapea a `session.error` y vuelve a redactar (defensa en
  profundidad: no confía en su entrada) y `qb.sanitize` limita a 240 caracteres.
  `session.state` ya lleva `state_name`, así que un `state_name="ERROR"` se ve como `ERROR`.
- El `advice` **no** devuelve el texto del error: la directiva lleva decisión, `reason_code` y
  settings app-level; el error no sale del VPS.
- Pruebas: `tests/test-ott-session.py` (699 válido, 700 saneado, tipo/longitud, claves
  desconocidas), `tests/test-quality-brain.py::SessionErrorFacts` (audio → `HOLD_AUDIO_ROUTE`,
  desconocido → `TRIAGE`, sin fugas) y `tests/test-brain-advice-http.py`
  (`test_media_session_error_becomes_a_hold_audio_route_directive`: payload 700 → estado →
  cerebro → `GET /ape/ott/brain/advice` con `{"osd_state":"AUDIO_ROUTE"}`).

### 2.3 Frescura, reloj y alcance (t41)

- **Facts sin reloj.** `at_unix` se elimina de los hechos antes de digerir
  (`_facts`): el `facts_digest` no cambia segundo a segundo. El reloj vive en el
  `advice.at_unix` y en la vista del servicio. `contract_violations()` reporta la
  violación para corregir al productor (el espejo del APK añade `at_unix`).
- **Frescura envejecida.** `publication.updated_at_unix` llega en los hechos y el
  cerebro calcula `age_s` con su reloj: edad > `DEFAULT_MEASUREMENT_TTL_S` (30 s)
  → `OBSERVE`/`STALE_MEASUREMENT` (no se sube buffer ni se reintenta con datos
  viejos). `measurement_fresh=false` → `OBSERVE`/`NO_FRESH_MEASUREMENT`.
- **Alcance de publicación (T5-B9).** El servicio publica el fichero del **último
  device que reportó** (`state.last_device`); el estado declara
  `advice_scope: LAST_DEVICE_ONLY`. Con varios devices, los demás conservan su
  fichero hasta que expire su TTL: es un límite declarado, no una promesa.

## 3. Reglas deterministas

| Hecho | Decisión |
|---|---|
| PLAYING + publicación fresca + búfer ≥ suelo | `HOLD` (0 tokens) |
| PLAYING + búfer < suelo del perfil | `RAISE_BUFFER` con `buffer_target_ms = suelo` |
| INACTIVE + error de ruta de audio | `HOLD_AUDIO_ROUTE` (sin zap) |
| INACTIVE + segmento 4xx + TS 2xx | `FAILOVER_TS` |
| INACTIVE + 4xx persistente | `RETRY_BACKOFF` (1 s, 2 s) → `FAILOVER_SOURCE` |
| Congelamiento | `RECOVER_ZAP` (máx. 2 intentos, ventana 30 s) |
| Sin medición fresca | `OBSERVE` (N/D, sin acción) |
| Error no clasificado | `TRIAGE` (solo LLM con presupuesto) |

Mismos hechos → mismo `facts_digest` → misma decisión. El búfer y los umbrales salen del maestro integrado; no se inventan.

### 3.1 Matriz de alcanzabilidad (F-2 / t41)

El productor vivo **no entrega** `probe` ni `player.freeze` (hoy: `probe={}` y sin
`player`), así que las ramas que dependen de ellos no se alcanzan. La matriz se
publica en `brain-state.json` (`reachability`) y `quality_brain.reachability()`
la calcula; una decisión `N/D` **no se presenta como operativa**.

| Decisión | Productor del hecho | Estado vivo |
|---|---|---|
| `HOLD`, `OBSERVE`, `TRIAGE`, `HOLD_AUDIO_ROUTE` | publicación/sesión | **vivo** |
| `RAISE_BUFFER` | `publication.buffer_ms` + `buffer_floor_ms` | vivo si hay medición |
| `RECOVER_ZAP` | `player.freeze` | **N/D** (`PLAYER_FREEZE_NOT_MEASURED`) |
| `RETRY_BACKOFF`, `FAILOVER_TS`, `FAILOVER_SOURCE` | `probe.{manifest,segment,ts}_status` | **N/D** (`PROBE_NOT_MEASURED`) |
| `DOWNGRADE_PROFILE` | perfil/medición de calidad | **N/D** (`NOT_IMPLEMENTED`) |
| `HOLD_NATIVE` | TRIAGE del LLM gobernado | **N/D** (`LLM_TRIAGE_ONLY`) |
| `SURFACE_ERROR` | puerta (no el cerebro) | **N/D** (`GATE_ONLY`) |

Deuda: poblar `probe`/`player.freeze` con sonda medida (o retirar esas ramas del
discurso operativo, que es lo que ya hace esta matriz).

## 4. LLM gobernado

- Solo se consulta en `TRIAGE`, nunca en régimen estable.
- Modelo `deepseek-chat` (endpoint y modelo configurables), clave leída de archivo 0600 (`/opt/ape-jit/llm-key.json` por defecto). Nunca se registra ni se devuelve.
- Presupuesto: 60 llamadas/día y 40.000 tokens/día (configurable), cooldown 300 s, digest deduplicado, prompt saneado sin URLs ni credenciales, respuesta JSON validada contra la allowlist.
- Si no hay presupuesto, falla o propone algo inválido: la decisión determinista sigue (nunca el modelo solo).

### 4.1 Frontera de datos del LLM (t41/T5-B6)

El prompt de TRIAGE **no** lleva: `platform` (se excluye entero), `device_id`
(→ `[device]`), IPs (→ `[ip]`), rutas absolutas (→ `[path]`) ni URLs (→ `[url]`,
desde `sanitize`). El payload declara `privacy` con esas cuatro fronteras. El
destino sigue siendo externo: solo se llama en TRIAGE y dentro del presupuesto;
sin clave o sin presupuesto, la decisión determinista sigue. `Privacy` en
`tests/test-quality-llm.py` falla si un hecho privado reaparece en el prompt.

## 5. Servicio y API

- `ape-quality-brain.service`: root, `ProtectSystem=strict`, `ReadWritePaths=/var/lib/ape-ott-api /var/lib/ape-quality-brain`, `Restart=always`, tick 10 s.
- Instalación: `vps/quality-brain/install.sh`; retirada: `rollback.sh` (conserva estado).
- API:
  - `GET /ape/ott/brain/state` — hechos, advice, LLM y presupuesto (token de lectura).
  - `GET /ape/ott/brain/budget` — ledger del día (token de lectura).
  - `GET /ape/ott/brain/advice` — directiva app-level **por dispositivo**: credencial de
    instalación AURE + `X-APE-Device-ID` propio; `200` si hay publicación fresca, `404`/N-D si
    no hay publicación fresca o el device no coincide, `503` si la publicación es ilegible o
    está alterada. Contrato completo: `docs/BRAIN-ADVICE-CONTRACT.md`.
- Fase 1 publica `brain-advice/<device_id>.json` (TTL 30 s, dedupe por identidad de directiva)
  y **no escribe `policy_deltas`** ni settings de sistema: la allowlist del SSE
  (`ape_ff_settings_ns_map`) solo contiene claves Android/PQ y el lector VPP es *último-gana*
  por device, así que un segundo productor pisaría PQ sin aplicar nada. La escritura VPP es
  fase 2, flag `APE_BRAIN_VPP_WRITE` por defecto `0`, no implementada.

## 6. SLO y límites (lo medido; lo no medido es N/D)

Esta sección sustituye a la anterior (t41/T5-B2), que prometía garantías que el
código no cumple. Cada fila es lo que el código desplegado **hace hoy**, con la
prueba que lo fija. Si algo no se mide, se dice **N/D**: prohibido prometer.

| Capacidad | Estado real medido | Prueba |
|---|---|---|
| Régimen estable (sin TRIAGE) | 0 llamadas LLM; el presupuesto no se toca | `test_playing_fresh_is_hold_with_zero_tokens`, `Governor` |
| 4xx de origen (manifiesto/segmento) | **detectado y clasificado**: `SOURCE_4XX` → `RETRY_BACKOFF` (1 s, 2 s) → `FAILOVER_SOURCE`; segmento 4xx + TS 2xx → `FAILOVER_TS` | `test_4xx_backoff_then_failover`, `test_hls_chain_unplayable_ts_reachable` |
| 5xx de origen | **clasificado** como `TRIAGE`/`UPSTREAM_5XX`; **sin** rama de reintento ni failover (deuda declarada) | `test_5xx_is_triage_without_recovery` |
| reintentos / failover | **declarados, no cableados** en la 700: el cerebro emite `retry_*`/`zap_*` de la allowlist y el consumidor 700 los marca `wired:declared` | t5-B2; README de la 700 |
| congelamiento (`player.freeze`) | **detectado** si el productor lo reporta (`RECOVER_ZAP`); **no hay recuperación automática** (`PlaybackGuardRunner` no la ejecuta) y hoy el productor **no lo reporta** → `N/D` en la matriz | `test_freeze_recovers`, `reachability` |
| frescura de la medición | **envejecida en el servidor** con `publication.updated_at_unix` + TTL 30 s: superado el TTL → `OBSERVE`/`STALE_MEASUREMENT`; sin medición → `OBSERVE`/`NO_FRESH_MEASUREMENT` | `Freshness`, `test_stale_is_observe_only` |
| búfer ≥ suelo del perfil (≥99 % de muestras frescas) | **objetivo, no SLO**: no hay ventana ni recibo que lo mida. Con suelo y búfer por debajo → `RAISE_BUFFER` | t5-B2; `Buffer` |
| 100 % de 4xx/5xx “clasificados” | **no se afirma**. 4xx y 5xx tienen rama determinista; un error no clasificado cae en `TRIAGE`/`UNCLASSIFIED_ERROR` (se declara, no se resuelve) | t41; `test_unknown_error_is_triage` |
| recuperación ≤ 3 s | **no se afirma**: no existe recuperación automática medida (`freezeMs=4000`, el runner no recupera) | t5-B2 |
| LLM gobernado | solo en TRIAGE y con presupuesto (60 llamadas / 40k tokens día); la frontera de datos excluye `platform` y redacta `device_id`, IPs, rutas y URLs | `test_prompt_is_bounded_and_clean`, `Privacy` |

**Lo que no se garantiza** (terceros): eliminar los 4xx/5xx del proveedor ni los
congelamientos internos de OTT. Se **detectan y se declaran**; la recuperación
automática no está cableada en la 700 y no se promete.

**SLO de búfer**: objetivo, sin ventana ni recibo → **N/D** hasta que exista un
recibo con ventana y umbral medidos.

## 7. Siguiente

- APK 700: asset `quality-master.json` + motor determinista + consumidor de directivas + guardián; build desde el árbol 699 y firma con el keystore debug (certificado `1935b440…`).
