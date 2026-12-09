# APE — Ciclo 02: recuperación, integridad de ACK y trazabilidad del LAB

Fecha: 2026-12-08, Bogotá. Base inicial verificada: 3c9cb614372dd6e032a9869db37cb118c7cb887b. Rama de trabajo: fix/ape-cycle02-live-ack. Estado PARCIAL; no promoción ni certificación visual.

## Frente A: observación y recuperación

La última instalación comprobada continúa siendo UNIFIED 692, SHA-256 30f5cc2c4481ada7fa03bfe9c561a314dbaeab994a324381b0eeb6bd84666306. OTT PlayerActivity se mantuvo en primer plano durante las comprobaciones. El binario 694 existente coincide con su recibo (f43d5d0a1f929145e41ae512f0389e2e0d5f9178de381fbe7973d1633bd963ca); no se recompiló ni instaló.

Se compiló la recuperación 695 desde la copia exacta de 692, con cambio exclusivo del versionCode/versionName en app/build.gradle.kts. Gradle testReleaseUnitTest y assembleRelease terminaron correctamente. Identidad:
- com.ape.crystalagent, 695, 4.0.1-unified-695-forward-recovery, minSdk 26 / targetSdk 34, arm64-v8a/armeabi-v7a/x86/x86_64, no-debug.
- 68.510.214 bytes, SHA-256 767b6f6a02ad947a05f4e02abcf18b732258af3e0fab48f2a9a608d11d2b252a.
- Certificado SHA-256 1935b44070faa3a59386ebe3c83aeedf5b834d4b0bd4bed0c256439adc08faf2 (coincide con 692/694), cero diferencias de permisos respecto a 692.
- 24/24 JUnit Release, incluidos 9 de dueño único del OSD; cero fallos, errores, omisiones. Esto es verificación de build y compatibilidad estática, no prueba física de rollback sobre 694. No hay AVD disponible ni otro dispositivo conectado. No instalar en el Xiaomi durante sesión activa; no usar 695 como actualización de rutina.

18:19:25–18:19:37: MediaProjection legacy activa. SCOT state=2 en tres registros, 25,0–25,1 FPS de captura, P95 7,840–9,646 ms. No hay tres ventanas de control propio, contador acumulado, edad ni identidad de fuente/generación verificadas. ARA HTTP 200, hold_native, session=false, buffer_ms=-1 (desconocido), protect=true, RAM 662 MiB, thermal=0, display_hz=50. AURE heartbeat 123–132 ms y un dispositivo. Salud API/GRAIN lista, 12 perfiles; playback_verified=false y live_ott_filters_verified=false. No se inició otro canal, no se cambió MediaSession/ajustes, no se inició una segunda captura. No se efectuó una nueva medición completa de presentación o un A/B.

AURE: workflow base 48181837168 verify=success, reconcile=skipped; API 48181837154 success. No hay credencial administrativa AURE provisionada en el entorno del PC (solo se comprobó presencia, no se leyó valor). El heartbeat no acredita manifiesto VPS. No se dispone de exportación fresca autorizada del cliente existente sin abrir su pantalla y afectar OTT. No declarar revisión efectiva ni ejecutar despliegue a main hasta disponer de recibo correcto. No cambiar la política de versiones ni publicar 694/695 por API.

## Frente B: actuación y corrección del servidor

Se contrastaron rutas oficiales:
- MediaSession: Settings > General > System settings > Playback control from outside (MediaSession), Expert mode. La FAQ advierte que puede influir en las conexiones del proveedor; comprobar en mantenimiento, no cambiar durante el canal.
- Material propio en OTT: biblioteca de medios con SMB/WebDAV/DLNA. No requiere modificar proveedor; se necesita ventana de reproducción de control. No se abrió ni agregó una fuente en esta sesión.
- Renderer propio/SDK REA: AAR ya compilada; conservar. La opción external player sustituye el renderer de OTT y por tanto no cumple la aceptación. MediaSession no permite insertar shaders; no se encontró una interfaz pública/local autorizada que demuestre procesamiento del mismo vídeo dentro de OTT. No acceder a superficies protegidas, no interceptar ni modificar APK ajena.
Referencias: https://faq.ott-nav.com/connection/ip-blocked ; https://faq.ott-nav.com/features/media-library ; https://faq.ott-nav.com/playback/player-menu ; https://faq.ott-nav.com/playback/codecs .

Se refutó el comportamiento anterior del servidor en un proceso HTTP real aislado, con almacenamiento temporal y credenciales aleatorias de prueba. Una observación de alcance companion (payload sintético, fixture=false únicamente para ejercer ese contrato; no señal física) recibió hold_native; un ACK result=applied obtuvo HTTP 200. Reproduce una aceptación incorrecta de etiqueta de ejecución, no un filtro ejecutado. Se agregó una condición antes de mutar contadores de ACK en server/ara_feedback.py: para companion no-fixture, rechazar result=applied. Conserva los ACK observed de 692 y 694 y el comportamiento de fixtures; no altera histórico, perfil, directiva, TTL, ni el pipeline de vídeo. El rechazo será HTTP 400, y permite reenviar el mismo seq con ACK legítimo. No modifica los cuatro indicadores OSD.

| Prueba HTTP real (local aislado) | Antes | Después |
|---|---|---|
| ACK applied sin actuación autorizada | HTTP 200 (fallo esperado reproducido) | HTTP 400; contadores y muestra previa preservados; ACK observed posterior HTTP 200 |
| Alcance companion y escalera 720p | PASS | PASS; hold_native, active_target=null |
| Búfer en cero/observación vieja | PASS | PASS; protect y STALE |
| Separación fixture | PASS | PASS |
| Credencial OMEGA contra ARA | PASS | PASS; HTTP 404 sin mutación |

Auditoría oficial después de cambios: 30/30 módulos, 245 casos contabilizados, 239 ejecutados y aprobados, 6 omitidos (suite de durabilidad Linux en host Windows), ningún módulo fallido. 5 pruebas HTTP nuevas y 1 normativa de matriz. Añadidas a CI API mediante workflow y auditor. El fallo previo de ancla de parche fue corregido antes de modificar la fuente; se ejecutó la prueba completa. No se probó CI de producción ni despliegue físico de esta revisión.

## Matriz de 13 señales, muestra de 18:19

No hubo lectura contemporánea íntegra del OSD. Los estados se refieren únicamente al criterio de esta intervención; no calcular porcentaje global.

| ID | Señal | Evidencia | Estado |
|---|---|---|---|
| 01 | API | HTTP 200 repetido ARA | PASS |
| 02 | ACK | seq en logs, sin recibo previo completo | NO_VERIFICADO |
| 03 | OTT | PlayerActivity; session=false para ARA | FAIL del vínculo, no prueba de fallo de reproducción |
| 04 | Búfer | -1, publicación/callback ausentes | NO_VERIFICADO |
| 05 | Protección | protect=true, térmica normal; protege correctamente, no habilita efectos | FAIL para procesamiento opcional |
| 06 | HDMI | ARA reporta 50 Hz; sin modo físico completo contemporáneo | NO_VERIFICADO |
| 07 | SCOT | state=2, 25 FPS, P95 bajo 10 ms; no vínculo ni edad | NO_VERIFICADO |
| 08 | OTTShim API | hold_native recibido; no lectura firmada OSD | NO_VERIFICADO |
| 09 | Cadencia | No nueva medición física completa | NO_VERIFICADO |
| 10 | Crystal/MPEG | Sin actuador OTT acreditado | NO_VERIFICADO |
| 11 | AISR | Sin raster efectivo | NO_VERIFICADO |
| 12 | GRAIN-X API | Salud 12 perfiles; no readback fresco | NO_VERIFICADO |
| 13 | GRAIN-X video | live_ott_filters_verified=false | NO_VERIFICADO |

## Excel y política

El Excel adjunto tiene SHA-256 2789e2b0583cb289217f16ccd8ca53a39bf4a24ceec25dfacc16b523a355ded2, idéntico a la fuente ya fijada en la normativa de raster. 15 hojas, 12 hashes de cadena B18 coincidentes, 84 etapas preservadas; P0 se llama 8K Master, raw_graph contiene canvas 5760x3240. No cambiar la cadena ni inferir raster por título.

[LAB-Celdas-Trazabilidad.json](LAB-Celdas-Trazabilidad.json) registra las 60 celdas Upscaling_12P!B4:F15, con G de raster, criterio perceptual original versionado, perfil, SHA de cadena, política/manifest SHA y objetivo. Es baseline de trazabilidad, no ledger de resultados futuros: los recibos medidos se agregan como evidencia versionada independiente. Todos los campos físicos (fuente, elegibilidad, motor, parámetros, recibos) quedan null y todos los estados NOT_VERIFIED. Ninguna celda es NO_APLICA por falta de actuador. Una prueba normativa protege identidad, completitud y separación de evidencias.

Primer caso: P4/4K en proceso HTTP aislado con fuente declarada sintética 1280x720; orden 4K -> 1440p -> 1080p, apply_authorized=false, active_target=null. Demuestra planificación y resguardo, no aplicación. No se acreditó una fuente elegible real del canal, ni se abrió otra celda como ensayo físico.

## Punto de reanudación

1. Obtener recibo AURE vigente del cliente autenticado (SHA, content_id, CONVERGED, deriva vacía, servicios/HTTPS, maestro, edad 0–300 s) y prueba funcional. El VPS no se modificó directamente. Rama candidata, no promoción automática mientras no exista baseline autorizada.
2. En ventana autorizada de mantenimiento, comprobar ajuste MediaSession y reproducción de material claro propio dentro de OTT. Registrar 3 ventanas de 10 s, vínculo de instalación/fuente/generación/SCOT/ARA/OTT, reloj, HDMI, edad, análisis y continuidad. En un entorno de prueba autorizado verificar instalación 694 y recuperación 695 sobre 694, listeners, arranques/zaps, metadatos, TTL y no doble OSD; después decidir publicación privada/API. No usar el único Xiaomi activo como banco destructivo.
3. El bloqueo de frente B sigue siendo una interfaz legítima de efectos en el renderer de OTT, con recibos de frame decodificado, reconstrucción, GPU completion, PTS, área activa y buffer presentado. No existe evidencia de esa interfaz. Reutilizar AAR REA si se habilita una integración soportada; no sustituir OTT. Mantener hold_native hasta que fuente, reserva y ejecución sean verificables. No certificar 13/13 ni 60/60.

~~~mermaid
flowchart TB
  F["Fuente autorizada"] --> OTT["OTT / decoder (local)"] --> D["Presentación nativa / HDMI"]
  OTT --> M["MediaSession: sin vínculo activo"]
  D --> S["SCOT consentido: state 2; sin vínculo exacto"]
  M --> A["UNIFIED 692 / ARA"]
  S --> A
  A <-->|"HTTPS obs/seq/TTL/ACK"| V["VPS: hold_native"]
  V -.-> X["Actuador OTT autorizado: pendiente"]
  X -.-> D
  X -. recibos GPU/PTS/raster .-> A
  G["Git rama de trabajo: ACK guard + matriz"] --> C["HTTP aislado / auditoría / CI"]
  C -. promoción condicionada a AURE .-> V
  B["694 existente; 695 compilada y firmada"] -. staging privado y piloto pendiente .-> U["API Unified/AURE"]
  U -. consentimiento Android .-> A
  A -->|"inventario/heartbeat"| V
~~~

No se modificaron maestro, Canary, 12 cadenas, LAB 9.5.0, manifiesto OMEGA, GRAIN-X, APK instalada, datos ni permisos de OTT. La única alteración runtime candidata es el rechazo del ACK de aplicación no-fixture no autorizado, probado en aislamiento. No confundir este ciclo de integridad con la actuación visual.
