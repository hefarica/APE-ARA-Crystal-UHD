# APE Unified 701 — AgentService declarado + médula ejecutable (T5-B1) y hechos sin reloj (T5-B5)

Reparación **P0** de dos hallazgos de la revisión t5. Candidato **no instalado y no publicado**:
A0 autoriza la instalación. `versionCode 701` / `4.0.9-unified-701-agent-service`, misma
`com.ape.crystalagent` y **misma firma** (`1935b440…`) que 689…700. Sin downgrade.

---

## 1 · T5-B1 — por qué la médula nunca se ejecutó (medido)

`AgentService` es el **único** llamador de `QualityMasterAsset.load`, `BrainClient.<init>` y
`PlaybackGuardRunner.start`. No estaba declarado en `AndroidManifest.xml`:

| Comprobación sobre el APK 700 instalado (`c1702e8c…`) | Resultado |
|---|---|
| `aapt2 dump xmltree` → `<service>` | 5, **ninguno** `AgentService` |
| string pool del manifiesto (UTF-16) | **sin** `AgentService` |
| `dumpsys activity services` en el equipo | solo `OttListener` + `OttCompanionMonitor` |
| `logcat` (incluye la instalación) | **0** líneas `ApeAgentService`/`ApeQualityMaster`/`ApeBrainClient`/`ApePlaybackGuard` |
| `GET /ape/ott/brain/advice` desde el equipo | **no se produce** |

`BootReceiver` (que llama `AgentService.start`) tampoco estaba declarado y faltaba
`RECEIVE_BOOT_COMPLETED`. Efecto: `startForegroundService` fallaba en silencio (log nivel W) y el
daemon —SSE, `/sync`, médula, guard— nunca arrancó en 689/690/699/700.

## 2 · Decisión de reparación

Se declaran **los dos** componentes y se añade un **segundo disparador** en un componente ya
declarado y activo, sin abrir UI:

| Pieza | Cambio |
|---|---|
| `AndroidManifest.xml` | `<service com.ape.crystalagent.AgentService exported=false foregroundServiceType=dataSync stopWithTask=false>` · `<receiver com.ape.crystalagent.BootReceiver exported=true>` con `BOOT_COMPLETED` + `QUICKBOOT_POWERON` · `<uses-permission RECEIVE_BOOT_COMPLETED>` |
| `OttCompanionMonitor.onListenerConnected` | `AgentService.ensureRunning(this, "notification_listener")` — el listener lo reengancha el sistema (también tras reboot) y ya estaba declarado |
| `AgentService.start` | un arranque rechazado deja de ser un log nivel W: se registra `E` con clase+mensaje y se declara en `AraStatus.lastStartError` |
| `AraStatus` | `lastStartError`, `lastStartErrorAt` para el plan de device |

Por qué **no** solo mover el arranque al monitor: `AgentService` es el único punto donde vive la
médula (`QualityMasterAsset`, `BrainClient`, `PlaybackGuardRunner`) y sus permisos de foreground
(`FOREGROUND_SERVICE_DATA_SYNC`, ya presente) exigen que el servicio esté declarado. El monitor
añade una vía de arranque **adicional**, no sustituye la declaración.

`CaptureWatchdogService` (auto-reparación del daemon) sigue **sin declarar** y se documenta: su
`startForeground` necesita un tipo de FGS que no está decidido (captura/MediaProjection) y su único
papel —`AgentService.ensureRunning`— ya queda cubierto por `BootReceiver` + listener + `START_STICKY`.
Es deuda declarada para 702, no un fallo nuevo.

## 3 · T5-B5 — hechos sin reloj

`PlaybackGuard.facts()` añadía `at_unix` (línea 257) y `QualitySpine.advise()` digiere los hechos
saneados ⇒ `facts_digest` y el digest del advice local cambiaban **cada segundo**, rompiendo el
contrato "facts sin reloj" del cerebro (`server/quality_brain.py` + `facts_from` de plataforma).

Fix: `facts()` ya **no** lleva `at_unix` ni el parámetro `nowUnix`; el instante se pasa al advice
(`QualitySpine.advise(facts, master, now)`), que es donde vive `atUnix`. Regresión añadida:
`PlaybackGuardTest.factsHaveNoClockSoTheDigestIsStable` (mismo digest en dos lecturas, sin `at_unix`).

## 3-bis · t30 — procedencia reproducible desde checkout limpio

`make-quality-master.py --check` **no** era reproducible desde un checkout limpio: el asset del 700
(`self_sha256 eb5a667c…`) se generó con `server/LAB-Maestro-v9.4.2.json` en **CRLF** (114.209 B),
mientras el blob de Git es **LF** (112.033 B, `5adabf58…`), que regenera otro asset.

En el 701 los generadores (`devices/unified-701/make-quality-master.py` y `make-brain-vectors.py`)
hashean los **bytes LF-normalizados**, es decir el blob de Git, con `hash_policy` declarado en el
documento. Resultado: `sources[LAB].sha256 = 5adabf58…` (idéntico al blob) y `--check` pasa igual en
un checkout LF que en uno CRLF. Asset 701: `sha256 93e60b89…`, `self_sha256 cf86bd5d…`.
**El 700 y su `quality-spine-source-receipt.json` no se tocan** (siguen describiendo el APK instalado).

## 4 · Delta completo (reproducible)

```
python devices/unified-701/prepare-agent-service-701.py \
  --source "<árbol 700 exacto>" --destination "<árbol 701 ausente>"
```

* Exige que la fuente sea la 700 exacta (`versionCode 700`, `4.0.8-unified-700-…`) y que
  **no** declare ya `AgentService`; si no, aborta.
* 5 parches anclados sobre ficheros de la línea 699/700 (manifiesto, gradle, monitor, servicio, panel)
  + 3 ficheros del overlay propio (T5-B5) copiados desde `source/`
  + 3 ficheros de la médula 701 (asset y vectores con hashes de blob canónico, t30).
* Recibo: [`agent-service-source-receipt.json`](agent-service-source-receipt.json) con el sha256 de
  cada fichero tocado y el del asset. Sin APK y sin fuente privada en el repositorio.

## 5 · Verificación

```
python devices/unified-701/verify-701.py \
  --apk "<701>/app/build/outputs/apk/release/app-release.apk" \
  --tests-report "<701>/app/build/test-results/testReleaseUnitTest" \
  --reference-apk "<700 app-release.apk>" \
  --out devices/unified-701/build-evidence.json
```

Comprueba, sobre el artefacto: `versionCode 701`/`4.0.9-unified-701-agent-service`, release no
debuggable, firma pineada `1935b440…` (v2/v3), **manifiesto**: `AgentService` declarado
`exported=false` + `foregroundServiceType=dataSync`, `BootReceiver` con `BOOT_COMPLETED` y
`QUICKBOOT_POWERON`, `RECEIVE_BOOT_COMPLETED`, y los **dos nombres en el string pool UTF-16** (la
misma comprobación que destapó el defecto); superficie contra el 700: **solo** +`RECEIVE_BOOT_COMPLETED`,
+1 servicio y +1 receptor, sin retiradas; asset `quality-master.json` idéntico y con `self_sha256`
recalculado; **66 tests, 0 fallos** (los 65 del 700 + la regresión T5-B5).

## 6 · Lo que este carril NO hace

No instala, no publica, no cambia la firma, no toca `config/APE-System-Policy.json`
(**el pin sigue en 689**; la decisión `BLOCKED_NEWER` sigue vigente), no usa ADB y no modifica la UI.
La instalación la autoriza y ejecuta A0. Plan de prueba, riesgos y rollback:
[`DEVICE-TEST-PLAN.md`](DEVICE-TEST-PLAN.md).
