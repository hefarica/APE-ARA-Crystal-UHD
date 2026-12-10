# APE Unified 700 — médula de calidad + directiva app-level del cerebro

Candidato **no instalado y no publicado**. `versionCode 700`,
`versionName 4.0.8-unified-700-quality-spine`, firmado con la identidad **debug
pineada** `1935b440…` (la misma que usan los 69x), `release` no debuggable.

Este directorio contiene **solo** el delta de la 700 y su receta reproducible:

| Fichero | Qué es |
|---|---|
| `make-quality-master.py` | Genera el asset compacto `quality-master.json` desde la SSOT del repositorio (Maestro LAB v9.4.2 + maestro APE-Fusion + `channel_master.py` + `quality_brain.py`). `--check` falla si hay deriva. |
| `quality-master.json` | El asset **exacto** que viaja en el APK (36 KB). Lleva `integrity.self_sha256`. |
| `make-brain-vectors.py` | Genera los vectores dorados ejecutando el **Python desplegado** (12 ramas de decisión, 10 negativos de recibo, slots, búferes, canónico). `--check` falla si el cerebro cambia. |
| `brain-vectors.json` | Los vectores que compila la suite JUnit. |
| `source/` | El código nuevo (9 ficheros Kotlin + 4 suites JUnit). Nada de fuente privada. |
| `prepare-quality-spine.py` | Copia un árbol 699 exacto, verifica que lo es, aplica el delta y emite `quality-spine-source-receipt.json` (sha256 por fichero). |
| `verify-700.py` | Mide el APK construido (sha256, versión, firma, asset, ausencia de fuentes) y, **solo si se pide** (`--write-evidence` o `--out`), escribe `build-evidence.json`. Por defecto no escribe nada (D-05). |
| `COMPONENT-AUDIT.md` | Auditoría de los componentes del 699: qué se reutiliza, qué se extiende y qué no se toca, con la razón. |

## Qué hace la 700 (y qué no)

**Impregnación (médula).** El asset compacto lleva los 12 perfiles / 84 etapas /
60 celdas / 13 normas del Maestro integrado, la escalera de slots del envoltorio
real (`\b(8K|4320)\b` → P0 … `\b(SD|480)\b` → P5, escalada premium, altura medida
manda, `.5` solo explícitos), el **piso de búfer por perfil** (`playerBuffer` del
maestro APE-Fusion: el mismo número que usa el cerebro: P0 25333 ms, P3 10667 ms,
P5 6667 ms), la cascada de códecs y la regla de fallback, y el **catálogo cerrado
de 9 perillas** app-level con el mapa al componente existente que las consume.

**BrainClient (mínimo).** `GET /ape/ott/brain/advice` con la credencial de
instalación AURE y `X-APE-Device-ID` de esa misma instalación (32 hex). Cadencia
por TTL del servidor (renueva al 80 % del restante, techo 30 s), cuerpo acotado a
64 KiB, `no-store`. Valida y entrega; **no decide**.

**Lo que se aplica (live, 5 perillas).**

| Perilla | Consumidor existente |
|---|---|
| `buffer_target_ms` | `PlaybackPolicy.fromSync` → `ApePlayer` (LoadControl) y `BitrateGuard` |
| `guard_enabled`, `zap_max_attempts`, `zap_window_s` | `quality.PlaybackGuard` (watchdog/receipts) |
| `profile_id` | entrada del cálculo local (piso de búfer del slot + hechos) |

**Lo que solo se declara (4 perillas).** `retry_attempts`, `retry_backoff_ms`,
`osd_state`, `player_hint` se validan, se guardan y se muestran con su
procedencia, pero la 700 no las cablea: `retry_*` pertenece a
`com.ape.fluid.core.PlaybackGuard` (jugador propio, `Config` final al arrancar el
bridge) y `osd_state`/`player_hint` requieren una decisión de UI que esta tarea no
tiene. El asset lo dice (`levers.mapping[].wired = live|declared`) y hay test.

**Nunca.**

- No escribe `settings put global|system|secure`: las claves de sistema
  Android/PQ (`pq_*`, `ai_*`, `aipq_*`, `aisr_*`, `com.amazon.tv.*`,
  `match_content_frame_rate`, `hdr_conversion_mode`) hacen **rechazar el recibo
  entero**; una clave desconocida se ignora y se declara (contrato §4.4).
- No duplica el bus SSE (`FeedForwardClient`) ni el contrato `/sync` (`SyncLoop`):
  son los únicos canales existentes y quedan intactos.
- No zapea, no reinicia el reproductor: el guard **declara** y deja recibo;
  `recoveryAllowed` es información, no una acción.
- No entrega filtros por etiqueta de OTT: `delivery.filters = not_applied` y
  `video_filter_emitted = false` (directiva v1.3; el parser de OTT ignora
  `#EXTVLCOPT:video-filter`, medido A5/t7 el 2026-12-09).
- No instala, no publica y no promueve a stable.

## Receta reproducible

```bash
# 1) Asset y vectores desde la SSOT del repositorio
python devices/unified-700/make-quality-master.py --out devices/unified-700/quality-master.json
python devices/unified-700/make-brain-vectors.py  --out devices/unified-700/brain-vectors.json

# 2) Árbol de trabajo desde el 699 exacto (fuera del repositorio)
python devices/unified-700/prepare-quality-spine.py \
  --source "<árbol 699>" --destination "<destino ausente>"

# 3) Pruebas + build release (JDK 17 + SDK 34; el wrapper usa Gradle 8.5)
cd "<destino>"
./gradlew --offline :app:testReleaseUnitTest
./gradlew --offline :app:assembleRelease

# 4) Medición del artefacto (compara la superficie con el 699).
#    Por defecto SOLO mide e imprime: no toca build-evidence.json (D-05).
python devices/unified-700/verify-700.py \
  --apk "<destino>/app/build/outputs/apk/release/app-release.apk" \
  --tests-report "<destino>/app/build/test-results/testReleaseUnitTest" \
  --reference-apk "<699.apk>"

# 4-bis) Persistir el recibo: decisión explícita.
#   --write-evidence  → devices/unified-700/build-evidence.json (recibo versionado)
#   --out <ruta>      → otra ruta (p. ej. el recibo de otra versión)
python devices/unified-700/verify-700.py \
  --apk "<destino>/app/build/outputs/apk/release/app-release.apk" \
  --tests-report "<destino>/app/build/test-results/testReleaseUnitTest" \
  --reference-apk "<699.apk>" \
  --write-evidence
```

`prepare-quality-spine.py` exige que la fuente sea la 699 exacta
(`versionCode = 699`, `versionName = "4.0.7-unified-699-media-session-bridge"`),
que cada ancla de parche aparezca **una sola vez**, que el código nuevo no cruce
10 fronteras prohibidas (settings de Android, procesos, ficheros, etiquetas de
lista) y escribe un recibo con sha256 de todo lo añadido y lo cambiado. No copia
fuentes privadas al repositorio.

`verify-700.py` falla si el APK no es `com.ape.crystalagent` 700, si es
debuggable, si la firma no es `1935b440…`, si el asset del APK no coincide con el
del repositorio o si la superficie crece: **mismos 14 permisos** y mismos
componentes (7 activities, 5 services, 3 providers) que el 699.

**Escribir evidencia es opt-in (D-05).** El recibo `build-evidence.json` describe
un artefacto concreto (el del APK instalado); un runbook que ejecute el verificador
no puede reescribirlo por accidente. Sin flags, el verificador mide, imprime y
declara `sin escritura (por defecto, D-05)`. Para persistir: `--write-evidence`
(ruta versionada) o `--out <ruta>` (ruta explícita, gana sobre el flag). `--no-write`
se mantiene aceptado como histórico y equivale al comportamiento por defecto.
Regresión: `python tests/test-verify-700-evidence.py` (9 pruebas: decisión de
escritura, CLI por defecto sin mutación con hash y `git status` antes/después,
`--out` y `--write-evidence` sí escriben).

## Contrato de la directiva (resumen; la fuente es `docs/BRAIN-ADVICE-CONTRACT.md`)

1. Aplicar solo con `200`, `state == FRESH`, `device_id` == el propio, `digest`
   device-bound **recalculado** y no caducado (caducidad estricta; la tolerancia
   de 5 s solo aplica a `issued_at`).
2. `404`/`503` ⇒ conservar la última configuración app válida, **no** resetear,
   **no** zapear; declarar `N/D` con el motivo.
3. `dedupe.key` igual al último aplicado y estado local sin cambios ⇒ no
   reaplicar; sí renovar frescura.
4. Sin asset válido no hay médula: todo queda `N/D` (no se inventan valores).

## Evidencia

- `quality-spine-source-receipt.json` — source 699, delta aplicado, sha256.
- `build-evidence.json` — APK sha256/bytes, versión, firma, asset dentro del APK,
  pruebas ejecutadas, toolchain, y `installed/published/promoted_to_stable: false`.
- `devices/unified-700/COMPONENT-AUDIT.md` — reutilización medida del 699.
