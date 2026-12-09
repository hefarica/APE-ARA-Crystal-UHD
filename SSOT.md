# APE — SSOT operativo y memoria técnica

**Edición:** 1.0 · 8 de diciembre de 2026 · America/Bogota
**Repositorio oficial:** https://github.com/hefarica/APE-ARA-Crystal-UHD · rama main
**Base técnica auditada:** 29fbe94dd7bf2362476e6f20cad81d788beefb24
**Estado:** vigente como memoria del proyecto; no certificación de procesamiento visual completo.
**Procedimiento obligatorio:** [SOP.md](SOP.md). Entrada al proyecto: [README.md](README.md).

## 1. Mandato del operador

El propósito de APE es mejorar realmente la imagen que reproduce OTT Navigator en el Xiaomi Stick 4K, mediante inteligencia centralizada en el VPS, comunicación bidireccional API/JSON y ejecución local por APE UNIFIED. ARA es observador y agente, no sustituto de OTT. El procesamiento local debe ser verificable sobre la misma reproducción, no sobre un laboratorio ajeno a ella. Crystal UHD es una denominación propia de APE, no una tecnología ni una marca de Samsung.

Criterios no negociables:

- Primero asegurar una captura útil, autorizada, vinculada a la sesión, que permita evaluar la imagen sin exponer píxeles, contenidos privados o credenciales fuera del dispositivo. Una captura negra, estática, vencida o de un menú no es una muestra útil del vídeo. La autorización de captura no confiere permiso para modificar otra aplicación ni elude restricciones de contenido.
- Objetivo funcional de 13/13 señales reales del OSD; no cambiar booleanos, denominador, umbrales o etiquetas para alcanzar 100% artificialmente. Las 13 señales del OSD no son 13 filtros independientes: incluyen comunicación, observación, protección y cuatro evidencias de ejecución. La cadena visual tiene siete etapas por cada uno de los 12 perfiles (84 definiciones).
- Prioridad absoluta a la continuidad y al directo: cero congelamientos, cortes, interrupciones, repeticiones de segmentos, descartes o underruns adicionales atribuibles a APE en pruebas comparables. No afirmar garantía absoluta frente a fallos del proveedor, red o hardware. Si no se puede mejorar de forma sostenible, mantener la señal nativa y declarar el bloqueo.
- Eliminar ruido y arenosidad indeseados, reducir blur, judder, banding, ringing y artefactos; conservar grano artístico cuando corresponda, detalle real, piel, pasto, texturas, contornos, marcadores, movimiento y color. Reconstrucción sintética perceptible y medida, no simple etiqueta 4K ni aumento de contraste. No inventar detalle ni afirmar recuperación del detalle original perdido.
- Conservar el transporte y la calidad del proveedor: sin recompresión ni transcodificación de su señal, sin degradación de resolución, FPS, rango dinámico o bitstream por conveniencia. No abrir sesiones paralelas del proveedor ni cambiar variante sin evidencia de compatibilidad y autorización. Procesamiento de imagen postdecodificación, cuando exista un actuador permitido.
- Mantener OTT Navigator como reproductor. OMEGA propio es laboratorio/actuador separado de referencia, no una prueba de aplicación en OTT ni sustituto automático. El objetivo no depende de solicitar el código fuente al fabricante o enviar correos: agotar mecanismos documentados, interfaces locales compatibles y pruebas sobre fuentes autorizadas; si no existe acceso autorizado a la ruta visual, registrarlo y no simular su ejecución.
- El VPS decide perfiles, cascadas, órdenes, prevención y recuperación. API/JSON transporta instrucciones, telemetría y acuses. APK ejecuta y verifica localmente mediante interfaces soportadas. ADB solo para mantenimiento y pruebas del Xiaomi autorizado, no como dependencia del bucle de producción. No intervenir el televisor principal.
- Preservar el desarrollo previo: REA (Reverse Engineering Anything) entendido como análisis, recuperación y reutilización del código propio y evidencia existente, sin eludir permisos, DRM ni aislamiento entre aplicaciones. Canary de finales de octubre/inicios de noviembre es la referencia visual histórica obligatoria, no JIT activo. No borrar ni reescribir a ciegas perfiles, scripts Lua, APK, contratos o evidencias.
- Despliegues reproducibles: GitHub commit + push; VPS por CI/CD/reconciliación autorizada; APK firmada por actualización in-place mediante ADB, verificación de hash, recuperación de versión superior y pruebas físicas. Nunca desinstalar para solucionar firmas. No publicar binarios privados, claves ni rutas con token.

## 2. Autoridad, identidad y control de cambios

Esta es la memoria documental del proyecto, no una sustitución del maestro JSON. Antes de cualquier intervención, leer README, este SSOT, SOP, Git HEAD, diferencias locales y los recibos vinculados. El código, los contratos versionados y las mediciones prevalecen sobre una descripción obsoleta. Una orden nueva modifica solo lo expresamente indicado; conservar los antecedentes, documentar conflictos y registrar las decisiones en este archivo. No reabrir decisiones ya consolidadas sin evidencia nueva.

Orden de autoridad por materia:

| Materia | Fuente canónica |
|---|---|
| Objetivo, alcance, decisiones del operador y estado | Este SSOT; [SOP](SOP.md) |
| Doce perfiles originales y políticas de continuidad | [Maestro APE](server/APE-Fusion-Premium-OTT-API.json) |
| Referencia visual histórica | [Canary original](server/Canary-Visual-SSOT.json), [v1.1](server/Canary-Visual-SSOT-v1.1.json), [v1.2](server/Canary-Visual-SSOT-v1.2.json) |
| Cadenas de 84 etapas / normalización FFmpeg | [Manifiesto 9.4.2](server/omega-visual-manifest.json) |
| Mandato sintético posterior | [LAB 9.5.0](lab/LAB_Maestro_APE_ARA_Crystal_UHD_v9.5.0_OMEGA_CRYSTAL_UPSCALE.json), [mandato histórico](docs/CRYSTAL_UPSCALE_MANDATE.md) |
| Escalera operativa actual | [Política 9.5.1](server/crystal-upscale-runtime.json), [planificador](server/crystal_runtime_mandate.py) |
| GRAIN-X y sus cuatro clases | [Contrato](grain-x/contracts/grain_contract.json), [mapa](grain-x/contracts/profile_map.json), [doctrina](grain-x/docs/GRAIN_DOCTRINE.md) |
| Identidad y distribución | [Política AURE](config/APE-System-Policy.json), [source-lock](devices/source-lock.json) |
| Criterios de homologación | [Live Acceptance](config/Live-Acceptance-Policy.json), [motor](server/live_acceptance.py) |
| Evidencia de la versión instalada | [Recibo 692](devices/unified-690/osd-owner-692-live-acceptance.json), ADB y AURE actuales |

Referencias SHA-256 del árbol auditado (bytes Git, no normalizar finales de línea al comparar):

| Fuente | SHA-256 |
|---|---|
| Maestro público | 3ddc5387ed9b65ad08d0a7dd866e20ece13dece66bc9368a5f9c9688adcb0f7d |
| Canary original | 52170319598472ff3a239d3051f28d467100ef71372b3ef4354346cb1820b617 |
| Canary v1.1 | 92cdebf8f8a86eae9740bad38689d30e04cbd1c2370db117c1524e70d5fb5c64 |
| Canary v1.2 | dc2d27b42685b3fa1bf40ecb529e08e9825971bc098d709793f86579c57f0878 |
| Manifiesto OMEGA 9.4.2 | bf519e28b9aefa2d7fec4c634aff20ae39c206bbf6564b9133bb916a66ee6067 |
| LAB 9.5.0 | e38b91ade6afe931246a4fb56dac08ff91c03223d1eff1a9deb24bcd000b06c4 |
| Política runtime 9.5.1 | e7739246365a1f1a147f9ff33996ff18ceda7e42acf5ac48ece1ce6e98c3b8db |

GRAIN-X vincula el maestro público con el privado por hash normalizado c3f13b21a40bc09e7c846c13ca1fcb696ed5e423301fa669a0084a85c94ffca4; solo excluye Proxy-Authorization de los perfiles y el campo de autohash de integridad. No publicar el maestro privado.

Repositorio histórico: hefarica/IPTV_Navigator_PRO_v5.4_MAX_AGGRESSION. Source-lock fija 4c0c7a5910adb34f94d6d9e89d79ba27c1e18965 para ARA histórica; master consultado el 08-dic: 70e3d74a690769658ee11bdf65b80b3bd305c3a2. Es fuente de recuperación, no base automáticamente equivalente a 692. La revisión integral del presente SSOT corresponde a main oficial, no a todos los blobs de todas las ramas históricas de ambos repositorios. No desplegar al repo histórico por error.

## 3. Arquitectura objetivo y límites actuales

    Fuente autorizada -> OTT Navigator -> decoder -> actuador visual local permitido -> presentación -> HDMI
                              |                                |
                         MediaSession / HUD              ejecución + raster + PTS
                              |                                |
                              +---- APK APE UNIFIED / SCOT ----+
                                             |
                                   HTTPS API / JSON bidireccional
                                             |
                                    VPS APE / LAB maestro

La flecha hacia actuador es requisito de arquitectura, no evidencia de que la interfaz exista actualmente en OTT. El VPS no recibe ni recomprime la señal. El contenido reproducido sigue local en el Xiaomi. La APK usa mecanismos documentados, privilegios normales y autorizaciones explícitas; no usa ADB en el loop ni modifica la aplicación de terceros. La APK recibe órdenes del VPS, registra aceptación/rechazo local, ejecuta solo lo compatible y retorna recibos correlacionados. Debe existir un actuador real en la ruta de vídeo, no solo recepción de JSON.

| Componente | Implementado / evidencia | Límite |
|---|---|---|
| APE VPS | API HTTPS, perfiles, políticas, governor, planificador y registros | No renderiza el vídeo de OTT |
| ARA + OTTShim | MediaSession, API, readback GRAIN-X, observación y lease | OTTShim inspecciona respuestas; proxy/SessionTap histórico no reinstalado |
| SCOT | MediaProjection local con consentimiento, análisis numérico, proveedor firmado | Captura oscura persistente en muestras OTT; no actuador |
| AURE | Inventario, heartbeat, identificación instalación y reconciliación | Identidad reportada, no attestation; no ligar sesiones por IP |
| LiveOSD | 13 señales, panel 10 s, banner 10 s, ocultación, dueño único | No demuestra por sí mismo calidad óptica |
| OMEGA | Media3 + REA en reproductor propio y pruebas controladas | No integra el renderer interno OTT; efecto espacial aproximado |
| REA SDK | AAR con motor y shaders canónicos, pruebas de admisión | Candidato de laboratorio; no insertado en OTT |
| GPU/VPP/AISR | Inventario público de códecs y hardware, referencias | No existe evidencia actual de un actuador público de VPP para controlar los fotogramas de OTT desde APE |
| Neural V6 | ESPCN y residual/híbrido probados offline, manifiestos | No aprobado para tiempo real ni ejecución OTT |
| Live Edge | Protocolo y guard de secuencia/cursor implementados | Adaptador de segmentos y enforcement real OTT pendientes |

MediaSession: registrar cambios de estado, metadata, callbacks, identidad de sesión y tiempo original de publicación. No convertir la hora de consulta en hora de publicación. MediaSession no da acceso genérico a fotogramas, GPU, buffer real o filtros; acciones disponibles dependen del propietario. Si la sesión está inactiva no inventar reproducción ni inferir controles. SurfaceFlinger/decoder mediante ADB sirven como medición diagnóstica privilegiada de laboratorio, no como capacidad automáticamente disponible para una APK normal. SCOT es una captura de composición observada, no acceso al decoder; si entrega negro, diagnosticar disponibilidad/estado/consentimiento con material propio, no eludir una superficie protegida. No interpretar una muestra oscura como prueba de DRM ni como emisión negra.

### Hardware objetivo y versiones observadas

MiTV-AFMU1, Amlogic AML S905X5M, plataforma s7d, Android 14/API 34. OTT 1.7.6.1 versionCode 26110708. Salida observada 3840 x 2160 a 50 Hz durante vídeo; también 59,94 Hz en otras sesiones/menús. No extrapolar resolución del origen ni raster interno desde HDMI. Inventario [Device Codec Caps](server/Device-Codec-Caps-MiTV-AFMU1.json): 300 consultas declarativas en dos decoders no seguros, diez geometrías y cinco cadencias, HEVC Main10 50/50 combinaciones, AVC High10 0/50 y AVC High 48/50, alcance de consulta SDR y no prueba de decodificación sostenida. Main10 no implica HDR. Android 14 no ofrece la API estándar posterior de MediaQualityManager (API 36). No usar escritura de claves globales como prueba de que el hardware aplica un filtro; no forzar permisos privilegiados.

| Paquete | Versión observada 08-dic 15:54 | Rol |
|---|---|---|
| com.ape.crystalagent | 692 / 4.0.1-unified-692-osd-owner | ARA, integración AURE/SCOT/OMEGA, arbitraje OSD |
| com.ape.liveosd | 8 / 2.6-live-capacity | OSD dueño actual y SCOT firmado |
| com.ape.aure | 2 / 1.1-connectivity | Componente independiente conservado |
| com.ape.rendererlab | 5 / 2.3-omega | Laboratorio independiente conservado |
| studio.scillarium.ottnavigator | 1.7.6.1 / 26110708 | Reproductor real, separado |

## 4. Inventario visual y política de escalado

Los 12 perfiles son P0, P0.5, P1, P1.5, P2, P2.5, P3, P3.5, P4, P4.5, P5, P5.5. La siguiente tabla procede del índice runtime del maestro y de profile_map; son declaraciones de diseño, no identificación de un canal ni parámetros ya aplicados.

| Perfil | Geometría nominal | FPS nominal | Buffer objetivo/máximo/alerta s (continuity 3.1) | Clase de diseño GRAIN-X |
|---|---|---:|---|---|
| P0 | 7680x4320 | 30 | 18 / 26 / 9 | G2_heavy |
| P0.5 | 7680x4320 | 60 | 20 / 30 / 10 | G1_light |
| P1 | 3840x2160 | 60 | 30 / 45 / 12 | G3_upscale |
| P1.5 | 3840x2160 | 60 | 28 / 40 / 12 | G3_upscale |
| P2 | 3840x2160 | 30 | 30 / 45 / 12 | G2_heavy |
| P2.5 | 3840x2160 | 60 | 28 / 42 / 12 | G1_light |
| P3 | 1920x1080 | 60 | 36 / 50 / 14 | G1_light |
| P3.5 | 1920x1080 | 60 | 34 / 48 / 14 | G1_light |
| P4 | 1280x720 | 30 | 42 / 60 / 16 | G3_upscale |
| P4.5 | 1280x720 | 60 | 40 / 56 / 16 | G3_upscale |
| P5 | 854x480 | 30 | 45 / 60 / 18 | G3_upscale |
| P5.5 | 854x480 | 60 | 42 / 58 / 18 | G3_upscale |

Los valores anteriores no equivalen al objetivo live-edge ni al buffer real de OTT: los límites efectivos dependen del ancho de banda medido, RAM, ventana live y adaptador. No aplicar automáticamente buffers largos a una emisión de baja latencia. No sustituir los valores originales por promedios.

Las siete etapas del manifiesto, preservando diferencias por perfil, son:

1. DNR: NLMeans/HQDN3D y reducción de grano calibrada.
2. Debanding/atadenoise/gradfun según cadena exacta; distinguir operación temporal y espacial.
3. Desentrelazado BWDIF solo si corresponde al origen.
4. Escalado con reconstrucción sintética, Lanczos contain y preservación de proporción/área activa.
5. Nitidez adaptativa (unsharp según nivel y CAS en la posición definida por la cadena).
6. Color, rango, transferencias, dither y HDR/SDR según fuente; no forzar BT.709 ni 8 bits sobre HDR/DV desconocido.
7. Cadencia/MEMC con tratamiento de cambios de escena. Objetivo de referencia 120 FPS, no certificación ni orden de cambiar a 120 Hz un HDMI de 50 Hz.

Referencia normalizada: scd=5 del manifiesto se compila como scd=fdiff:scd_threshold=5; transfer st2084 como smpte2084; matrix 2020ncl como bt2020nc. No volver a introducir los valores crudos incompatibles. Cadenas, presets C00/C00C/C08B y parámetros históricos son referencia inmutable; si añaden ruido sintético histórico (por ejemplo noise=alls=8), no replicarlo en vivo sin una decisión de calidad y una comparación, ni borrar el original. GRAIN-X mantiene G0_clean, G1_light, G2_heavy, G3_upscale, BPP/floor gate, Lua y ajuste INC-001 (atadenoise por plano, ratio B/A 2, s=9, p=7). La síntesis histórica G1/G3 y el mandato actual de no añadir grano requieren comparación y resolución explícita; no activar ambas cadenas apiladas ni cambiar el contrato sin evidencia. Casos que requieren conservar el carácter de la fuente no son licencia para añadir arenosidad.

La política operativa 9.5.1 ordena candidatos según la dimensión corta **real** y exige que sean estrictamente mayores sin recortar la fuente:

| Fuente (dimensión corta) | Candidatos nominales, en orden |
|---|---|
| hasta 1080 | 3840x2160 -> 2560x1440 -> 1920x1080 |
| hasta 1440 | 5760x3240 -> 3840x2160 |
| hasta 2160 | 7680x4320 -> 5760x3240 |
| mayor que 2160 | 8K solo si constituye ampliación estricta compatible |

Eliminar candidatos iguales/inferiores, preservar aspecto y SAR y separar canvas nominal, raster activo y modo HDMI. Se puede reconstruir en raster superior y presentar a 4K solo si la mejora y la continuidad resultan medibles. Las recomendaciones históricas v6.0.6 de emulación perceptual a raster nativo 4K y los límites de 6K/8K se conservan como antecedentes/alternativas de laboratorio; prevalece el planificador más reciente para **selección de candidatos**, no para autorización de ejecución. El planificador 9.5.1 no implementa por sí mismo un escalador activo, no declara peldaño activo y no autoriza procesamiento. Las referencias a cabeceras del mandato son declaraciones, no acuses de un renderer. La extensión cf2a02f genera candidatos condicionales con etiquetas HUD frescas, sin asignar perfil ni inventar geometría decodificada.

Preferencia de variante nativa: HEVC Main10 hvc1.2.* / hev1.2.* comprobado, HEVC nativo con profile_idc=2 verificado, AVC compatible (High10 solo cuando soportado), después alternativas históricas. No cambiar el codec reportado, reetiquetar 8 bits como 10 bits ni convertir Dolby Vision/HDR sin homologación. AISR de hardware es aditivo y no demuestra uso ni sustituye el Canary. Ningún escalado o filtro opcional se fuerza a costa de continuidad.

## 5. API, identidad y evidencia

La API es comunicación de control, no listas M3U como estrategia ni transporte de píxeles. Consultar server/server.py, server/aure_api.py y grain-x/server/api.js antes de usar rutas. Los tokens se provisionan en privado y no se publican en README, URL de ejemplos con valor real, logs, recibos o Git. HTTPS autorizado.

| Ruta relativa a /ape/ott | Semántica |
|---|---|
| GET osd-health | Salud, no certificación |
| GET grain/health | Salud GRAIN-X y catálogo |
| GET config/<read-token> / profiles/<read-token> | Maestro/índice, no respaldo nativo |
| GET visual-config/<read-token> | Referencia y registros visuales |
| GET status/<read-token> / ara-summary/<read-token> | Estado y evidencia agregada |
| POST ara-feedback | Observaciones y respuesta ARA con bearer dedicado |
| POST omega-renderer | Órdenes/ACK del renderer propio, bearer separado |
| POST visual-plan/<agent-token> / codec-plan/<agent-token> | Planes advisory y selección compatible, no actuación |
| GET runtime/<read-token>/<session> | Telemetría reciente del governor |
| POST backup/<write-token> / GET restore/<read-token> | Respaldo/restauración nativa, no filtros en vivo |

AURE registra device_id aleatorio de instalación, identidad de paquete, hash, firma, sesión ARA/SCOT/OMEGA y revisión del VPS; no infiere la vinculación por IP ni fusiona sesiones de prueba con OTT. En una futura implementación de actuación, cada comando debe tener versión de contrato, device_id, session_id, epoch/generation, profile_id, seq, TTL, hash de política, etapa, parámetros acotados, precondiciones y fallback. Un ACK de recepción es distinto de ACK de ejecución. El recibo de aplicación debe vincular ID de comando, generación, fuente, ruta real, valores aplicados, raster, trabajo completado y presentación, con rechazo verificable por expiración, error o cambio de canal. Estos son requisitos pendientes cuando no existan campos efectivos en el contrato actual; no afirmar que ya se implementaron.

Latencia: objetivo del control es computar y decidir en milisegundos; no prometer RTT inferior a 10 ms a través de Internet. Medidas previas 114-168 ms HTTPS y otras fluctuaciones; ARA normal 1000 ms y backoff 2000 ms, TTL 2500 ms; OMEGA startup externo 8000 ms y steady 2500 ms. Separar cálculo VPS, RTT, cola, recepción, aplicación y presentación. La protección local debe reaccionar sin esperar una respuesta remota en cada frame; API selecciona políticas/leases y el ejecutor local aplica por frame solo cuando se homologa.

## 6. Matriz de las 13 señales: criterios actuales y trabajo pendiente

Fuente: [LiveCapacity.java](devices/unified-689/LiveCapacity.java), fuente privada exacta UNIFIED 692 OttOsdStatusProvider.kt y OttCompanionMonitor.kt, más logs físicos. Porcentaje = round(100 * aprobadas / 13). 6/13=46%, 8/13=62%, 13/13=100%. No es utilización de GPU ni cantidad de filtros.

| # | Señal y condición vigente | Evidencia y estado al corte / próximo cierre |
|---:|---|---|
| 1 | API: enlace vigente | HTTP 200 confirmado; mantener TTL real |
| 2 | ACK: seq previo positivo y menor que seq actual | Intercambios observados; verificar correlación, no confundir observación con aplicación |
| 3 | OTT: playing en sesión conocida | Reproducción física acreditada antes; a 15:54 MediaSession no entrega sesión activa. Resolver callbacks, estado y pérdida de identidad; no inferir estado solo por actividad |
| 4 | Buffer: playing y buffer_ms >= 3000 | MediaSession vencida/ausente; callback y timestamp original <= 2000 ms. No reciclar 5 s de una publicación vieja. Obtener medición actual autorizada |
| 5 | Protección: playing, protect=false, RAM válida, thermal 0..2 | hold_native activo. No quitarlo para sumar puntos. Necesita buffer, identidad de origen, decoder, perfil y actuación compatibles |
| 6 | HDMI: modo observado coincide con reporte API | 3840x2160@50 Hz observado; cotejar simultáneamente |
| 7 | SCOT: state=2, edad 0..500 ms | Consentimiento y enlace restaurados, capturas oscuras state=5; solucionar captura útil en fuentes autorizadas, no elevar estado 5 a 2 |
| 8 | OTTShim API: directiva válida recibida | Comunicación operativa; no acredita que OTT cambió parámetros |
| 9 | Cadencia: playing y cadence_execution_verified | Presentación nativa medida 50 FPS; campo permanece false en 692. Vincular evidencia fresca, mismo canal, fuente, PTS, drops y ejecución/efecto real que se afirme |
| 10 | Crystal/MPEG: playing y external_filters_verified | hold_native y filtros 0; integrar actuador compatible, etapa y parámetros realmente aplicados con A/B |
| 11 | AISR: playing y aisr_execution_verified | Sin ejecución acreditada; probar reconstrucción efectiva, modelo/algoritmo y raster interno, no solo HDMI o menú |
| 12 | GRAIN-X API: config vigente y edad <= 15000 ms | 12 perfiles recibidos, verificar vigencia |
| 13 | GRAIN-X video: playing, config vigente y grain_live_execution_verified | applied=false en logs. Requiere ejecutar cadena del perfil y comparar ruido/textura con continuidad |

Los cuatro campos de ejecución de 692 se establecen literalmente en false; máximo teórico actual 9/13. El objetivo 13/13 exige modificar su productor para consumir **recibos reales**, no cambiar el literal por true, declarar una prueba de otro reproductor como prueba OTT ni suavizar semánticas. El operador reporta 8/13 al solicitar esta consolidación: cinco faltantes en esa observación, pero no hay desglose contemporáneo comprobado. Las muestras anteriores de 6/13 y 4/13 tienen otras condiciones; no se fija un porcentaje vivo sin captura simultánea del OSD o lectura equivalente validada.

### Cierre por prioridad (backlog técnico, no tarea ya ejecutada)

| ID | Entrega verificable | Criterio de cierre |
|---|---|---|
| P0-CAP | SCOT útil con autorización y bajo coste | Misma reproducción; distinguir vídeo/menú/negro. state=2, edad <=500 ms, presupuesto de análisis <=30 ms, métricas válidas; medir impacto en drops/buffer. Si no hay captura válida, proteger y diagnosticar, no eludir |
| P0-OBS | MediaSession + HUD + identidad | Reconexión de callback, token/epoch correctos, datos originales frescos. Captura de etiquetas por accesibilidad autorizada, separar etiqueta y decoder. No inventar buffer |
| P0-LIVE | Adaptador live-edge y presentación de segmentos | Validar avance y cursor, cero repeticiones adicionales; mantener buffer útil; no confundir solicitud repetida con reproducción repetida. DVR desactivado no es prueba definitiva |
| P1-ACT | Inventario de rutas locales de actuación | Demostrar interfaces públicas compatibles GPU/VPP/decoder de Xiaomi y comandos autorizados de OTT; prueba aislada sobre material claro propio. Si no existe interfaz, declarar no soportada; no depender de correo ni sustituir OTT |
| P1-CAD | Recibo de cadencia dentro de la sesión | Medir PTS, presentación, drops, judder y efecto real, con origen y tiempo; no usar conteo de captura SCOT como FPS del decoder |
| P1-GRN | GRAIN-X real | Cadena/parametría exacta, comparación ruido-textura, sin regresión temporal o de color |
| P1-CRY | Crystal/MPEG real | Etapas compatibles, medición de raster y calidad, A/B controlado, sin falsos claims de cadena completa |
| P1-AISR | Reconstrucción sintética real | Algoritmo, entrada/salida efectiva, calidad y rendimiento sostenido; evaluar peldaños ordenados, no forzar 8K |
| P2-REC | Conectar los cuatro productores a recibos autenticados | Aceptar solo ejecución real de misma sesión con frescura, caducidad y prueba negativa. Pruebas de replay, ACK obsoleto, otra sesión, fixture y dato inexistente |
| P2-DEP | Build, push, CI/CD y APK | Firma/hash/rollback, VPS revisión efectiva, AURE convergencia, OSD único y regresión física |
| P2-CERT | Homologar 13/13 y continuidad | 2 horas, 20 zaps, misma fuente/modo, óptica y temporal verificadas; repetir frente a fallo, registrar N/D y causa |

Los IDs establecen prioridad de trabajo. No ejecutar etapas visuales mientras P0 no demuestre seguridad suficiente. No usar meta 100% para romper el modo nativo seguro.

## 7. Continuidad, no-replay y homologación

El governor legacy calcula throughput Mbps=bytes*8/(duración_ms*1000) y cobertura conservadora mediante EWMA rápido 0,45/lento 0,15 y desviación 0,25, TTL 90 s, 64 sesiones, protección con histéresis, una sesión foreground. Política de continuidad 3.1: memoria, red, tendencia del buffer, advertencia anticipada, backoff, no vaciar datos reproducibles y no retroceder. 46e7d95 agrega live_continuity.py: identidad opaca de fuente/epoch, HLS media/discontinuity sequence o timestamps unwrapped en mismo timeline, posición de presentación, live edge y candidata; admite relectura idéntica de checkpoint sin tratarla como replay. Conserva el cursor a través de generaciones de reconexión en memoria dentro de TTL. Si expira o reinicia servidor, requiere rebind desde checkpoint duradero del adaptador; ese almacenamiento/actuación de OTT sigue pendiente. No elimina dependencias comprimidas ni fuerza seeks. Reconocer saltos, discontinuidad, borde estancado y exceso de latencia; no certificar sin recibos reales del adaptador. ARA actualmente devuelve evidencia de segmentos UNVERIFIED. La cuenta de fotogramas no demuestra que el contenido avance hacia el directo.

Puerta obligatoria del archivo Live-Acceptance-Policy.json: misma fuente/canal/perfil/sesión, comparación A/B y no reencode. Calidad: overshoot luma/croma <=2%, contorno RMS <=0,5 px, grano añadido=0, sharpening croma=0, flicker añadido=0, textura y legibilidad sin regresión. Continuidad: FPS origen preservados, 0 drops/underruns adicionales, tolerancia múltiplo entero 0,02 Hz, cobertura de throughput >=1,3, soak 7200 s, >=20 zaps, objetivo post-zap <=10000 ms. Además objetivo del operador: 0 freezes, cortes o repeticiones adicionales. Las cifras son umbrales de homologación, no garantías universales. MEMC 120 FPS de referencia no significa que la pantalla a 50 Hz presente 120 frames únicos. Separar fotogramas de origen, interpolados, renderizados, completados por GPU, presentados, descartados y repetición de refresco de pantalla. Aceptar un candidato solo con mejora óptica y continuidad conjunta.

## 8. Evidencias y estados históricos: no confundir niveles

| Evidencia | Resultado / límite |
|---|---|
| Lab 07-dic OMEGA 2.1 loopback | 20 ACK aceptados, 496 draws, 0 drops en ventanas aceptadas |
| OMEGA 2.2 HTTPS | 19 ACK aceptados, 417 draws, 0 drops en ventanas aceptadas |
| OMEGA 2.3 ACTION_VIEW propio | 1 ACK, 8 draws, 0 drops en esa ventana; no prueba de handoff real OTT |
| Renderer lab 1440p | 123 renderizados, 77 descartados (38,5%); candidato rechazado. No mezclar con sesiones posteriores |
| UNIFIED 690 | Fuente sintética 1280x720/30, HDMI 3840x2160/59,94, hasta 508 draws en registro citado y cero descartes reportados en esa muestra; no acredita raster interno 4K. Ver recibo original |
| REA | GLES espacial; glDrawArrays y CPU submit no son finalización GPU ni equivalencia NLMeans/HQDN3D/MEMC |
| Neural V6 | Benchmarks offline: throughput insuficiente; 4K->6K->4K previo con regresión; protección de regiones/MLP no certifican imagen OTT |
| AAR 29fbe94 | 4/4 pruebas, SHA-256 f361bb7531681af0297d4d6da5f0ff75293677dbd4bd8971ebfac780368d7b0c, 15498 bytes, 8 clases y 2 shaders; sin permisos, vídeo o claves; no integrado en OTT |
| 08-dic 14:39–14:40 OTT | 611 presentaciones, ~50 FPS, max 20,192 ms, 0 intervalos >30 ms; 95.855 muestras ARA, 95.786 ACK observed, 0 ACK applied, perfil nulo y filtros en cero; no prueba de MEMC/segmentos |
| 08-dic 14:54 después de SCOT | OSD 4/13 en buffering, API degraded confirma enlace; 438 presentaciones, un intervalo 40 ms, buffer mínimo 55 ms, RAM 277 MiB; no causalidad atribuida a SCOT |
| 08-dic 15:19 tras desactivar DVR | 430 presentaciones, 50 FPS predominantes, un intervalo 40 ms; no prueba de ausencia de repetición |
| 08-dic 15:31 | 127 presentaciones, 50 FPS, P95 20,0002 ms; buffer publicación 275 s; SCOT state 5 |
| 08-dic 15:47 | 335 presentaciones en tres ventanas, 50 FPS, P95 20 ms, sin >30 ms; MediaSession active=false, actions=0, custom actions vacías; SCOT state 5. No prueba de mejora visual |
| 08-dic 15:54:55–15:54:59 | OTT PlayerActivity, UNIFIED 692 y legacy confirmados; MediaProjection de LiveOSD activa, SCOT 49,8–50,1 FPS de captura pero state 5; ARA session=false, hold_native, backoff 2000 ms, RAM 330 MiB, HDMI reportado 50 Hz; salud API y GRAIN-X listas, live_ott_filters_verified=false |

La captura sigue siendo el bloqueo inicial. Diferenciar medición local de composición, dato óptico, conteos del protocolo, presentación y declaración del operador. No se ha certificado efecto alguno sobre el canal actual. La condición "sin freeze" es criterio por ensayo, no afirmación a partir de una ventana corta. La comprobación de 15:54 no incluyó modificación de playback, nueva captura ni lectura privada posterior de resumen (no reutilizar credenciales expuestas).

## 9. Registro de versiones y despliegues

| Cambio | Commit / evidencia | Estado |
|---|---|---|
| Referencia inicial y GRAIN-X migrado | docs/grain-x-migration-source.json, docs/GRAIN-X Official Audit.md | 43 archivos migrados, 12 bloques preservados; ejecución visual OTT no validada |
| ARA 681/683, observer adaptativo | devices/ara-683, lab/ara-681-live-20261206 | Historial y patches; no asumir equivalencia con 692 |
| UNIFIED 688/689 | devices/unified-688 y unified-689 | Compatibilidad, GRAIN-X y OSD capacidad; stable publicado 689 |
| Integración 690 | devices/unified-690/Build evidence.json e integration-source-receipt.json | Integración previa, OSD doble real; no promover |
| Corrección dueño OSD | 896c98958ca9527cb96fea271dd5c7fbcb68ea8b | 214 casos de decisión de propietario, 24 pruebas Android de 692 (9 específicas); dos aperturas separadas por 57 ms en 690, ciclo superpuesto ~20 s; 692 excluye duplicado |
| Build 692 | 3d09d7cb87df364e69583d7b7587e31c24846284 | Firma/hash compatibles; APK aplicada in-place el 08-dic 12:08:55 |
| AURE local ADB | 273cb802456a36b2ad858357a71ee9cae98451e4 | VPS observado CONVERGED y NOOP_LOCAL_ADB, no publicación OTA de 692 |
| Mandato runtime | 723326031c63bdfe5f2d19a510e0dd5e86d3d4dc | Planificador desplegado y observado en respuesta privada 9.5.1 |
| HUD condicional | cf2a02f5580ee3458b54233d9e3d840548458ec2 | Commit/push y CI aprobados; revisión efectiva posterior en VPS no acreditada en esta auditoría |
| Live edge/no replay | 46e7d95df1152b1780299fd150b08f13692fecb1 | 18 pruebas nuevas, auditoría 27 módulos; asesoría, enforcement pendiente |
| SDK REA candidato | 29fbe94dd7bf2362476e6f20cad81d788beefb24 | AAR compilado, pruebas locales y workflow SDK aprobado; no desplegado dentro de OTT. Solicitud externa histórica preparada, no enviada ni requisito operativo actual |
| Restauración SCOT | 08-dic 14:48–14:54, logs locales | Usuario autorizó MediaProjection, se restauró ruta legacy firmada; state 5, API backoff. No segunda captura |
| DVR OTT | 08-dic 15:18, comprobación visual | Módulo DVR desactivado, emisión en directo y archivo conservados; no cambiar otros módulos. No acredita live edge |
| Esta consolidación | 08-dic, tres documentos raíz | Documentación y auditoría, sin alterar código, VPS o APK ni reproducción por la acción de documentar |

Artefactos exactos:
- 689 stable fijado en política AURE: ee6e922647a765d43ff6cbc1efe92268efa07189c51875cfb22358bfcf961bf6.
- 690 base: b025ee44fe95977cd33da61f688246c80f7ee46ae3ab53961cb43ad42c1e566f.
- 691 reservado recuperación histórica, no usar sobre 692.
- 692 instalado: 30f5cc2c4481ada7fa03bfe9c561a314dbaeab994a324381b0eeb6bd84666306, 68.510.210 bytes, signer SHA-256 1935b44070faa3a59386ebe3c83aeedf5b834d4b0bd4bed0c256439adc08faf2, no-debug, UID/listeners/accesibilidad conservados. Candidato local, no OTA.
- 693 recuperación verificada de base 690 con versión superior: ef506eb4668ec2691712c033dc8ef0f2952677b7eb051c0ae97ec46399f84e12, mismo signer, 15 pruebas aprobadas, NO instalada. Recupera código 690, por tanto puede reintroducir OSD duplicado; usar solo si necesario y planificar nueva corrección superior. No tratarla como actualización de imagen.
- Build 674 de repo histórico no corresponde a 690/692 y tuvo firmante distinto; rechazar. No confundir CI exitoso en repo histórico con APK instalada.
- Recibo OSD: dos ciclos físicos 12:12:01.749 y 12:12:58.905 con 1 apertura, máximo 1 ventana, detalle/banda ~10 s cada uno; preserve propietario exclusivo. Pruebas físicas posteriores no certifican filtros.

## 10. Auditoría del árbol completo y mapa de implementación

Snapshot Git 29fbe94: 275 archivos exactos, 5.812.996 bytes; 77 JSON parseados, 78 Python AST parseados, cero errores estructurales. Inventario SHA-256 (registros de ruta, tamaño, SHA-256 ordenados): c60c1e48086fc9411e83591e5a4410f43a7af7860a0f1cb52245b1c94830e56f. Se generó inventario local audit-ssot-source-tree.json fuera de Git. Se revisaron grupos, contratos, código central, recibos y procedimientos. Auditor oficial tools/audit/verify-all.py: 27/27 módulos, 215 casos contabilizados, 6 skipped, 209 ejecutados y aprobados, cero módulos fallidos; un módulo reporta verificaciones propias no contabilizadas por unittest. El original anterior a Git no está disponible; baseline histórico exacto del auditor ffff605d0e5b38939889d690de21d5495c0cfc3c. Esto es cobertura de inventario y pruebas, no afirmación de inspección semántica manual de cada línea/branch o equivalencia de todo runtime. El AAR tenía workflow 48156485451 aprobado, API 48156485253 aprobado y reconciliación 48156485486 aprobada a esta revisión; el job SSH histórico se omite si faltan variables/credenciales, no equivale a despliegue físico. Reconciliador autorizado del VPS es una vía efectiva separada; comprobar revisión efectiva por AURE y respuesta fresca.

| Área | Archivos | Contenido y punto de revisión |
|---|---:|---|
| raíz | 4 | README, instalador Windows, atributos y exclusiones |
| .github | 6 | API artifact, full audit, GRAIN-X production, Unified release, AURE reconciliation, SDK |
| config | 5 | Identidad, aceptación, calidad y contratos visuales |
| devices | 38 | Patches y recibos 688/689/690/692, AURE, source lock, inventario codec, HUD |
| docs | 6 | Arquitectura histórica, mandato, GRAIN-X, continuidad y OSD |
| grain-x | 43 | Contratos, generador, Lua, Node API/planner/render-local, scripts de despliegue y pruebas de INC-001 |
| install | 2 | Instalación independiente Linux, sin reemplazar servicio existente |
| lab | 79 | LAB maestro, datos ARA/Neural, OMEGA renderer, AAR SDK y evidencias |
| reference | 4 | Referencias CJS y perfiles de upscale/hybrid, no actuadores automáticamente |
| server | 51 | Maestro y Canary, módulos API, continuidad, políticas, codec, SCOT, Neural, AURE, renderer |
| tests | 27 | Suites de regresión oficiales |
| tools | 10 | Auditor, reconciliador/timer, enrolamiento, promoción y herramientas OMEGA |

Los 275 cuentan el árbol **anterior** a este SSOT, SOP y README revisado. No incluir archivos generados/privados ni credenciales. Ramas oficiales adicionales observadas: crystal-antigrain-12-profiles, feature/aure-system-reconciliation, feature/unified-690-integration, lab/rea-renderer-actuator-20261207, unified-689-grain-x. Revisar diferencias por REA antes de traer una rama; no fusionar indiscriminadamente.

## 11. Registro obligatorio para futuras intervenciones

Cada cambio empieza con el SOP y finaliza actualizando esta memoria (estado, commit, pruebas, revisión VPS, APK, medidas, pendientes), con enlace al recibo no sensible correspondiente. Mantener README como mapa breve y SOP como método; el SSOT guarda hechos y decisiones. Registrar fecha/hora Bogotá, commit inicial/final, hashes, scope, cambios, tests ejecutados/omitidos, medición pre/post, resultado y limitación. Si un dato no es accesible, usar PENDIENTE/NO VERIFICADO y explicar la fuente faltante. No certificar con resultados de otra sesión. No considerar el objetivo final completo hasta las 13 evidencias y la puerta conjunta de continuidad/óptica de la misma ejecución.

## Integración obligatoria del LAB y libro blanco — 2026-12-08

Consultar antes de cada intervención [White Paper APE.md](docs/White%20Paper%20APE.md), [normativa extraída del LAB](docs/LAB-Normativa-9.5.1.json) y [diagrama operativo editable](docs/ape-flujo-operativo.mmd). Se integran los cuatro adjuntos del operador por contenido técnico y hashes de origen, preservando las cadenas históricas. Las 12 cadenas del Excel coinciden exactamente con el manifiesto OMEGA; las 84 etapas y sus umbrales históricos son referencias simuladas, no ejecución. La matriz de 12 perfiles × 5 objetivos contiene 60 criterios de aceptación, no 60 resultados positivos. Evaluar solo peldaños elegibles según geometría real y continuidad; conservar nativo si ninguno se homologa.

**Puerta P0 obligatoria:** material propio claro dentro de OTT por ruta soportada, un solo propietario SCOT consentido y proveedor firmado, ausencia de menú/OSD, tres ventanas piloto consecutivas de 10 s, identidad de instalación + captura + observación ARA + fuente/generación + token OTT vigente. Verificar dominios/unidades de reloj, capa de vídeo, marcas nuevas de presentación y HDMI antes/después. OSD SCOT state=2 y edad 0..500 ms; resumen del servidor active requiere muestra fresca, frames positivos, no oscura, FPS captura >=25 y edad <60 ms; P95 <=30 ms con >=10 frames. Invalidar por las causas de la normativa, no inventar vínculo, tiempo, buffer ni evidencia. Registrar literalmente «correlación temporal, vínculo no verificado» cuando solo hay solapamiento, o «sin correlación temporal verificada» si tampoco existe. Mantener hold_native ante captura inválida o falta de actuador.

**Regresión obligatoria:** ejecutar python tests/test-normativa-operativa.py y el auditor tools/audit/verify-all.py. El test vincula 12 hashes de cadenas, 84 etapas, matriz de 60 criterios, rutas de escalado, calidad/continuidad y límites SCOT. Su PASS no es certificación física. No promover código visual ni APK únicamente por aprobar estas pruebas. Registrar revisión efectiva AURE, build, instalación, captura y ejecución como evidencias separadas.

El libro blanco aclara las rutas independientes de entrega por API: unified-manifest/unified-apk con el actualizador de UNIFIED y aure-reconcile/aure-apk/unified con AURE; ambas verifican identidad e integridad y requieren autorización Android. 692 continúa siendo instalación local reconocida, no OTA. No cambiar permisos, sustituir OTT, publicar binarios privados ni aplicar un efecto no verificado para completar indicadores.

## Revisión 3.0 — raster trazable, fichas SCOT y vigencia AURE (2026-12-08)

Se incorporan los tres nuevos adjuntos del operador sin sustituir los originales ni el LAB anterior: [normativa complementaria de raster](docs/LAB-Normativa-9.5.1-raster.json) y [White Paper](docs/White%20Paper%20APE.md). El Excel conserva las 15 hojas, los 12 raw_graph y 84 etapas; su columna G de Upscaling_12P exige raster activo medido, excluyendo relleno, algoritmo, PTS y búfer reconstruido completado con trazabilidad hasta el presentado. HDMI, canvas y trabajo completado son evidencias diferentes. No aprobar por dimensiones de canvas o contador de draws.

Puerta adicional obligatoria de homologación: medir entrada y SAR, raster activo de reconstrucción y output al compositor, PTS/generación/orden/linaje de búfer y completion GPU; comprobar que el objetivo pertenece a la escalera, que la ampliación es estricta y que continuidad y percepción no retroceden. La matriz 12 × 5 continúa NOT_VERIFIED hasta pruebas reales. No confundir presentación de un fixture/OMEGA con OTT.

Registrar una ficha por ventana SCOT, con tres ventanas de 10 s para el control propio, reloj y unión de identidad, edad/estado/contadores/P95, capa de vídeo, HDMI antes/después/ARA y control negativo. Veredicto N/D si no existe evidencia suficiente. Ante reserva de búfer descendente o no observable, no admitir escalado opcional; cobertura >=1,3 es umbral de ensayo, no garantía. Separar vigencia AURE (edad real <=300 s), deriva de server/GRAIN-X (desconocida no es vacía), master, servicios, HTTPS y artefactos. Cotejar SHA y content_id, y hacer prueba funcional nueva.

**Control obligatorio adicional**: python tests/test-intervention-evidence.py; auditor completo python tools/audit/verify-all.py. El verificador offline tools/audit/intervention_gate.py acepta JSON de recibos privados de AURE, SCOT y raster y devuelve NOT_VERIFIED o STRUCTURE_CONSISTENT; este último nunca otorga autorización, certificación de ejecución ni autenticidad de evidencia. Registrar motivo y volver a medir; verificar manualmente el origen de los recibos y el criterio óptico/2 h/20 zaps. No se incorpora al loop de reproducción, no altera los cuatro flags del OSD, no muta la APK, el VPS ni los contratos de runtime.
## Ciclo 01 — Integridad de observación (08-dic-2026)

Consultar el [registro y matriz del ciclo 01](docs/APE-Ciclo-01.md) y el [recibo 694](devices/unified-690/observation-guard-694-receipt.json). Base d0eea147 verificada, 692 instalada exacta. SCOT alterna 2/3 y presentación nativa ~25 FPS, pero MediaSession inactiva, reserva desconocida y sin vínculo de fuente/actuador visual. Se detectó carrera de respuesta antigua en ARA. Se construyó 694 aislada con guard de generación/epoch/estado/seq/TTL: 31 pruebas Release aprobadas (7 nuevas, 9 OSD), firma y permisos iguales. 694 no instalada ni publicada; 695 recuperación de 692 preparada solo en fuente, no compilada. No promover hasta recuperación y puertas P0. No se alteró el runtime ni se certificaron las 13 señales o los 60 objetivos.

## Ciclo 02 - recuperacion y trazabilidad del LAB

Consultar [registro del ciclo 02](docs/APE-Ciclo-02.md) y [matriz de las 60 celdas](docs/LAB-Celdas-Trazabilidad.json). 695 compilada y firmada desde 692 (24 pruebas); rollback fisico pendiente. 694 sin reinstalar. Correccion candidata de ARA rechaza ACK applied sin actuacion autorizada; 5 pruebas HTTP y auditoria 30/30 modulos, 239 aprobadas y 6 omitidas. No promocionar sin recibo AURE vigente y prueba funcional; no interrumpir OTT activo. Matriz de celdas no certifica aplicacion. Maestro y runtime visual intactos.

## Ciclo 03 - prueba fisica de biblioteca y retorno a directo

[Recibo y matriz del ciclo 03](docs/APE-Ciclo-03.md) · [Diagrama actualizado](docs/ape-flujo-ciclo-03.mmd). Main e6155ef incluye Ciclo 02 y CI 3/3, reconcile omitido. Se probaron OTV y enlace temporal en OTT interno; no se recibio MP4. Se respeto marcador de parada, OTV eliminada, enlace ocultado y directo reanudado (55 presentaciones nuevas). MediaSession active/playing recuperados; buffer original vencido, hold_native. 692 exacta; 694/695 sin instalar. Ninguna celda fisica nueva; sin AURE fresco ni actuador de OTT acreditado. Ver limitaciones de limpieza y alcance del recibo. No promover efecto ni APK.


## Ciclo 04 — HTTPS privado propio en VPS

[Registro y matriz de cierre](docs/APE-Ciclo-04.md). VPS e6155ef acreditado AURE CONVERGED, ruta HTTPS privada de dos objetos probada y revocada (19/19 staging, 18/18 producción); sin servidor PC, sin nueva APK. OTT VOD presentó marcas ~30 FPS, pero SCOT state=6 por exclusión de VodPlayActivity, sin MediaSession vinculada ni marcador óptico comprobado. No certificar reproducción exacta ni actuación. Fuente OTV eliminada, enlace temporal oculto, VPS config SHA original restaurado y directo reanudado. PC exclusivamente ingeniería. Repetir solo mediante VPS autorizado y sin publicar grants. No cambiar gate ni APK en este ensayo.

## Ciclo 06 — Diagnóstico por API bilateral (08-dic-2026)

[Recibo y diagnóstico](docs/APE-Ciclo-06.md), [evidencia JSON](docs/ape-cycle06-api-receipt.json). Prohibido modificar o añadir listas/proveedores; ADB solo mantenimiento autorizado, nunca transporte operativo ni dependencia de pruebas de calidad. AURE CONVERGED e6155ef; 30,028 s de recepción API, 8 registros ACK observación consistentes, luma 16/sd 0/bordes y movimiento 0, buffer y geometría no publicados, hold_native y 0 ACK aplicados. No se acredita muestra óptica ni mejora. Sin cambios runtime ni APK ni nueva infraestructura.
