# APE — Ciclo 01: integridad de observación y continuidad

**Fecha:** 8-dic-2026, Bogotá, 17:45–17:54
**Base oficial verificada:** d0eea147f2813f4f65a65388ecb86e7625fa74ad; HEAD local=main remoto; árbol limpio al inicio.
**Resultado:** PARCIAL. Candidato 694 compilado y probado localmente; no publicado como APK, no instalado, no homologado. 692 preservada.
**Mandato:** PROMPT SUPREMO APE / CRYSTAL UHD, recibido 8-dic-2026; SSOT, SOP, White Paper Rev. 3, LAB 9.5.1 y raster vigentes.

## 1. Línea base, primer corte y cambio ejecutado

El sistema tiene transporte API operativo, pero Android reporta MediaSession OTT inactiva, actions=0, custom actions vacías y reserva no disponible, mientras PlayerActivity presenta vídeo. Los dos notification listeners siguen autorizados. SCOT alterna state=2/3 (~25 FPS de captura; análisis P95 bajo 10 ms en muestras recientes), a diferencia del state=5 persistente histórico. El vínculo captura–ARA–fuente–OTT no está demostrado; no inferir DRM ni cambio de fuente. Las observaciones de una sesión no constituyen evidencia de otra.

Primer corte observado: estado/identidad de la reproducción y búfer no publicados por OTT a ARA. Un segundo corte estructural: no existe una ruta de actuación visual autorizada acreditada dentro de OTT. En la fuente 692 se encontró una carrera adicional: el callback de respuesta HTTPS valida sesión de transporte y credencial, pero actualiza ACK y OSD aunque haya cambiado publicationGeneration o priorState. La validación de generación solo condiciona observerGrant. Es un defecto de código, no un fallo físico de OSD doble registrado hoy.

**Intervención:** se construyó, desde la fuente exacta 692, una copia aislada 694 con ObservationReplyGuard, invalidación de evidencia al cambiar generación/estado/metadatos, rechazo de secuencia antigua o duplicada y TTL computado desde la observación. El proveedor conserva el esquema de OSD y reduce la vigencia restante, no la renueva al recibir la respuesta. Se acepta únicamente el alcance real de observación companion con hold_native; no se transforma recepción en aplicación. La invalidación conservadora de metadatos no prueba que haya cambiado el canal: puede invalidar una publicación válida y esperar otra. Se probará comportamiento real antes de promover. No se cambiaron los cuatro indicadores visuales, el propietario OSD, filtros, permisos, configuración OTT, código de VPS ni GRAIN-X.

### Comparación de rutas

| Ruta | Evidencia / coste / decisión |
|---|---|
| MediaSession oficial OTT | La FAQ documenta Settings > General > System settings > Playback control from outside (MediaSession), Expert mode. Android indica sesión inactiva, pero no se ha leído el ajuste ni demostrado que esté apagado. La FAQ también advierte sobre conexiones de proveedor; comprobar en mantenimiento controlado antes de cambiarlo, no interrumpir el canal en curso. |
| Captura SCOT de material propio en OTT | La versión instalada no declara receptor ACTION_VIEW para MP4 HTTP según consulta Android sin abrirlo. La biblioteca propia por SMB/WebDAV/DLNA es una ruta oficial alternativa (FAQ de OTT), pero su alta/reproducción requeriría intervención sobre la biblioteca y detener el canal actual. No se inició; no cambiar proveedores ni permisos. |
| Actuador local / motor REA | SDK host propio y OMEGA existentes; requieren interfaz de vídeo autorizada del anfitrión o reproductor propio. El segundo no acredita OTT. MediaProjection y MediaSession no son interfaces para reinsertar fotogramas; una APK normal no tiene acceso genérico a GPU/decoder ajenos. No se encontró un actuador compatible demostrado. |
| Corrección de vigencia ARA | Reutiliza observador actual, sin acceso privilegiado ni procesamiento. Latencia HTTPS de AURE observada 109–133 ms; TTL conservador y control local. Implementada y probada en 694. No cambia el estado publicado por OTT ni habilita filtros. Es reversible manteniendo 692 instalada; se prepara 695 de recuperación. |

Referencias oficiales de las rutas soportadas:
- https://faq.ott-nav.com/connection/ip-blocked
- https://faq.ott-nav.com/features/media-library
- https://faq.ott-nav.com/playback/codecs
- https://faq.ott-nav.com/playback/player-menu

## 2. Inventario de componentes y evidencia física

| Componente / archivo | Entrada -> salida / consumidor | Prueba y versión |
|---|---|---|
| AURE / server/aure_api.py, aure_core.py, ConnectivityService.java | Inventario autenticado -> plan/heartbeat -> dispositivo/VPS | 5 heartbeats consecutivos, 109–133 ms, un dispositivo reportado. UNIFIED 692 y AURE independiente 2. Revisión efectiva VPS no acreditada por heartbeat. |
| UNIFIED / OttCompanionMonitor.kt | MediaSession + SCOT + recursos -> ara-feedback -> directiva/ACK/OSD | 692 instalada y hash verificado; 694 candidata compilada. Estado de OTT publicado ausente. |
| LiveOSD / LiveCapacity.java, arbitraje 692 | Estado firmado + métricas SCOT -> 13 señales, panel único | LiveOSD 8; recibo histórico 692 y 9 pruebas del dueño OSD en 694; no nuevos arranques fríos físicos. |
| SCOT / ScotService.java, ScotMetrics.java, ScotObservationBridge.kt | MediaProjection -> ImageReader 320x180 -> 120x64 -> cifras -> ARA | Consentimiento legacy activo, states 2/3. Sin vínculo exacto de captura/fuente en ruta legacy. |
| OTTShim / ApiCrystalBridge.kt | Respuesta companion -> validación de contrato -> OSD | La API responde hold_native. No hay lectura contemporánea del proveedor firmado OSD ni recibo de aplicación. |
| OMEGA / lab/renderer-actuator, server/omega_renderer.py | Renderer propio -> recibos -> API | OMEGA 5 conservada; ensayos históricos separados, no ejecución OTT. |
| VPS / server/ara_feedback.py, crystal_runtime_mandate.py | Observación -> política, protección, candidato | Salud pública ready; hold_native en ARA. Revisión efectiva no verificada con recibo AURE fresco. |
| GRAIN-X / grain-x, GrainXReadback | Catálogo -> configuración -> readback | Salud pública 12 perfiles, live_ott_filters_verified=false; no recibo fresco de ejecución. |

### Medición del canal actual (no homologación SCOT ni A/B)

| Ventana | Marcas nuevas | FPS de presentación observados | P95 intervalos (ms) | Máximo (ms) | SCOT (FPS / P95 ms / estado) |
|---|---:|---:|---:|---:|---|
| 1 | 271 | 22,9202 | 40,0002 | 1040,0004 | 25,1 / 9,187 / 2 |
| 2 | 303 | 25,0 | 40,0002 | 60,0 | 24,9 / 6,998 / 3 |
| 3 | 289 | 25,0 | 40,0002 | 60,0 | 25,0 / 8,220 / 2 |

Total 863 presentaciones nuevas, 36,063 s de tiempo de muestreo del host (se consultaron capas y modo antes de cada lectura). HDMI estable 3840x2160@50 Hz. Ventana 1: una posible pérdida de registros por agotamiento del anillo SurfaceFlinger; el máximo de 1,04 s no puede calificarse como freeze. Las dos ventanas posteriores no presentan ese problema. No se ha medido PTS del contenido, tasa de descartes real, repetición de segmentos ni calidad óptica. Sin correlación de dominios de reloj ni vínculo de fuente verificados; no se certifica la misma reproducción entre SCOT y ARA ni el piloto con material propio. RAM 671/667/658 MiB; thermal=0; MediaSession sin reserva válida. Recibo privado local: cycle1-native-presentation.json. No publicar IDs de capa/sesión ni timestamps absolutos del dispositivo.

## 3. Matriz de las 13 señales

Los estados corresponden al criterio normativo de esta intervención, no a una lectura simultánea completa del OSD. PASS solo donde la condición concreta se observó directamente. No se recalcula un porcentaje físico a partir de datos parciales.

| ID | Fuente | Condición / prueba | Evidencia 08-dic | Estado |
|---|---|---|---|---|
| S01 API | SSOT §6 / LiveCapacity | Enlace fresco | ARA HTTP 200 consecutivos, 17:45 | PASS |
| S02 ACK | SSOT §6 | Seq previo confirmado en sesión actual | Secuencias de observador en logs, sin recibo anterior completo correlacionado | NO_VERIFICADO |
| S03 OTT | SSOT §6 / MediaSession | Playing de sesión identificada | Android active=false, actions=0; PlayerActivity y presentaciones sí | FAIL |
| S04 Búfer | SOP §2.3 | Publicación y callback <=2000 ms, reserva >=3000 ms | buffer_ms=-1 en tres ventanas; desconocida, no cero | NO_VERIFICADO |
| S05 Protección | SSOT §6 | Condiciones seguras y protect=false para capacidad visual | protect=true; RAM 658–695 MiB, térmica normal; resguardo correcto | FAIL para habilitación |
| S06 HDMI | SSOT §6 | Modo físico coincide con observación ARA íntegra | 3840x2160@50 estable, logs 50 Hz; sin cruce íntegro de ancho/alto y seq | NO_VERIFICADO |
| S07 SCOT | SOP §2 / normativa raster | Útil, state 2, edad, P95, identidad y piloto | States 2/3, 25 FPS aprox.; sin edad, vínculo/fixture ni continuidad comparada | NO_VERIFICADO |
| S08 OTTShim API | ApiCrystalBridge / SSOT | Directiva companion válida en OSD | HTTP 200 hold_native; sin lectura completa contemporánea del consumidor | NO_VERIFICADO |
| S09 Cadencia | Live Acceptance | Ejecución y presentación de la misma sesión | Presentación nativa ~25 FPS, sin recibo de actuación | NO_VERIFICADO |
| S10 Crystal/MPEG | LAB 9.5.1 | Actuador y etapas aplicadas | hold_native; ruta no acreditada | NO_VERIFICADO |
| S11 AISR | Normativa raster | Reconstrucción completada y presentada | Raster interno desconocido | NO_VERIFICADO |
| S12 GRAIN-X API | SSOT §6 | Configuración vigente en dispositivo <=15000 ms | Salud pública 12 perfiles, sin readback fresco | NO_VERIFICADO |
| S13 GRAIN-X video | SSOT §6 | Cadena aplicada y evidencia perceptual | live_ott_filters_verified=false | NO_VERIFICADO |

## 4. Matriz de normativa y cierre técnico

| ID | Fuente/versión | Condición | Prueba/evidencia | Estado |
|---|---|---|---|---|
| R01 | Prompt §1; SSOT | VPS decide, API comunica, APK local, OTT único | Arquitectura preservada; actuador visual no acreditado | PARCIAL |
| R02 | Prompt §1 | Sin transcodificar, retransmitir ni cambiar proveedor, variante, seek, HDR/Hz/FPS | Ninguna modificación de vídeo o configuración del Stick durante ciclo; HDMI estable | PASS en intervención |
| R03 | Prompt §2; normative 9.5.1 | Preservar maestro, Canary, 12 hashes, 84 etapas, GRAIN-X/LAB/manifest | Diff acotado a documentación/recetas; auditoría oficial | PASS en auditoría y diff |
| R04 | Prompt §3.1 | Git HEAD/remoto exactos, línea base instalada | d0eea147 coincide; 692 hash 30f5...66306 | PASS |
| R05 | Prompt §3.2 | Explorar rutas distintas autorizadas | Cuatro rutas contrastadas; no fingir integración | PASS para evaluación |
| R06 | Prompt §3.3 | Orden idempotente con identidad, seq, TTL; invalidación local | 694 aplica guard generación/epoch/estado/seq/TTL a observaciones; no prueba fuente ni actuación | PARCIAL |
| R07 | Prompt §3.4 | Pruebas negativas zap, metadata, pérdida sesión, replay, reloj/TTL | 7 pruebas puras nuevas, 31 totales Android; sin integración física | PASS unitario / NO_VERIFICADO físico |
| R08 | Normativa / SOP | SCOT tres ventanas consecutivas 10 s, material propio, vínculo y control negativo | Diagnóstico actual 3 ventanas ~10 s, no control propio ni reloj/vínculo | NO_VERIFICADO |
| R09 | Normativa raster | Activo sin relleno, SAR, linaje PTS/frame/GPU/presentado | No existe recibo de actuador OTT | NO_VERIFICADO |
| R10 | LAB 9.5.1 | Escalera elegible, 12x5, cero reducción | Maestro y pruebas preservados; ninguna celda nueva medida | NO_VERIFICADO físico |
| R11 | Live Acceptance | Mejora A/B, overshoot <=2%, contorno RMS <=0,5 px, grano/croma/flicker añadidos=0 | Sin A/B ni medida óptica | NO_VERIFICADO |
| R12 | Live Acceptance | Reserva fresca >=3000, ratio >=1,3 y tendencia no decreciente | Reserva ausente | NO_VERIFICADO |
| R13 | Live continuity | Identidad de segmentos, cursor y no-replay | Sin adaptador de presentación OTT | NO_VERIFICADO |
| R14 | SOP §6 | 7200 s, >=20 zaps, poszap <=10 s, 3 arranques fríos y OSD único | No se hicieron zaps ni reinicios; 9 tests OSD unitarios y recibo histórico | NO_VERIFICADO nuevo |
| R15 | SOP §7 / Prompt §3.5 | CI SHA exacto y reconciliación AURE fresca 0..300, content_id, drift, servicios, función | Base CI 3/3 verde; no recibo nuevo VPS, no modificación de server | NO_VERIFICADO VPS |
| R16 | Prompt §3.6 | Release no-debug, paquete/ABI/SDK, permisos, certificado y hash | 694 compilada, firma original y cero diferencias de permisos | PASS build |
| R17 | Prompt §3.6 | Recuperación superior que preserve OSD, firmada y probada | 695 copia exacta de 692 salvo versionCode/name; no compilada ni probada | NO_VERIFICADO |
| R18 | Prompt §3.6 | Staging privado/API, consentimiento, instalación y verificación física | 694 no publicada, no instalada, no promover | NO_VERIFICADO |
| R19 | Prompt §3.7 | Preservar estado sano y punto de reanudación | 692 permanece instalada; no se modificó el canal | PASS intervención |
| R20 | Prompt §5 | SSOT/White Paper y Mermaid de retorno, evidencias sin secretos | Este registro, receta, recibo y diagrama; anexos vigentes | PASS documental |

### Matriz perceptual de 60 celdas (sin homologar)

Cada celda conserva el criterio del Excel Upscaling_12P (5 objetivos de 12 perfiles), las reglas de LAB-Normativa-9.5.1.json y LAB-Normativa-9.5.1-raster.json. La resolución nominal del perfil no determina por sí sola la elegibilidad de una fuente real. No se ha acreditado la geometría de la fuente de esta sesión. NV = NO_VERIFICADO; NO APLICA solo después de conocer geometría real y justificar incompatibilidad.

| Perfil | 8K | 6K | 4K | 1440p | 1080p |
|---|---|---|---|---|---|
| P0 | NV | NV | NV | NV | NV |
| P0.5 | NV | NV | NV | NV | NV |
| P1 | NV | NV | NV | NV | NV |
| P1.5 | NV | NV | NV | NV | NV |
| P2 | NV | NV | NV | NV | NV |
| P2.5 | NV | NV | NV | NV | NV |
| P3 | NV | NV | NV | NV | NV |
| P3.5 | NV | NV | NV | NV | NV |
| P4 | NV | NV | NV | NV | NV |
| P4.5 | NV | NV | NV | NV | NV |
| P5 | NV | NV | NV | NV | NV |
| P5.5 | NV | NV | NV | NV | NV |

## 5. Build y preservación

| Artefacto | Identidad | Evidencia |
|---|---|---|
| 692 instalada | com.ape.crystalagent, 4.0.1-unified-692-osd-owner | SHA-256 30f5cc2c4481ada7fa03bfe9c561a314dbaeab994a324381b0eeb6bd84666306, 68.510.210 bytes |
| 694 candidata | 4.0.2-unified-694-observation-guard | SHA-256 f43d5d0a1f929145e41ae512f0389e2e0d5f9178de381fbe7973d1633bd963ca, 68.510.214 bytes. No-debug, min26/target34, arm64-v8a/armeabi-v7a/x86/x86_64, mismo package y firmante, 0 diferencias de permisos |
| Certificado 692 y 694 | SHA-256 1935b44070faa3a59386ebe3c83aeedf5b834d4b0bd4bed0c256439adc08faf2 | apksigner verify exitoso en ambos; binario instalado coincide con 692 |
| 695 recuperación | 4.0.1-unified-695-forward-recovery | Copia de fuente 692, solo versión modificada; no build ni instalación |

JUnit Release: AdaptiveObserverControl 3, HomologationValidator 5, NativeCodecPriority 3, ObservationReplyGuard 7, FramePacingMonitor 4, OsdOwnership 9. Total 31, 0 errores/fallos/skips. Gradle assembleRelease exitoso. Auditor oficial: 29/29 módulos, 239 pruebas contabilizadas, 233 ejecutadas y aprobadas, 6 omitidas, 0 fallos. Los 7 tests verifican comportamiento puro; no certifican el ciclo Android real ni el zap físico. La receta [prepare-observation-guard-694.py](../devices/unified-690/prepare-observation-guard-694.py) verifica hashes de base y alcance de cambios; la 695 no recupera el código 690 sino la base 692. Mantener privada la APK. La política AURE no cambia ni reconoce 694 como instalada.

## 6. Diagrama de ida y vuelta

~~~mermaid
flowchart TB
 subgraph X["Xiaomi autorizado — 692 instalada"]
  S["Fuente autorizada"] --> D["OTT / decoder"] --> P["Presentación nativa"] --> H["HDMI"]
  D --> M["MediaSession: inactiva en diagnóstico"]
  P --> C["SCOT: composición local consentida"]
  M --> A["ARA: observa; identidad pendiente"]
  C --> A
  H --> A
  U["AURE inventario"] --> A
  A --> O["LiveOSD: dueño único"]
  A -.-> E["Actuador visual compatible pendiente"]
  E -.-> P
 end
 A <-->|"HTTPS JSON: obs, seq, TTL y ACK"| V["VPS / LAB 9.5.1: hold_native"]
 E -. recibo real de GPU/PTS/raster .-> A
 U <-->|"heartbeat / plan / revisión"| V
 B["Copia aislada 694, guard de observación"] --> T["31 pruebas + firma"]
 T --> G["GitHub: receta y registro; sin APK privada"]
 G --> I["CI y manifiesto"]
 I --> V
 V -. "staging privado futuro tras aceptación" .-> APK["API Unified/AURE"]
 APK -. "consentimiento Android + instalación" .-> X
 X -. "verificación física de versión, sesión, A/B y continuidad" .-> V
~~~

## 7. Próxima puerta y motivo de no promoción

Reanudar desde P0-OBS/P0-CAP, no repetir builds ni la auditoría histórica salvo cambio. Confirmar el ajuste oficial MediaSession con reproducción controlada y sin alterar proveedor; verificar nuevas publicaciones/estado/acciones, reserva fresca y límites de red. Confirmar acceso a material propio mediante biblioteca soportada sin sustituir OTT, con una ventana de mantenimiento permitida para ese cambio de reproducción. Obtener tres ventanas de control y unión exacta de captura, ARA, token OTT, fuente/generación y reloj, más prueba negativa. Si la sesión sigue inactiva, la APK ordinaria no puede obligar al propietario a publicarla; registrar ese bloqueo y continuar solo por interfaz compatible. 694 se prepara para un piloto de integridad observacional (no mejora visual) después de compilar/firmar/probar recuperación 695 y disponer de publicación privada autorizada; no promover 694 por este build. El actuador de fotogramas es una puerta separada: sin acceso permitido y trazable no hay filtros ni 13/13. No se ha hecho una nueva prueba de reversión, OTA, despliegue funcional VPS, escalado activo, ni ensayo 2 horas.
