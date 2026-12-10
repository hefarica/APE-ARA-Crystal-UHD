# APE Unified 702 — T5-B1 (médula ejecutable) + t41/brain-honest

Candidato **no instalado y no publicado** (A0 autoriza la instalación). Compone la reparación
bloqueante del 701 con el cerebro honesto de t41 y **no toca** el 701 ni el árbol principal.

| | |
|---|---|
| Rama | `build/702-t41` (merge `t41/brain-honest` 1345352 sobre `fix/t5-b1-agent-service-701` bd001ee) |
| Base | árbol 701 exacto (`versionCode 701`, `4.0.9-unified-701-agent-service`, AgentService/BootReceiver declarados) |
| Candidato | `versionCode 702` · `versionName 4.1.0-unified-702-t41` · `com.ape.crystalagent` · firma pineada `1935b440…` |
| Árbol de build | `C:\Users\HFRC\APE Unified 702 t41 Candidate` (copia aislada; el 701 sigue intacto) |
| APK | ver [`build-evidence.json`](build-evidence.json) (sha256, bytes, firma, asset, manifiesto, superficie) |

## Qué aporta cada pieza

**701 (T5-B1).** `AgentService` —único llamador de `QualityMasterAsset`, `BrainClient` y
`PlaybackGuardRunner`— y `BootReceiver` declarados, `RECEIVE_BOOT_COMPLETED`, y un segundo disparador en
`OttCompanionMonitor.onListenerConnected`. Sin esto la médula no se ejecuta (medido en el 700 instalado).
Se hereda también T5-B5 (`PlaybackGuard.facts()` sin reloj).

**t41/brain-honest (1345352).** El cerebro del VPS y **su espejo en la APK**:

| Cambio t41 | Efecto en la app |
|---|---|
| `CLOCK_FACT_KEYS = {"at_unix"}` descartado en `sanitize_facts` | `QualitySpine.sanitizeFacts` descarta `at_unix` en cualquier nivel: `facts_digest` estable |
| frescura por edad (`publication.updated_at_unix`, TTL 30 s) | nueva rama **OBSERVE/STALE_MEASUREMENT** antes de decidir |
| `PLAYING` sin medición fresca | **OBSERVE/NO_FRESH_MEASUREMENT** (antes HOLD/STEADY) |
| `5xx` de origen | **TRIAGE/UPSTREAM_5XX**, sin settings que prometan recuperación |
| `contract_violations()` y `reachability()` | solo servidor: la app no los expone |

El espejo se fija con **14 vectores dorados** (12 históricos + `stale_measurement` + `upstream_5xx`) generados
ejecutando el Python fusionado: si el cerebro y el espejo divergen, la suite falla.

## Reproducir

```bash
# 1) derivados con los generadores canónicos (EOL normalizado, t30) y verificación de deriva
python devices/unified-702/make-quality-master.py --out devices/unified-702/quality-master.json
python devices/unified-702/make-brain-vectors.py  --out devices/unified-702/brain-vectors.json
python devices/unified-702/make-quality-master.py --check devices/unified-702/quality-master.json
python devices/unified-702/make-brain-vectors.py  --check devices/unified-702/brain-vectors.json

# 2) árbol 702 desde el 701 exacto (fuera del repositorio)
python devices/unified-702/prepare-702.py \
  --source "C:\Users\HFRC\APE Unified 701 Agent Service" \
  --destination "C:\Users\HFRC\APE Unified 702 t41 Candidate"

# 3) pruebas + release (JDK 17, SDK 34, Gradle 8.5, --offline)
cd "C:\Users\HFRC\APE Unified 702 t41 Candidate"
<gradle> -p . --offline clean :app:testReleaseUnitTest :app:assembleRelease

# 4) medición (no escribe nada por defecto, D-05)
python devices/unified-702/verify-702.py \
  --apk "C:\Users\HFRC\APE Unified 702 t41 Candidate\app\build\outputs\apk\release\app-release.apk" \
  --tests-report "C:\Users\HFRC\APE Unified 702 t41 Candidate\app\build\test-results\testReleaseUnitTest" \
  --reference-apk "<700 app-release.apk>" \
  --write-evidence      # opt-in: escribe build-evidence.json
```

`prepare-702.py` exige que la fuente sea el **701 exacto** (versionCode/versionName y `AgentService` ya
declarado), que el asset 702 lleve el hash del blob canónico del LAB (`5adabf58…`) y que los vectores tengan
**14 casos**; si algo no cuadra, aborta. `verify-702.py` mantiene la semántica del 700 (sha256, firma
`1935b440…`, asset == repo, superficie) con `versionCode 702` y 66 tests esperados.

## Plan de instalación in-place (para autorización del operador)

1. **Precondición medida**: el equipo tiene **700** instalado (`c1702e8c…`); 702 es `701+1 = 702 > 700` ⇒ cumple
   G2 (monotonía). Si antes se instalara el 701, 702 también es mayor. **Nunca** `-d` ni `pm uninstall`.
2. `adb install -r "<APK 702>"` (replace: conserva datos y `firstInstallTime`; misma firma).
3. Verificación en device (solo lectura): `dumpsys package` = 702; `dumpsys activity services` con
   **AgentService**; logcat `ApeQualityMaster` (asset válido), `ApeBrainClient` (`advice FRESH`),
   `ApePlaybackGuard` (recibos), `ApeBoot`/`ApeAgentService`; **0** líneas `start err`/
   `ForegroundServiceStartNotAllowed`; `GET /ape/ott/brain/advice` **200** del lado servidor en ≤2 min.
4. **Rollback = roll-forward 703** (misma firma, `versionCode 703`). Reinstalar 700/701 es un downgrade
   prohibido: no sirve como rollback. Datos: `install -r` no borra nada.

## Límites

Sin instalar, sin ADB, sin publicar, sin tocar `main`, el 701 ni el VPS. El pin AURE sigue en 689:
`BLOCKED_NEWER` continúa vigente y no se repinea aquí.
