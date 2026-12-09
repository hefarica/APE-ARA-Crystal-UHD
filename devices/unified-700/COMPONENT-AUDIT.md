# Auditoría de componentes del 699 antes de añadir nada (APK 700)

Regla de la tarea: **primero se audita y se reutiliza**; solo se añade lo que falta.
Este documento mide qué hay en el árbol 699 exacto
(`versionCode 699`, `4.0.7-unified-699-media-session-bridge`) y qué decisión toma
la 700 con cada componente. Los números de línea son del árbol 699.

## Reutilizado sin cambios

| Componente (699) | Qué hace | Uso en 700 |
|---|---|---|
| `FeedForwardClient.kt` (80) | SSE del VPS, device-keyed, `event: presets` → `device_settings` | **Intacto.** Sigue siendo el único canal de device_settings; el cerebro **no** lo duplica. |
| `SyncProtocol.kt` (323) / `SyncLoop.kt` (265) / `SyncClient.kt` / `SyncStore.kt` | `/sync` D3 staged, offline-first, HMAC, ETag | **Intacto.** La 700 no habla `/sync` ni añade un segundo contrato. |
| `SettingsApplier.kt` (379) + `SettingsCatalog.kt` (44) | Escribe settings Android con allowlist y `KeyGuard` | **No lo usa el cerebro.** El catálogo del cerebro es app-level; las claves de sistema se rechazan antes de llegar aquí. |
| `llm/LlmOperatorApplier.kt` (110) | Catálogo cerrado de perillas del operario LLM: enum de rutinas/procesos, prohibición de tocar estructura/código, máximo 5 deltas, tipos y rangos | **Reutilizado como doctrina**, no como código: la 700 aplica el mismo patrón (catálogo cerrado, tipos/rangos, rechazo de claves de sistema) en `QualityMaster.checkSettings`. |
| `PrismaProfile.kt` (211) | Plan de mejora por canal desde la metadata de la lista | **Intacto.** El `profile_id` del cerebro es app-level y **no** se inyecta en el plan de canal (no se mezclan fuentes). |
| `ApePlayer.kt` (617) / `BitrateGuard.kt` (256) / `QoEReporter.kt` (193) | Reproductor Media3, banda por origen×salida, QoE | **Intactos**, pero consumen `PlaybackPolicy.fromSync` (ApePlayer:77-86, BitrateGuard:136-137) ⇒ reciben el `buffer_target_ms` de la directiva sin cambiar una línea suya. |
| `ExtShimOtt.kt` (978) + `ExtShimOttApply/Bridge` | Tag `#EXTSHIMOTT` por canal | **Intactos.** La 700 no emite `video-filter` ni `#KODIPROP`: `delivery.filters = not_applied` (directiva v1.3, A5/t7). |
| `BufferPolicy.kt` (14) | Piso de búfer 60 % (contrato I15) | **Intacto**; el asset lo declara (`buffer.app_floor_pct = 60`). |
| `Config.kt` (271) | Prefs, tokens, `vpsBase` | **Reutilizado** (`vpsBase`) sin cambios. |
| `com/ape/aure/AureTransport.java` | Credencial de instalación (Keystore) + `device_id` de 32 hex | **Reutilizado** por `BrainClient` (`token()`, `id()`), sin cambios. |

## Extendido (cambio mínimo y declarado)

| Componente | Cambio 700 | Por qué |
|---|---|---|
| `AgentService.kt` (519) | Arranca `BrainClient` (poll TTL) y `PlaybackGuardRunner`; los para en `onDestroy` | Es el único sitio donde ya viven los módulos del daemon (SSE, QoE, `/sync`, shim). |
| `OttCompanionMonitor.kt` (417) | Publica hechos (`lastStateName/Position/Buffer/Error/SessionSeq`) y añade `session.error` al payload `ape.ott.media_session/1` | El guard necesita la posición/búfer **publicados** por OTT; el error de MediaSession cierra el contrato de t6 (`HOLD_AUDIO_ROUTE` con datos reales). |
| `PlaybackPolicy.kt` (87) | Búfer app-level desde la directiva (`bufferMinSeconds()`), si está fresca | Entrega real del lever `buffer_target_ms` al reproductor existente. |
| `AraStatus.kt` (141) | Superficie de panel: estado/decision/digest/dedupe/expiración, claves aplicadas e ignoradas, recibos del guard, decisión local y acuerdo | Lo que se aplicó, con procedencia; no es telemetría inventada. |
| `HomologationValidator.kt` (525) | Usa el JSON estricto/canónico **compartido** (`Json.kt`) en vez de su copia privada | Dos copias del mismo algoritmo serían dos verdades; su propia suite sigue pasando. |
| `app/build.gradle.kts` | `versionCode 700`, `versionName 4.0.8-unified-700-quality-spine`, campos de contrato | Identidad del candidato. |

## Auditado y NO cableado (con razón medida)

| Componente | Hallazgo | Decisión |
|---|---|---|
| `com/ape/fluid/core/PlaybackGuard.java` (243) | **Sí tiene llamadores**: `FluidBridge.java:307` lo instancia y lo alimenta con callbacks reales de frames/posición del **jugador propio** (`:389`, `:445-463`, `:472-493`). Su `Config` es final al construir el bridge. | La 700 **no** lo re-cablea: la sesión de OTT es de una app ajena y no publica callbacks de frame, así que alimentarlo desde MediaSession sería inventar señales. El guard de 700 es un watchdog sobre hechos **publicados** (posición/búfer) y solo declara. Consecuencia declarada: `retry_attempts`/`retry_backoff_ms` quedan `wired: declared` (deuda para la ruta OMEGA / jugador propio). |
| `App`/`PlayerHub`/`OttOsdStatus` | La selección de player y el OSD dependen de decisiones de UI que esta tarea no tiene | `player_hint` y `osd_state` se validan, se guardan y se muestran; **no** se cablean (`wired: declared`). |

## Añadido (lo que faltaba de verdad)

| Fichero nuevo | Responsabilidad |
|---|---|
| `Json.kt` | JSON estricto + canónico + SHA-256 compartido (extraído del validador existente). |
| `quality/QualityMaster.kt` | Valida el asset y expone perfiles, piso de búfer, slots, catálogo cerrado y mapa de perillas. Fail-closed. |
| `quality/QualitySpine.kt` | Espejo determinista del cerebro (12 ramas, canónico, digests, dedupe, slot). |
| `quality/AdviceValidator.kt` | Consumidor: schema, estado, scope, caducidad, digest recalculado, catálogo, `effect`, cadencia. |
| `quality/BrainClient.kt` | `GET /ape/ott/brain/advice` de solo lectura, por dispositivo, con TTL del servidor. |
| `quality/QualityDirective.kt` | Directiva vigente + store + volcado al panel. Conserva la última config válida ante N/D. |
| `quality/PlaybackGuard.kt` | Watchdog puro: congelación, arranque, buffering, error, recibos acotados, presupuesto de recuperación. |
| `quality/PlaybackGuardRunner.kt` | Glue Android: lee los hechos del monitor, aplica la directiva, publica veredicto/recibos y la decisión local. |
| `quality/QualityMasterAsset.kt` | Carga y valida el asset desde `assets/`. |
| `app/src/test/.../quality/*Test.kt` (4) | Vectores dorados del Python desplegado, negativos, guard y asset. |

## Fronteras que la 700 respeta (y dónde se comprueban)

- **Sin escrituras de sistema**: `grep -R "android.provider.Settings"` no aparece en
  `quality/`; `QualityMaster.checkSettings` rechaza `pq_*`, `ai_*`, `aipq_*`,
  `aisr_*`, `com.amazon.tv.*`, `match_content_frame_rate`, `hdr_conversion_mode`.
- **Sin duplicar canales**: `BrainClient.PATH` es solo `GET /ape/ott/brain/advice`;
  ni SSE ni `/sync`.
- **Sin acciones**: el guard devuelve recibos y `recoveryAllowed`; no hay zapeo,
  reinicio de player ni cambio de canal en el código nuevo.
- **Sin filtros declarados**: `delivery.filters = not_applied`,
  `video_filter_emitted = false`, y el asset marca las etapas como referencia.
- **Sin instalar ni publicar**: `verify-700.py` escribe `installed: false`,
  `published: false`, `promoted_to_stable: false`.
