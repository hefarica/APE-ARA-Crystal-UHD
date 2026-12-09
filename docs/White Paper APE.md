# APE | White Paper técnico

**Arquitectura, intervención, captura, control, CI/CD y distribución de APK**
**Revisión 2.0 · 8 de diciembre de 2026 · America/Bogota**
**Rama oficial:** hefarica/APE-ARA-Crystal-UHD / main · Base documental: d178cd4d06e5c282960ed9e6169cdf8f49d3fb5c

## Resumen ejecutivo

APE es el sistema propio de mejora visual adaptativa Crystal UHD; no es una tecnología de Samsung. El VPS es el cerebro, la API HTTPS/JSON es el canal bidireccional y la APK UNIFIED es el agente ejecutor local. El Xiaomi Stick 4K conserva OTT Navigator como reproductor. El objetivo es reconstrucción sintética máxima sostenible, reducción de arenosidad, blur, judder, banding y halos, preservación de detalle y color, y continuidad en directo sin repetición de segmentos ni congelamientos adicionales atribuibles a APE. No recomprimir la señal del proveedor ni enviarla al VPS.

El sistema actual **no tiene acreditado un actuador visual dentro de OTT**. Una captura autorizada, un shader en OMEGA, un ACK o una salida HDMI 4K no son prueba de aplicación sobre ese vídeo. El alcance de este documento es intervención técnica y homologación; no es certificado de 13/13 ni una nueva instalación. La normativa y los mecanismos de verificación son obligatorios para cambios posteriores.

**Documentos raíz:** [SSOT](../SSOT.md), [SOP](../SOP.md), [README](../README.md).
**Adjuntos integrados:** libro blanco de 13 páginas, Excel LAB de 15 hojas, flujo Mermaid y SVG. La [normativa extraída y sus cuatro SHA-256](LAB-Normativa-9.5.1.json) y el [flujo editable](ape-flujo-operativo.mmd) son las referencias versionadas. Los originales quedan preservados; no se publican adjuntos binarios innecesarios ni credenciales.

| Estado | Evidencia y alcance |
|---|---|
| Control | ARA HTTPS operativo; hold_native y ACK de observación. No ejecución visual OTT. |
| APK | UNIFIED 692 local ADB, firma/hash conservados. 689 estable fijada, 693 recuperación no instalada. |
| OSD | Dos pruebas físicas registradas con dueño único, detalle y banner de 10 s cada uno. |
| Captura | SCOT consentido y enlazado a proveedor legacy firmado. La última lectura de logs de esta integración (16:56:58–16:57:03) muestra state=5 a ~49–50 FPS de captura. No confirma acceso útil al vídeo ni causa DRM. |
| Escalado | Planificador 9.5.1 y HUD condicional; 12 perfiles × 5 objetivos = 60 criterios, no ejecuciones. |
| Distribución | Reconciliación VPS e interfaces de entrega privada; 692 no se publicó como OTA. |
| Objetivo | 13/13 con recibos y homologación. 8/13 reportado por operador, sin desglose simultáneo acreditado. |

## 01. Mapa de extremo a extremo

La señal de vídeo, los datos de control, la identidad y la entrega de software son cuatro planos diferentes. Flecha discontinua = interfaz condicionada, no capacidad ya ejecutada.

~~~mermaid
flowchart TB
  subgraph VIDEO["Vídeo local en Xiaomi"]
    F["Fuente autorizada"] --> OTT["OTT Navigator / decoder"] --> C["Compositor"] --> H["HDMI y panel"]
    OTT -. interfaz compatible pendiente .-> X["Actuador visual local"] -. resultado .-> C
  end
  subgraph CONTROL["Observación y control"]
    OTT --> M["MediaSession + HUD"]
    C --> S["SCOT / MediaProjection consentida"]
    H --> D["Modo físico"]
    M --> A["APK UNIFIED / ARA"]
    S --> A
    D --> A
    A <-->|HTTPS JSON observaciones y directivas| V["VPS APE / LAB 9.5.1"]
    V <--> G["GRAIN-X, Canary, perfiles, governor"]
    A -. ejecución autorizada .-> X
    X -. recibo real .-> A
    A --> O["LiveOSD: 13 señales"]
    U["AURE / identidad, inventario y salud"] <-->|heartbeat, plan| V
    U --> A
  end
  subgraph DELIVERY["Desarrollo y distribución"]
    PC["PC autorizado: Git, Gradle, ADB"] --> R["GitHub main"]
    R --> CI["CI / manifiesto / pruebas"]
    CI --> VPS["Reconciliador VPS"]
    VPS --> ART["API privada de APK"]
    ART --> U
    PC -. mantenimiento .-> A
  end
~~~

| Plano/componente | Datos | Función y límite |
|---|---|---|
| OTT Navigator | Flujo multimedia, PTS, audio, vídeo | Único reproductor operativo solicitado. |
| MediaSession/HUD | Estado, posición, buffer publicado, cambios, etiquetas disponibles | Sin fotogramas ni control arbitrario de filtros. |
| SCOT | Luma, bordes, movimiento, FPS de captura, estado, edad y coste | Píxeles se procesan localmente; no acceso universal a decoder. |
| ARA/OTTShim | Session, seq, obs, ACK, política/TTL | Valida respuesta. El ACK actual no es ejecución. |
| VPS/LAB | Perfiles, calidad, buffer, live edge, recursos, riesgo | Decide. No recibe ni recomprime el vídeo. |
| GPU/VPP/REA | Etapa y parámetros en un actuador permitido | Integración OTT pendiente. OMEGA propio es un laboratorio separado. |
| LiveOSD | 13 indicadores con frescura | No mide potencia GPU ni inventa filtros. |
| AURE | UUID de instalación, versión, firma, SHA, SDK/ABI, recursos, revisión, recibo | Inventario reportado, no atestación hardware. |
| CI/CD | Commit, tree, SHA256SUMS, manifiesto, tests | Verificación no equivale a despliegue. |
| Entrega privada | Metadatos APK, binario firmado y consentimiento | No es backup/restore OTT ni orden remota arbitraria. |

## 02. Acceso autorizado a infraestructura y dispositivo

### Estación de ingeniería

En el PC autorizado del operador se emplea Desktop Commander para iniciar procesos y leer resultados en PowerShell, Git/gh, Python, Gradle/JDK 17, Android SDK y ADB. Seleccionar la instalación conectada, no obtener contraseñas ajenas ni cambiar su alcance. El trabajo anterior usa una copia local del repo oficial y una copia privada exacta de UNIFIED 692; no publicar rutas de cuenta, identificadores de acceso, claves o binarios. El source-lock histórico fija 4c0c7a5910adb34f94d6d9e89d79ba27c1e18965 en IPTV_Navigator_PRO_v5.4_MAX_AGGRESSION. No desplegar allí ni confundir su build con la 692 instalada.

~~~powershell
# Desde el clon oficial autorizado
git status --short
git remote get-url origin
git rev-parse HEAD
git ls-remote origin refs/heads/main
gh auth status
git log -10 --oneline
~~~

Comprobar árbol limpio y coincidencia de HEAD. Si hay cambios ajenos, no sobrescribir ni resetear. GitHub CLI debe estar ya autenticado; nunca imprimir token. Consultar las instrucciones del SSOT, SOP, este white paper y la normativa antes de editar.

### VPS: control HTTPS y administración

Base: https://iptv-ape.duckdns.org/ape/ott/. El acceso ordinario usa TLS y credenciales de rol ya provisionadas. La salud pública no requiere token. El acceso administrativo se limita al reconciliador root-owned y al SSH restringido de CI si está configurado; no hay una consola root general desde el Stick ni acceso directo verificado mediante contraseña. No copiar llaves, abrir puertos, desactivar TLS ni reutilizar credenciales de otro servicio.

~~~powershell
$base = 'https://iptv-ape.duckdns.org/ape/ott/'
Invoke-RestMethod ($base + 'osd-health')
Invoke-RestMethod ($base + 'grain/health')
# Con el cliente AURE ya autenticado consultar:
# GET /ape/ott/aure-manifest
# GET /ape/ott/aure-topology
~~~

En administración Linux autorizada, los servicios gestionados son ape-ott-api, ape-grain-x y nginx. El reconciliador usa /opt/ape-ott-api y /opt/ape-grain-x/current, con datos privados en /var/lib/ape-ott-api. El servidor existente usa 8765 como valor por defecto del proceso API, con configuración efectiva dependiente del entorno; el instalador independiente usa loopback 8875. No reinstalar producción con el instalador independiente.

### Xiaomi: identificación y mantenimiento ADB

Dispositivo objetivo MiTV-AFMU1, Amlogic AML S905X5M, s7d, Android 14 / API 34. OTT Navigator 1.7.6.1 (26110708), UNIFIED 692 (4.0.1-unified-692-osd-owner), LiveOSD 8, AURE 2 y OMEGA independiente 5 fueron observados. Revalidar al iniciar una intervención. No tocar el televisor principal.

~~~powershell
adb devices -l
# Seleccionar explícitamente el serial autorizado de la lista.
$d = Read-Host 'Serial ADB del Xiaomi autorizado'
if ((adb -s $d get-state).Trim() -ne 'device') { throw 'Sin conexión' }
if ((adb -s $d shell getprop ro.product.model).Trim() -ne 'MiTV-AFMU1') {
  throw 'Dispositivo incorrecto'
}
adb -s $d shell dumpsys package com.ape.crystalagent |
  Select-String 'versionCode=|versionName='
adb -s $d shell dumpsys activity activities |
  Select-String 'topResumedActivity'
~~~

El serial ADB es temporal; no emplearlo como identidad de producción. AURE usa UUID de instalación, credenciales dedicadas y sesiones vinculadas. ADB permite diagnósticos que una APK ordinaria no puede ejecutar; no se instala como canal permanente de control del vídeo.

## 03. Configuración inicial, MediaSession y SCOT

### Orden de puesta en servicio

1. Instalar o actualizar únicamente APK firmadas propias y compatibles. Conservar UID/datos/listeners, sin desinstalar.
2. Abrir UNIFIED, «ARA · APE — Control de OTT», «Autorizar monitor de sesiones OTT» mediante ajustes Android consentidos. Guardar enlace privado por su UI; no incluir bearer en comandos o logs.
3. «APE AURE: mapa y vinculación». La autoridad administrativa emite ticket temporal de una instalación específica; el cliente empareja con POST aure-pair, recibe credencial de instalación, la guarda de forma protegida y envía X-APE-Device-ID según contrato. Ticket de un solo uso, TTL por defecto 600 s, intervalo permitido 30–900 s. Las sesiones legacy sin identidad no se unen por IP.
4. «SCOT: estado y compatibilidad». Si LiveOSD firmado ya tiene MediaProjection consentida, usar esa ruta compatible; no crear una segunda captura. Dueño OSD y dueño de captura se verifican por separado. Si Android pide un nuevo consentimiento, lo otorga el usuario mediante diálogo normal.
5. «Verificar API GRAIN-X». Contrastar 12 perfiles y frescura; no confundir configuración recibida con aplicación. Volver a OTT, verificar sesión y línea base. AURE heartbeat nominal ~5 s, hash completo cada ~60 s o petición explícita; ONLINE <=20 s, STALE <=90 s, después OFFLINE.

### MediaSession

La APK usa NotificationListenerService autorizado y MediaSessionManager.getActiveSessions para hallar MediaController de studio.scillarium.ottnavigator. Registrar callback de PlaybackState, generación, token opaco local, estado, lastPositionUpdateTime, recepción por elapsedRealtime, position, bufferedPosition y acciones publicadas. Al cambiar token o fuente, invalidar callback anterior y reiniciar generación. La lectura de consulta puede proyectar posición; no refresca una publicación antigua. Buffer válido solo con ambas edades <=2000 ms, posiciones válidas y diferencia medible; OSD requiere >=3000 ms. Si no se publica, N/D. Actions=0 y custom actions vacías no autorizan enviar comandos inventados.

### SCOT: acceso a observación de imagen en tiempo real

Ruta actual: MediaProjection consentida -> VirtualDisplay 320x180 -> ImageReader RGBA_8888, capacidad 2 -> acquireLatestImage -> reducción a rejilla 120x64 -> ScotMetrics -> Snapshot -> proveedor firmado -> ScotObservationBridge -> ARA -> VPS. Cerrar cada Image, evitar colas y analizar localmente. Se transmiten números, no la imagen. Una muestra compuesta no prueba acceso a la textura del decoder ni identifica un fotograma individual. Captura negra puede tener varias causas; no inferir DRM ni intentar evadir una restricción.

~~~mermaid
flowchart TD
  F["OTT reproduce material claro propio"] --> A{"MediaProjection autorizada y dueño único"}
  A -->|No| N["N/D / no iniciar efectos"]
  A -->|Sí| S["SCOT: ImageReader 320x180"]
  S --> Q["Rejilla 120x64 y métricas"]
  Q --> B["Proveedor firmado / Bridge"]
  B --> R["ARA session + seq + obs"]
  M["MediaSession / token y publicación"] --> R
  H["HDMI y capa de vídeo / diagnóstico"] --> R
  R --> V{"Frescura, contenido, identidad y reloj válidos"}
  V -->|No| N
  V -->|Sí| P["Observación aprobada de esa sesión"]
  P --> G["Evaluar actuación solo si existe interfaz compatible"]
~~~

## 04. Protocolo P0 obligatorio de captura y unión de evidencia

Aplicar antes de filtros, usando vídeo propio claro con movimiento reconocible dentro de OTT por una ruta soportada. No sustituir OTT por OMEGA y llamarlo equivalente. Registrar el fragmento; dejar desaparecer menú/OSD y no cambiar HDMI. Tomar **tres ventanas consecutivas de 10 segundos** como piloto. No son homologación de 2 horas. Anclar a reloj monotónico del dispositivo, no hora del host ni avance del vídeo. Antes de cruzar timestamps demostrar correspondencia de dominios y unidades. Si cambia canal, capa, generación, sesión, propietario o HDMI, cerrar ventana y comenzar otra. Ejecutar control negativo con cambio normal de fuente y comprobar que se descartan datos viejos.

| Fuente | Campos mínimos de la ficha | Unión necesaria |
|---|---|---|
| MediaSession | paquete, token opaco, epoch, estado, timestamp original/recepción, posiciones si disponibles | Token OTT vigente y misma fuente. |
| SCOT | identidad instalación, owner, proveedor firmado, scot_capture_session si existe, estado, edad, frames, FPS captura, luma mean/sd, dark_pct, edge, motion, P95 | Muestra útil y referencia de captura unida a observación ARA de esa generación. |
| ARA | session_id opaco, seq, sample_age_ms, device_binding, fuente/epoch si disponible, política y ACK | Mismo dispositivo autenticado y misma reproducción, no solo IP. |
| SurfaceFlinger | capa única vídeo OTT BLAST, marcas nuevas de presentación ns, inicio/fin, intervalos P95/P99/max | Solapamiento válido, misma capa; no usar timestamps viejos, ceros ni LONG_MAX. |
| HDMI | modo activo, width, height, hz, ID si consta, antes/después | Modo reportado ARA coincide sin transición. |
| Continuidad | baseline equivalente, PTS, descartes, freezes, underruns, replay | Sin regresión atribuible a SCOT/APE. Si falta dato = N/D. |

Diagnóstico ADB de solo lectura: dumpsys media_projection, dumpsys media_session, dumpsys display, dumpsys SurfaceFlinger --list y --latency sobre la capa exacta confirmada. Conservar solo datos numéricos/redactados y no exportar tokens, contenido privado ni volcados crudos. El período del encabezado SurfaceFlinger no es una marca de fotograma; tomar la columna de presentación real, ordenar, deduplicar, excluir centinelas y comprobar avance entre ventanas. Separar FPS de captura, FPS de fuente, FPS de presentación y Hz del panel.

**Puertas diferenciadas** (normativa del Excel y libro blanco, páginas 3–6):
- OSD SCOT: state=2 y edad 0..500 ms. Servidor active: sample_age <=2000 ms, frames positivos, no cumple condición oscura, capture_fps >=25 y edad <60 ms. Presupuesto de análisis P95 <=30 ms con >=10 frames.
- Video útil: las métricas responden a los cambios del fragmento, no a la UI. MediaProjection activa por sí sola no acredita esto.
- Misma sesión: prueba de identidad de instalación + captura + secuencia ARA + fuente/generación + token OTT + capa + modo HDMI. Si falta vínculo, no aprobar como misma reproducción.
- Continuidad: no sumar descartes, vaciados de buffer, congelamientos ni interrupciones. La captura oscura persistente y costosa obliga a evaluar backoff y coste sin desactivar protección.
- SCOT aprobado es observación, no actuación. Los cuatro campos de ejecución permanecen negativos hasta recibos reales.

| Invalidación local | Código de registro |
|---|---|
| Edad ausente, negativa o >500 ms; no avanza contador | SCOT_STALE / SCOT_NO_NEW_FRAMES |
| Solo interfaz, capa no identificada, muestra oscura | SCOT_UI_ONLY / SCOT_VIDEO_LAYER_UNKNOWN / SCOT_DARK_OR_UNAVAILABLE |
| Cambia modo o discrepancia ARA | HDMI_MODE_CHANGED / HDMI_MODE_MISMATCH |
| Vínculo faltante, cambia epoch, reloj no correlacionable | SESSION_BINDING_MISSING / SESSION_EPOCH_CHANGED / CLOCK_DOMAIN_UNKNOWN |
| P95 excede 30 ms con muestra suficiente o regresión | SCOT_BUDGET_FAIL / CONTINUITY_REGRESSION |

Los códigos son etiquetas de diagnóstico, no estados nuevos de la API. Si hay solapamiento temporal pero falta identidad, escribir «correlación temporal, vínculo no verificado». Si tampoco se prueba solapamiento, «sin correlación temporal verificada». Si hay identidad pero falla una puerta, ventana inválida. Si control propio pasa y canal autorizado sigue state=5, «captura no disponible para ese contenido en esa sesión». No certificar ni asumir causa DRM.

## 05. APIs, identidad y bucle de órdenes

Base HTTPS /ape/ott/. Roles distintos, nunca reutilizar un token de entrega como credencial ARA. Los valores se provisionan en privado; no salen en repositorio, este documento ni logs. Rechazar redirecciones no previstas, payload inválido, expiración y replay.

| Método y ruta | Credencial/función |
|---|---|
| GET osd-health / grain/health | Salud pública, no ejecución. |
| GET config/<read-token> / profiles/<read-token> | Maestro/índice APE, no backup nativo. |
| GET visual-config/<read-token>, ara-summary/<read-token>, status/<read-token> | Referencias y observación agregada. |
| POST ara-feedback | ARA bearer o credencial instalación + X-APE-Device-ID; obs y ACK, max 8192 bytes. |
| POST omega-renderer | OMEGA bearer o instalación vinculada; renderer propio. |
| POST visual-plan/<agent-token>, codec-plan/<agent-token>, telemetry/<agent-token> | Plan/advice y governor para adaptador compatible. |
| GET runtime/<read-token>/<session> | Estado reciente del governor. |
| GET grain/config; GET aure-grain-config | Configuración GRAIN-X autenticada por los mecanismos respectivos. |
| POST aure-pair / aure-heartbeat / aure-reconcile | Enrolamiento, inventario, plan y cola fija. |
| GET aure-topology / aure-manifest | Scope AURE, estado deseado y recibo efectivo. |
| GET aure-apk/{unified,osd,omega,aure} | Binario exacto privado, no instalación. |
| GET unified-manifest / unified-apk | Actualizador UNIFIED, bearer ARA específico. |
| POST backup/<write-token>, GET restore/<read-token> | Respaldo OTT real y recuperación de configuración, no APK. |

Contrato actual ARA representativo (no sustituye el esquema ni es una petición real):

~~~json
{
  "session_id": "<uuid-opaco>",
  "seq": 42,
  "phase": "native",
  "profile_id": null,
  "observations": {
    "fixture": false,
    "playing": true,
    "sample_age_ms": 100,
    "display_width": 3840,
    "display_height": 2160,
    "display_hz": 50,
    "scot_state": 5
  },
  "ack": null
}
~~~

La respuesta real tiene schema ape.ara.directive/1, session_id, seq, action, ttl_ms=2500, source_locked, reencode, native_ott_control y effective_policy. El cliente coteja identidad de instalación/sesión/seq/TTL; conserva ACK previo. En observación OTT real, ara_feedback.py fija hold_native, protect=true, allow_spatial_pilot=false, filtros cero y native_ott_control=false. ARA polling normal 1000 ms, backoff 2000 ms por captura inválida; no equivale a reducir adquisición SCOT. Los campos source_width, source_height, FPS, buffer y perfil se omiten o permanecen desconocidos si no existen datos válidos. No asignar geometría de decoder a partir de HDMI.

~~~mermaid
sequenceDiagram
  participant M as OTT/MediaSession
  participant S as SCOT
  participant A as APK ARA
  participant V as VPS LAB
  participant E as Actuador compatible
  M->>A: estado y generación
  S->>A: métricas y edad
  A->>V: POST ara-feedback, seq, obs, ACK anterior
  V->>A: directiva, TTL, política
  alt Actuador no verificado o riesgo
    A->>A: hold_native, conservar vídeo
    A->>V: ACK observed/rechazo
  else Ruta de actuación homologada (objetivo)
    A->>E: orden local admitida
    E->>A: resultado, raster, GPU, PTS, continuidad
    A->>V: recibo real correlacionado
  end
~~~

El contrato objetivo de actuación debe ligar device_id, session_id, epoch, profile_id, seq/command_id, policy hash, TTL, etapa, parámetros, permiso/capacidad, resultado, raster interno completado, GPU completion y presentación. No declarar esos campos ya implementados para OTT. Expiración, cambio de fuente, datos vencidos, fallo o presión de recursos cancelan orden opcional y conservan reproducción nativa. Medir cálculo VPS, RTT, cola y ejecución por separado; RTT histórico de orden 100–170 ms, no garantía <10 ms. Reacción local inmediata sin esperar API en cada fotograma.

## 06. LAB maestro: política visual y 60 criterios de aceptación

Las 13 hojas históricas v9.4.2 (validación y 12 perfiles) se conservan; el Excel añade Upscaling_12P y Normas_9.5.1. Los 12 hashes de las cadenas completas extraídas coinciden byte por byte con el campo raw_graph del manifiesto OMEGA. Son siete etapas por perfil (84), estado histórico FUSED_SIMULATED_EXECUTED · calidad NO medida; las marcas 0.99, 0.98, 0.97 y 0.95 son umbrales declarados, no puntuaciones medidas. Preservar las expresiones, normalizaciones, diferencias y las 12 marcas MEMC scd=5. No convertir BT.709 en HDR ni inferir SDR/HDR por perfil nominal.

| Perfil | Base nominal de diseño | Clase de referencia | Umbral histórico |
|---|---|---|---|
| P0 / P0.5 | 7680x4320, 30/60 FPS | HDR PQ / BT.2020 | 0.99 |
| P1 / P1.5 | 3840x2160, 60/60 FPS | HDR PQ / BT.2020 | 0.99 |
| P2 / P2.5 | 3840x2160, 30/60 FPS | HDR PQ / BT.2020 | 0.99 |
| P3 / P3.5 | 1920x1080, 60/60 FPS | SDR RIGOR v1 | 0.98 |
| P4 / P4.5 | 1280x720, 30/60 FPS | SDR RIGOR v1 | 0.97 |
| P5 / P5.5 | 854x480, 30/60 FPS | SDR RIGOR v1 | 0.95 |

L1 DNR (NLMeans o HQDN3D), L2 deband/atadenoise, L3 BWDIF solo cuando origen entrelazado, L4 Lanczos contain y reconstrucción, L5 unsharp/CAS según cadena, L6 color y dither, L7 MEMC 120 FPS de referencia. Preservar orden exacto del raw_graph y las diferencias por nivel. scd=5 se normaliza a scd=fdiff:scd_threshold=5 en FFmpeg; st2084 a smpte2084 y 2020ncl a bt2020nc cuando corresponda. GRAIN-X mantiene 4 clases y ajuste INC-001; no apilar síntesis histórica de grano sin comparar. Canary original/v1.1/v1.2 sigue SSOT visual histórico, no ejecución activa.

| Lado corto de la fuente real | Escalera obligatoria |
|---|---|
| <=1080 | 4K 3840x2160 -> 1440p 2560x1440 -> 1080p 1920x1080 |
| >1080 y <=1440 | 6K 5760x3240 -> 4K 3840x2160 |
| >1440 y <=2160 | 8K 7680x4320 -> 6K 5760x3240 |
| >2160 | Evaluar 8K solo si es ampliación estricta compatible. |

Excluir igualdad, inferioridad y geometrías incompatibles. Preservar aspecto y SAR, no recortar ni reducir fuente, no recomprimir ni cambiar HDMI. Restauración nativa no es upscale. Evaluar mayor peldaño elegible; si no supera capacidad, calidad y continuidad, intentar siguiente. Si ninguno se acredita, NOT_VERIFIED / hold_native. El planificador propone, no activa. HUD fresco solo proporciona altura/FPS nominal condicional. Una salida HDMI 4K no demuestra raster procesado.

### Matriz de percepción 12 x 5

Los siguientes cinco criterios se aplican a **cada uno de los 12 perfiles**, total 60 celdas de ensayo. No todas son elegibles: un objetivo igual o inferior a fuente se declara NO APLICA; una alternativa elegible sin evidencia, NOT_VERIFIED. La matriz de referencia inicia sin resultados de ejecución.

| Objetivo sintético | Criterio perceptual complementario |
|---|---|
| 8K | Microtextura más natural y estable que el mejor candidato inferior viable; sin detalle inventado ni parpadeo; ventaja perceptible en panel 4K después de remuestreo. |
| 6K | Mejor separación de piel, césped y bordes finos; sin halos ni pérdidas en paneos; ventaja en panel final. |
| 4K | Marcadores y contornos más legibles a distancia habitual, degradados mejores sin sobreenfoque, halos ni bandas añadidas. |
| 1440p | Menos bloques, ruido o bandas, conservando trama del césped y movimiento sin estelas. |
| 1080p | Rostros, subtítulos y texto más claros, sin piel plástica, contornos dobles ni bloques realzados. |

Comparar mismo fragmento, perfil, modo HDMI, panel y distancia. No regredir textura, color, legibilidad o movimiento. Evidencia de raster interno completado y presentación; cero drops, freezes, underruns, cortes y repeticiones adicionales. Overshoot luma/croma <=2%, contorno RMS <=0,5 px, grano/flicker/realce croma añadidos=0. Preservar FPS y rango dinámico de origen. Margen throughput >=1,3, tolerancia múltiplo entero 0,02 Hz cuando aplique, 7200 s y >=20 zaps, poszap objetivo <=10 s. Ningún piloto reemplaza esta aceptación.

**Aplicación al repositorio:** docs/LAB-Normativa-9.5.1.json liga los cuatro adjuntos por SHA, 12 hashes de gráficos, 84 etapas, 60 celdas, reglas de escalado y puertas. tests/test-normativa-operativa.py comprueba estos invariantes, la política runtime/Live Acceptance y límites SCOT. El auditor oficial recoge el test. Esta puerta de regresión no ejecuta los efectos del LAB en OTT. El runtime no se modifica al adoptar documentación.

## 07. Las 13 señales y la continuidad en vivo

| # | Señal | Evidencia para contabilizar |
|---:|---|---|
| 1 | API | Enlace vigente |
| 2 | ACK | Seq previo confirmado menor que actual |
| 3 | OTT | Playing de sesión conocida |
| 4 | Buffer | Playing, reserva fresca >=3000 ms |
| 5 | Protección | Playing, protect=false, RAM válida y thermal 0..2 |
| 6 | HDMI | Coincidencia de reporte y modo observado |
| 7 | SCOT | State=2, edad 0..500 ms y captura útil acreditada |
| 8 | OTTShim API | Directiva válida |
| 9 | Cadencia | Recibo efectivo de ejecución de esa sesión |
| 10 | Crystal/MPEG | Etapa aplicada, resultado real y prueba |
| 11 | AISR | Reconstrucción efectiva, raster y calidad |
| 12 | GRAIN-X API | Catálogo vigente <=15000 ms |
| 13 | GRAIN-X video | Aplicación real de cadena y config vigente |

El OSD calcula round(100*n/13): 6/13=46%, 8/13=62%. Los cuatro indicadores de ejecución de la APK 692 están fijados a false porque el productor no tiene evidencia de actuación OTT; no cambiar a true ni sumar OMEGA. El objetivo exige conectar a productores reales y probar rechazo de fixtures ajenos, ACK de observación, otra generación y datos vencidos. La señal protección no debe desactivarse para alcanzar porcentaje. No certificar con una sola captura.

Live-edge: server/runtime.py y continuity.py preservan buffer, histéresis, riesgo y una sesión de proveedor. live_continuity.py añade high-water mark, HLS media/discontinuity sequence o PTS desenvueltos en timeline, live edge, ventana y candidato. La observación de descarga no es presentación: un retry puede ser necesario, un segmento ya consumido no se vuelve a presentar. No retroceder, borrar dependencias de decoder, forzar seek ni cambiar proveedor. Tras reconexión conservar checkpoint; tras expiración/reinicio requiere rebind desde adaptador duradero, pendiente en OTT. DVR desactivado es configuración preventiva, no prueba de no-replay. La protección local preserva señal nativa ante red mala, RAM, temperatura o pérdida de evidencia.

## 08. Intervenir código: REA, pruebas, commit y push

~~~
GitHub main -> copia/branch -> REA (recuperar y reutilizar)
    -> cambio acotado -> pruebas específicas + auditoría
    -> revisar staged -> commit -> push -> CI -> integración main
    -> comprobar VPS/APK reales -> prueba física -> actualizar SSOT
~~~

| Responsabilidad | Archivos principales |
|---|---|
| Maestro/Canary | server/APE-Fusion-Premium-OTT-API.json, Canary-Visual-SSOT*.json |
| Decisión | server/ara_feedback.py, crystal_realtime.py, crystal_runtime_mandate.py, crystal-upscale-runtime.json |
| SCOT/calidad | server/scot_observation.py, adaptive_observer.py, adaptive_quality.py |
| Live | server/runtime.py, continuity.py, live_continuity.py |
| Identidad/release | server/aure_api.py, aure_core.py, aure_identity.py, release_bridge.py |
| GRAIN-X | grain-x/contracts, lua, server, deploy |
| Android privado exacto | OttCompanionMonitor.kt, OttOsdStatusProvider.kt, ScotObservationBridge.kt, UnifiedUpdater.kt, com.ape.aure/MainActivity.java |
| OSD y builds | devices/unified-689/LiveCapacity.java, devices/unified-690/prepare-osd-owner-fix.py y recibos |
| Actuador propio | lab/renderer-actuator, lab/ott-renderer-sdk |
| Aceptación | config/Live-Acceptance-Policy.json, tests, SOP, normativa nueva |

~~~bash
# Bash en clon oficial, limpio, ya autenticado.
git status --short
git remote get-url origin
git fetch origin main
git switch -c fix/ape-cambio-verificado origin/main
# Editar solo el alcance, probar casos positivos y negativos.
python tests/test-normativa-operativa.py
python tools/audit/verify-all.py
git diff --check
git add -- ruta1 ruta2
git diff --cached --check
git diff --cached --stat
git diff --cached
git commit -m "fix(ape): cambio comprobado"
git push -u origin fix/ape-cambio-verificado
gh pr create --repo hefarica/APE-ARA-Crystal-UHD --base main \
  --head fix/ape-cambio-verificado --fill
~~~

Integrar tras controles según política/autoridad. Para cambio directo previamente autorizado, comprobar padre HEAD=main remoto y push fast-forward; no force push. El SHA final de main, no el SHA de rama, es referencia de producción. Nunca stage todo indiscriminadamente. Registrar tests omitidos, errores y solución; no borrar pruebas ni originales. El auditor anterior de 29fbe94 registró 27 módulos, 215 casos contabilizados, 209 ejecutados y 6 omitidos. El nuevo test amplía cobertura documental, no certificación física.

## 09. CI/CD y reconciliación efectiva del VPS

~~~mermaid
flowchart TD
  M["main: SHA exacto"] --> CI["CI: pruebas, artefacto API y manifiesto"]
  CI --> Q{"SSH CI habilitado y provisionado"}
  Q -->|Sí| SSH["Comando restringido reconcile-aure SHA"]
  Q -->|No| T["Timer VPS / solicitud AURE coalescida"]
  SSH --> B["Git fetch main / archive / lock"]
  T --> B
  B --> H["Validar hashes y maestro privado normalizado"]
  H --> D{"Hay deriva"}
  D -->|Sí| A["Backup, copia atómica y restart de servicio"]
  D -->|No| N["NOOP"]
  A --> V{"Readiness, hashes y servicios"}
  N --> V
  V -->|Falla| R["Rollback API y DEGRADED"]
  V -->|Pasa| C["Recibo commit/content_id CONVERGED"]
  C --> F["API / AURE y prueba funcional fresca"]
~~~

api-release.yml compila, prueba y empaqueta ape-api-update con COMMIT y SHA256SUMS. ape-universal-reconciliation.yml verifica y construye manifiesto del Git archive (hash de cada archivo, content_id del estado gestionado, política de paquetes). El job SSH solo corre si AURE_CI_DEPLOY_ENABLED=true y están provisionadas las tres credenciales específicas. En su entorno CI, no en un equipo no provisionado, usa SSH BatchMode, StrictHostKeyChecking y comando restringido reconcile-aure con SHA exacto de main. No copiar llaves ni ejecutar comandos root generales.

En la configuración histórica, SSH CI estaba omitido. El servicio /usr/local/sbin/ape-aure-ci --timer root-owned toma lock, procesa marcador fijo /var/lib/ape-ott-api/aure-queue/pending y refresca main al menos cada 300 s, con timer cada ~60 s. AURE «COMPROBAR Y SINCRONIZAR» solicita plan; solo en no convergencia crea cola fija. Heartbeat no dispara comandos privilegiados continuamente. Launcher no ejecuta payload de dispositivo ni rama arbitraria. No desplazar el SHA vigente con uno antiguo.

En reconciliación: validar maestro privado por binding normalizado, comparar archivos gestionados, copiar solo drift con respaldo, reiniciar API si procede y comprobar HTTPS; rollback de API al fallar readiness. GRAIN-X tiene instalador independiente restringido. Verificar binarios privados por hash/tamaño, servicios y dependencias, publicar recibo. CONVERGED requiere todos los gates; si DEGRADED distinguir artefacto faltante de deriva. No reemplazar JIT/PHP u otro servicio.

~~~bash
# Después de integrar main, desde el clon autorizado:
git fetch origin main
EXPECTED_SHA=$(git rev-parse origin/main)
gh run list --repo hefarica/APE-ARA-Crystal-UHD \
  --workflow ape-universal-reconciliation.yml --commit "$EXPECTED_SHA"
# Inspeccionar el ID concreto del run, y sus jobs, con gh run view.
# Solo en una sesión administrativa VPS ya autorizada:
systemctl is-active ape-ott-api ape-grain-x nginx
sudo jq '{commit,content_id,state,checked_at_unix,server_files,grain_files,master_normalized_verified,services,https,error}' \
  /var/lib/ape-ott-api/aure-receipt.json
~~~

Cliente AURE autenticado GET aure-manifest: exigir commit y vps.commit iguales a SHA esperado, content_id iguales, vps.fresh=true (<=300 s; verificar además edad real al usar el recibo), state=CONVERGED, sin drift ni error, master_normalized_verified=true, servicios activos y HTTPS listas. Confirmar respuesta funcional nueva. Un job verde, current o HTTP 200 no acredita despliegue.

## 10. Actualización APK vía API: dos mecanismos reales

~~~mermaid
flowchart TD
  B["Fuente exacta / Gradle Release"] --> V["Firma, SHA, package, versionCode, SDK, ABI y recuperación"]
  V --> S["Staging privado autorizado en VPS"]
  S --> C{"Canal de distribución"}
  C --> U["UNIFIED: unified-manifest + unified-apk"]
  C --> A["AURE: inventario, aure-reconcile + aure-apk/unified"]
  U --> D["Descarga .part en cache privada"]
  A --> D
  D --> Q{"Tamaño, hash, certificado, versión y autorización"}
  Q -->|No| X["Abortar; conservar APK"]
  Q -->|Sí| I["Instalador Android con consentimiento"]
  I --> H["Inventario y SHA instalado / UID / permisos"]
  H --> P["Prueba física, OSD único, telemetría y SSOT"]
~~~

### A. Actualizador propio de UNIFIED

UnifiedUpdater.kt: botón «Buscar actualización APE». GET unified-manifest con bearer ARA configurado, esquema ape.unified.release/1, package_name com.ape.crystalagent, version_code, version_name, signer_sha256, apk_bytes y apk_sha256. Comprueba certificado fijado y certificado instalado. Si versión <= instalada: NOOP. Si superior, límite APK 100 MiB, descarga autenticada unified-apk, cache privada temporal .part, tamaño y SHA exactos, package/version/certificado de archivo, rename y revalidación antes de ofrecer instalar. Evita duplicar descarga, check automático al abrir actividad con intervalo 1 h, solo muestra diálogo en foreground. Android solicita permiso de instalación desde APE y confirmación; no instalación silenciosa. Si el usuario cancela o falla validación, base se conserva.

release_bridge.py sirve el directorio privado unified-release/<version>-<hash12>, manifiesto, APK y ZIP, con puntero current. La ruta de entrega por ticket no se usa para el loop ARA; no publicar ticket. El script histórico promote-689.py es específico de 689, no receta para promover cualquier APK. Para una nueva versión, crear proceso de publicación controlado, verificar manifest/hash/firmante, staging privado y recuperación, cambiar puntero atómico con autorización, comprobar readback exacto y conservar previo. No ejecutar la promoción histórica nuevamente.

### B. AURE: plan de estado deseado

AURE envía ape.aure.inventory/1 con device_id, sdk, abis, players, packages, include_preview. El servidor compara versión, firma, hash, splits, compatibilidad y canal de config/APE-System-Policy.json. Acciones posibles NOOP, INSTALL, UPDATE, REPAIR, OPT_IN_PREVIEW, BLOCKED_SIGNER, BLOCKED_NEWER, BLOCKED_SDK, BLOCKED_ABI, BLOCKED_SPLITS, UNKNOWN_HASH, BLOCKED_ARTIFACT. En el código actual, la UI permite instalar/actualizar/reparar UNIFIED cuando el plan lo autoriza; no todo paquete listado se instala automáticamente.

GET aure-apk/unified entrega el binario exacto en almacenamiento privado aure-artifacts/<sha>.apk con tamaño/hash comprobados en servidor. El cliente compara publicación pinned, paquete, firmante, SDK/ABI, versión, splits y SHA; reusa cache válida, revalida y abre instalador Android en foreground con consentimiento. No redirecciones ni downgrade. Después de instalar, AURE debe reportar versión/hash real, verificar UID, listeners y permisos, y pasar prueba física. Un recibo de plan no acredita instalación.

**Estado 692:** política stable 689; preview 690 solo si coincide con instalación exacta y artefacto, 692 local_adb_candidate con match_exact_installed_no_delivery: NOOP_LOCAL_ADB. No se distribuye 692 por aure-apk ni se declara artefacto del VPS. Una nueva publicación OTA requiere decisión de promoción, binario privado disponible, versión superior y pruebas; no se habilita en esta intervención documental.

## 11. Build, instalación ADB alternativa y recuperación

Usar la fuente privada exacta de la base instalada, no reconstruir desde un repo histórico incompatible. JDK 17, Gradle 8.5, SDK build-tools 34.0.0 según entorno documentado. Conservar APK 692 y preparar recuperación superior al candidato (no usar 693 como upgrade normal). No desinstalar, borrar datos ni forzar downgrade. El hash del archivo y el hash del certificado son dos comprobaciones diferentes.

~~~powershell
# En copia de trabajo privada, con configuración de firma ya autorizada:
.\gradlew.bat :app:testReleaseUnitTest :app:assembleRelease --offline --console=plain
$apk = Read-Host 'Ruta APK release candidata'
Get-FileHash $apk -Algorithm SHA256
# Usar aapt y apksigner del SDK provisionado:
& "$env:LOCALAPPDATA\Android\Sdk\build-tools\34.0.0\aapt.exe" dump badging $apk
& "$env:LOCALAPPDATA\Android\Sdk\build-tools\34.0.0\apksigner.bat" verify --print-certs $apk
~~~

Inspeccionar package, versión superior, no-debug, ABI, min SDK, permisos y recuperación. 692 hash 30f5cc2c4481ada7fa03bfe9c561a314dbaeab994a324381b0eeb6bd84666306; signer SHA-256 1935b44070faa3a59386ebe3c83aeedf5b834d4b0bd4bed0c256439adc08faf2. Recibo físico y policy son referencias; cotejar instalado de nuevo. Recuperación 693 de base 690 puede reintroducir OSD doble, no instalar de rutina.

~~~powershell
# Solo tras comprobar único Xiaomi y autorización del cambio.
$pkg = 'com.ape.crystalagent'
$paths = @(adb -s $d shell pm path $pkg)
if ($paths.Count -ne 1 -or $paths[0] -notmatch '^package:.+/base\.apk$') {
  throw 'Auditar splits antes de continuar'
}
# Guardar base.apk en directorio privado, verificar hash y firma.
# Tras aprobar todos los gates:
adb -s $d install -r $apk
# Repetir pm path, extraer base.apk en privado, cotejar SHA exacto.
adb -s $d shell dumpsys package $pkg | Select-String 'versionCode=|versionName=|userId='
~~~

Comprobar Success, SHA instalado=candidato, firma, versión/UID, autorizaciones preservadas. AURE inventario y nuevo estado real. Repetir arranques/zaps y recepción API. En caso de rechazo, verificar que base quedó intacta; no insistir con flags. Si actualización instalada falla físicamente, retirar efecto opcional y usar solo recuperación autorizada firmada compatible con versionCode superior al instalado y pruebas de datos. Revert Git no revierte APK; mantener releases anteriores y receipts.

## 12. Homologación, registro y solución de incidentes

A/B mismo fragmento autorizado, fuente/perfil, modo HDMI, panel, distancia, color y condiciones. A=OTT nativo; B0=control propio sin efecto; B1=tratamiento compatible. Una prueba de OMEGA no acredita integración OTT. Fragmento histórico propio 720p30, 22 s, 660 frames: revalidar identidad antes de usar. Acreditar trabajo completado por GPU (no CPU submit ni contador glDraw), raster interno, frame presentation, drops, P95/P99, buffer, freeze, replay, calidad perceptual. Cero regresión adicional y puerta de 7200 s/20 zaps. En falla, native fallback, aislar causa y registrar limitación.

| Incidente | Acción verificable |
|---|---|
| SCOT state=5 | Propietario, consentimiento, proveedor, OTT foreground, vídeo propio, frescura; no eludir superficie. |
| MediaSession inactiva | Reenlace legítimo, generación/callback y acciones reales; no inventar buffer. |
| Buffer bajo / riesgo | Protección local, conservar datos, reducir opcionales, medir red. |
| Segmento repetido | Revisar checkpoint, ventana, PTS, timeline y adaptador; no retroceder. |
| OSD doble | Arbitraje propietario; no apagar SCOT arbitrariamente. |
| Filtro no aplicado | Verificar actuador permitido y recibo de misma sesión; no modificar booleanos. |
| VPS drift / artifact faltante | Reconciliar SHA correcto; diferenciar código, binario, servicio y salud. |
| APK firma/hash incorrecto | Bloquear instalación; recuperar solo base exacta autorizada. |

**Ficha de intervención obligatoria**: fecha/hora Bogotá, alcance, SHA inicial/final, archivos, pruebas aprobadas/omitidas/fallidas, CI run, VPS commit/content_id/fresh/drift/health, versión/hash/signer/UID, ruta de captura e identidad de sesión, estado de las tres ventanas y causas, fuente/raster/HDMI, 13 señales, calidad, continuidad/live edge, fallback y próxima acción. Guardar recibos no sensibles, no datos crudos privados. Actualizar SSOT en cada intervención.

## Referencias de implementación

| Fuente versionada | Ubicación |
|---|---|
| Mandato y metodología | [SSOT](../SSOT.md) · [SOP](../SOP.md) · [README](../README.md) |
| Adjuntos incorporados | [Normativa y hashes](LAB-Normativa-9.5.1.json) · [Mermaid](ape-flujo-operativo.mmd) |
| Maestro / Canary | [Maestro](../server/APE-Fusion-Premium-OTT-API.json) · [Canary v1.2](../server/Canary-Visual-SSOT-v1.2.json) |
| LAB | [Manifiesto](../server/omega-visual-manifest.json) · [Política](../server/crystal-upscale-runtime.json) · [LAB 9.5.0](../lab/LAB_Maestro_APE_ARA_Crystal_UHD_v9.5.0_OMEGA_CRYSTAL_UPSCALE.json) |
| API y captura | [server.py](../server/server.py) · [ARA](../server/ara_feedback.py) · [SCOT](../server/scot_observation.py) |
| AURE | [API](../server/aure_api.py) · [Core](../server/aure_core.py) · [Identidad](../server/aure_identity.py) · [Documentación](../devices/aure/README.md) |
| CI/CD | [Workflow API](../.github/workflows/api-release.yml) · [Reconciliación](../.github/workflows/ape-universal-reconciliation.yml) · [Launcher](../tools/aure/vps-launcher.sh) · [Reconciliador](../tools/aure/reconcile_vps.py) |
| Entrega | [Release bridge](../server/release_bridge.py) · [Política paquetes](../config/APE-System-Policy.json) · [Recibo 692](../devices/unified-690/osd-owner-692-live-acceptance.json) |
| Continuidad y aceptación | [Live segment](LIVE_SEGMENT_CONTINUITY.md) · [Live Acceptance](../config/Live-Acceptance-Policy.json) · [Regresión obligatoria](../tests/test-normativa-operativa.py) |
| Fuente privada observada | OttCompanionMonitor.kt, UnifiedUpdater.kt, OttOsdStatusProvider.kt, com.ape.aure/MainActivity.java, ScotService.java; conservar en estación autorizada. |

**Cierre:** el objetivo no es entregar una puntuación, sino una cadena de ejecución demostrable que preserve la calidad y la estabilidad de OTT. La normativa y esta guía gobiernan cualquier intervención. No se acredita aquí nueva captura útil, nuevo filtro, instalación OTA ni homologación 13/13.

## 13. Ampliación normativa v3.0 — raster y fichas de intervención

Fuentes adicionales recibidas 08-dic-2026: Excel LAB Maestro - 12 perfiles, normativa 9.5.1 y raster.xlsx (15 hojas), APE - Libro blanco de intervención y operación.docx (ficha SCOT y Mermaid anexo), ape-libro-blanco(3).pdf (14 páginas; ficha p.6, recibo p.9–10, búfer p.13–14). Sus hashes se fijan en [LAB-Normativa-9.5.1-raster.json](LAB-Normativa-9.5.1-raster.json). Son una ampliación, no un reemplazo de la normativa ni del maestro. Las 12 cadenas extraídas coinciden con los hashes ya versionados. Las 60 celdas son criterios sin homologar.

### 13.1 Raster: medir el contenido activo hasta presentación

La columna G de Upscaling_12P exige que, por objetivo, exista recibo de la misma fuente/sesión/generación con algoritmo, PTS, búfer reconstruido completado y raster activo medido sin relleno, trazado hasta el búfer presentado; HDMI aparte. La ampliación debe ser estricta y sostenible. Si no se demuestra, N/D, nunca aprobar por un canvas de 4K/6K/8K.

~~~mermaid
flowchart LR
  D["Decoder: geometría y SAR, PTS, frame"] --> R["Reconstrucción: algoritmo y comando"]
  R --> G["GPU: completion, búfer, raster activo sin pad"]
  G --> C["Compositor: linaje de búfer y presentación"]
  C --> H["HDMI: modo independiente"]
  A["ARA: fuente / sesión / generación"] --> R
  G -. evidencia .-> V["Recibo de misma sesión"]
  C -. PTS y evidencia .-> V
  H -. modo .-> V
  V --> Q{"Calidad A/B y continuidad"}
  Q -->|No o N/D| N["hold_native"]
  Q -->|Evidencia coherente| P["Revisión independiente y homologación"]
~~~

No confundir el rectángulo de contenido con el canvas que contiene barras negras ni el buffer de red con una textura GPU. Identificar decoder/source_px y SAR, target canvas, active_rect_px=[x,y,w,h], output_sar, dimensiones entregadas al compositor y modo HDMI. La prueba exige área activa dentro de canvas y ampliación de fuente sin recorte ni reducción de dimensiones; comprobar proporción teniendo en cuenta SAR (el verificador exige el área contain correspondiente al objetivo con un margen de alineación de dos píxeles para salida cuadrada). Para un escalado con PTS no modificado, trazar decoded_frame_ref -> reconstructed_buffer_ref -> presented_buffer_ref, relación padre/hijo, PTS coincidente, completion GPU y timestamps ordenados en dominio compatible. Otros casos como MEMC requieren una prueba específica de correspondencia de PTS y no se admiten automáticamente en este verificador. Una salida 4K puede proceder de una reconstrucción 6K/8K, pero la ventaja debe acreditarse después de remuestreo y no inferirse de HDMI. No certificar una sesión por otra.

### 13.2 Ficha obligatoria SCOT (repetir para cada una de las tres ventanas piloto)

| Campo | Registro |
|---|---|
| Fecha / ventana | Bogotá: ____; inicio/fin monotónicos: ____ / ____; dominio/unidades: ____ |
| Identidad | Instalación, SCOT, ARA, seq, fuente y epoch, sesión OTT vigente: ____ |
| Edad / estado | Edad ms: ____; state: ____; frames inicial/final: ____ / ____; FPS captura: ____; P95: ____ |
| Capa | Referencia de vídeo: ____; vídeo útil / solo OSD / oscuro / desconocido |
| HDMI | Antes: ____; después: ____; ARA: ____; cambio y momento: ____ |
| Continuidad | Baseline, buffer, descartes, vaciados, freezes, replay: ____ |
| Resultado | Solapamiento: sí/no/N/D; vínculo: sí/no/N/D; motivos: ____; acción: ____ |

No registrar tokens ni títulos privados. Invalidar SCOT_STALE, SCOT_NO_NEW_FRAMES, SCOT_UI_ONLY, SCOT_VIDEO_LAYER_UNKNOWN, SCOT_DARK_OR_UNAVAILABLE, HDMI_MODE_CHANGED, HDMI_MODE_MISMATCH, SESSION_BINDING_MISSING, SESSION_EPOCH_CHANGED, CLOCK_DOMAIN_UNKNOWN, SCOT_BUDGET_FAIL o CONTINUITY_REGRESSION. Las etiquetas describen evidencia, no estados inventados del servidor. Si falta identidad o tiempo, anotar literalmente las categorías del SOP. Una ficha rellena por el operador no autentica por sí sola la medida.

### 13.3 Recibo AURE y reserva de búfer

El recibo debe cotejar commit esperado y recibido, content_id, vps.fresh y edad real 0..300 s, CONVERGED, server_files.drift y grain_files.drift arrays vacíos (ausencia no equivale a cero), maestro normalizado, servicios/HTTPS activos, artefactos y error nulo. Un recibo antiguo aunque fresh=true se invalida. Registrar prueba funcional aparte. No extrapolar vigencia de AURE a SCOT o ejecución. En el buffer, exigir reserva reproducible fresca, tendencia no descendente para admitir opcionales y margen >=1,3. No afirmar que tener red garantiza ausencia de vaciado; preservar señal y desactivar solo opcionales ante riesgo o N/D.

### 13.4 Verificador offline (sin regresión del camino de reproducción)

Se incorpora tools/audit/intervention_gate.py con CLI para recibos AURE, piloto SCOT y raster; el código define el esquema de intercambio propuesto para pruebas, no afirma que 692 ya publique todos los campos. El recibo debe prepararse desde mediciones reales redactadas; los hashes de referencias apuntan a evidencias conservadas en privado. Este mecanismo verifica coherencia estructural y umbrales, no autenticidad física; nunca autoriza actuation ni marca 13/13.

~~~bash
python tests/test-intervention-evidence.py
python tools/audit/verify-all.py
python tools/audit/intervention_gate.py aure <recibo-privado.json> --expected-commit <sha-main>
python tools/audit/intervention_gate.py scot <tres-ventanas.json>
python tools/audit/intervention_gate.py raster <recibo-raster.json>
~~~

Código de salida 0 significa STRUCTURE_CONSISTENT, 2 significa NOT_VERIFIED. No usar un archivo de prueba sintético como evidencia de producción. El verificador no hace red, ADB, captura, ni escritura a servicios y no se importa en server. Un cambio de código se admite solo tras regresión, revisión y prueba funcional correspondiente. Las tres fuentes nuevas y la normativa anterior quedan vinculadas por hash; no se modifica el runtime de vídeo ni se instala APK en esta intervención.

## 14. Ciclo 01: guard de observación, preservación y retorno

[Registro completo, matriz, rutas y Mermaid](APE-Ciclo-01.md). 694 es una candidata de integridad observacional, no un actuador. Se verifica vigencia desde inicio de observación y se rechaza la respuesta anterior ante cambio de generación/epoch/estado o seq. No modificar el reproductor ni publicar 694 hasta validar recuperación 695 y efectuar el piloto autorizado. 692 permanece instalada. No se acredita nuevo VPS, OTA o actuación visual.

## Ciclo 02 - recuperacion y trazabilidad del LAB

Consultar [registro del ciclo 02](APE-Ciclo-02.md) y [matriz de las 60 celdas](LAB-Celdas-Trazabilidad.json). 695 compilada y firmada desde 692 (24 pruebas); rollback fisico pendiente. 694 sin reinstalar. Correccion candidata de ARA rechaza ACK applied sin actuacion autorizada; 5 pruebas HTTP y auditoria 30/30 modulos, 239 aprobadas y 6 omitidas. No promocionar sin recibo AURE vigente y prueba funcional; no interrumpir OTT activo. Matriz de celdas no certifica aplicacion. Maestro y runtime visual intactos.

## Ciclo 03 - prueba fisica de biblioteca y retorno a directo

[Recibo y matriz del ciclo 03](APE-Ciclo-03.md) · [Diagrama actualizado](ape-flujo-ciclo-03.mmd). Main e6155ef incluye Ciclo 02 y CI 3/3, reconcile omitido. Se probaron OTV y enlace temporal en OTT interno; no se recibio MP4. Se respeto marcador de parada, OTV eliminada, enlace ocultado y directo reanudado (55 presentaciones nuevas). MediaSession active/playing recuperados; buffer original vencido, hold_native. 692 exacta; 694/695 sin instalar. Ninguna celda fisica nueva; sin AURE fresco ni actuador de OTT acreditado. Ver limitaciones de limpieza y alcance del recibo. No promover efecto ni APK.


## Ciclo 04 — HTTPS privado propio en VPS

[Registro y matriz de cierre](APE-Ciclo-04.md). VPS e6155ef acreditado AURE CONVERGED, ruta HTTPS privada de dos objetos probada y revocada (19/19 staging, 18/18 producción); sin servidor PC, sin nueva APK. OTT VOD presentó marcas ~30 FPS, pero SCOT state=6 por exclusión de VodPlayActivity, sin MediaSession vinculada ni marcador óptico comprobado. No certificar reproducción exacta ni actuación. Fuente OTV eliminada, enlace temporal oculto, VPS config SHA original restaurado y directo reanudado. PC exclusivamente ingeniería. Repetir solo mediante VPS autorizado y sin publicar grants. No cambiar gate ni APK en este ensayo.

## Ciclo 06 — Diagnóstico por API bilateral (08-dic-2026)

[Recibo y diagnóstico](APE-Ciclo-06.md), [evidencia JSON](ape-cycle06-api-receipt.json). Prohibido modificar o añadir listas/proveedores; ADB solo mantenimiento autorizado, nunca transporte operativo ni dependencia de pruebas de calidad. AURE CONVERGED e6155ef; 30,028 s de recepción API, 8 registros ACK observación consistentes, luma 16/sd 0/bordes y movimiento 0, buffer y geometría no publicados, hold_native y 0 ACK aplicados. No se acredita muestra óptica ni mejora. Sin cambios runtime ni APK ni nueva infraestructura.
