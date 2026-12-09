# 701 · Plan de prueba en device, instalación in-place, riesgos y rollback

Estado: **candidato medido, no instalado**. La instalación la autoriza y ejecuta A0.
`versionCode 701` > instalado `700` ⇒ cumple G2 (monotonía) del plan de actualización
(`work/visual-policy/apk/update-plan.md`); misma firma `1935b440…`; sin `-d` y sin desinstalar.

## 1 · Instalación in-place (la ejecuta A0, no este carril)

```bash
# precondición: sha256 del artefacto == devices/unified-701/build-evidence.json
adb install -r "C:\Users\HFRC\APE Unified 701 Agent Service\app\build\outputs\apk\release\app-release.apk"
```

- `-r` = replace: **conserva datos** y `firstInstallTime` (medido en el 700: 06-dic → 09-dic).
- Prohibido: `pm uninstall`, `pm clear`, `adb install -d`, cualquier `versionCode` menor.
- El pin sigue en 689: **no se repinea**; `BLOCKED_NEWER` sigue siendo el estado del pin frente al
  equipo hasta que A0/operador decida. Instalar 701 no cambia esa decisión.

## 2 · Prueba en device (solo lectura, tras instalar)

| # | Comprobación | Comando | Criterio de aceptación |
|---|---|---|---|
| 1 | Versión instalada | `adb shell dumpsys package com.ape.crystalagent \| grep -E 'versionCode\|versionName'` | `versionCode=701`, `4.0.9-unified-701-agent-service` |
| 2 | **El servicio está declarado y vivo** | `adb shell dumpsys activity services com.ape.crystalagent` | aparece `com.ape.crystalagent.AgentService` |
| 3 | Médula cargada | `adb logcat -d -s ApeQualityMaster` | `asset quality-master.json v9.4.2-unified-700 …` (asset válido) |
| 4 | Directiva del cerebro | `adb logcat -d -s ApeBrainClient` | ≥1 línea `advice FRESH …` (o `N/D` con motivo declarado) |
| 5 | Guard de congelamiento | `adb logcat -d -s ApePlaybackGuard` | líneas de veredicto/recibos; sin excepciones |
| 6 | Arranque sin rechazo | `adb logcat -d \| grep -E "start err\|ForegroundServiceStartNotAllowed"` | **vacío** |
| 7 | Arranque registrado | `adb logcat -d -s ApeBoot ApeAgentService` | `FULL SYSTEM START …` y, si aplica, `ensureRunning(notification_listener)` |
| 8 | **GET /ape/ott/brain/advice desde el equipo** | lado servidor: `journalctl -u ape-ott-api`/nginx access log filtrado por `brain/advice` | `200` para ese dispositivo en ≤2 min; `404 N/D` no cuenta como éxito |
| 9 | Proceso sin crash-loop | `adb shell dumpsys activity processes \| grep crystalagent` + `logcat -d \| grep -E "FATAL\|ANR"` | proceso vivo, sin FATAL |

Si (8) no se puede leer del servidor en el momento, la evidencia válida mínima es (4)+(3): el
`BrainClient` solo loguea `advice FRESH` con `200` validado (digest/TTL/allowlist), nunca por un 404.

## 3 · Modos de fallo esperados y reacción

| Síntoma | Causa probable | Reacción |
|---|---|---|
| `start err: ForegroundServiceStartNotAllowedException` | arranque en background sin exención (Android 12+) | comprobar `SYSTEM_ALERT_WINDOW` concedido (`appops get com.ape.crystalagent SYSTEM_ALERT_WINDOW`); el disparador del listener y el de boot quedan como vías; si persiste → 702 con `startForegroundService` diferido desde `onStartCommand` y tipo de FGS revisado |
| `asset quality-master.json no valida` | asset corrupto | fail-closed: médula N/D y el resto del agente sigue; no se aplica nada inventado |
| `advice N/D STALE/NO_PUBLICATION` | el cerebro no publica para ese device | contrato §4.6: se conserva la última config app; no se zapea ni se resetea |
| `advice REFUSED …` | recibo alterado, device ajeno o clave de sistema | no se aplica; se declara el motivo |
| doble arranque por boot + listener | dos disparadores | `ensureRunning` es idempotente y tiene freno de 5 s; `START_STICKY` evita duplicados |

## 4 · Riesgos

1. **FGS en background** (Android 14): la declaración `dataSync` + `FOREGROUND_SERVICE_DATA_SYNC` es
   correcta; el arranque podría aún rechazarse por política del fabricante. Mitigación: listener
   (ya activo) + boot + `SYSTEM_ALERT_WINDOW`; el fallo ahora es **visible** (`AraStatus.lastStartError`).
2. **Superficie**: se añade 1 permiso normal (`RECEIVE_BOOT_COMPLETED`), 1 servicio y 1 receptor.
   Nada más. El verificador falla si aparece cualquier otro cambio.
3. **Batería/red**: el daemon ya existía como diseño (SSE cada ~110 s, `/sync` 30 s, consejo ≤30 s);
   arrancarlo no añade tráfico nuevo salvo el `GET brain/advice` por TTL (30 s máx.).
4. **`BootReceiver` en equipos con boot verificado**: recibe `BOOT_COMPLETED` (no `LOCKED_BOOT_COMPLETED`);
   no requiere `directBootAware`, que no se ha añadido.
5. **Datos**: `install -r` no borra datos. Ningún cambio de esquema de preferencias.

## 5 · Rollback

Android **no permite bajar `versionCode`**: el rollback es **roll-forward 702**.

1. **Contención inmediata** (sin tocar el equipo): no repinear nada (el pin sigue 689 y ya está
   `BLOCKED_NEWER`); ninguna convergencia AURE puede intentar downgrade.
2. **702**: partir de 701, revertir el cambio culpable y publicar `versionCode 702`, misma firma y
   package; pasar `verify-701`-equivalente + las mismas comprobaciones de manifiesto.
3. **Nunca**: `pm uninstall`, `pm clear`, `-d`. Reinstalar el 700 instalado (`c1702e8c…`) **no es una
   opción válida** (sería downgrade): el 700 queda como referencia de bytes, no como rollback.
4. **Registro**: `devices/unified-701/build-evidence.json` fija el artefacto 701 (sha256/firma/manifiesto);
   el artefacto 700 sigue en `C:\Users\HFRC\APE Unified 700 Candidate\…` con su recibo.
