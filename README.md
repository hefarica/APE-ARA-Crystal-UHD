# APE · ARA · Crystal UHD · SCOT · AURE · OMEGA

**Proyecto oficial de mejora visual adaptativa para OTT Navigator en Xiaomi Stick 4K**
**Memoria consolidada:** 8 de diciembre de 2026 · Rama oficial main · Base técnica auditada 29fbe94dd7bf2362476e6f20cad81d788beefb24

## Leer antes de actuar

| Documento | Función |
|---|---|
| [SSOT.md](SSOT.md) | Fuente única de verdad operativa: mandato, arquitectura, 12 perfiles, 13 señales, historial, hashes, evidencias, pendientes y auditoría |
| [SOP.md](SOP.md) | Procedimiento obligatorio desde diagnóstico hasta build, despliegue, prueba física, recuperación y actualización de memoria |
| [README.md](README.md) | Entrada al proyecto, estado y rutas de trabajo |

Cada intervención debe comenzar leyendo estos documentos, comprobar Git y la versión realmente desplegada, reutilizar el desarrollo existente y terminar actualizando el SSOT. No confiar únicamente en recuerdos del chat. El maestro y los contratos versionados siguen siendo la fuente de verdad de los valores de código.

## Propósito

El VPS es el cerebro de APE. La API HTTPS/JSON comunica decisiones y telemetría; la APK APE UNIFIED es el agente local; el Xiaomi ejecuta tratamientos visuales compatibles, conjuntamente con OTT Navigator, que permanece como reproductor. MediaSession sincroniza los eventos que OTT publica; SCOT aporta observaciones numéricas cuando la captura es útil; la verificación física acredita presentación y actuación.

Crystal UHD es el sistema propio de APE, no la tecnología de Samsung. Busca máxima nitidez natural, reducción de ruido/arenosidad, blur, judder, banding y artefactos, reconstrucción sintética y preservación de color, detalle y movimiento. La señal del proveedor no se recomprime ni se degrada para forzar un efecto. Objetivo: 13/13 señales del OSD verificadas con continuidad en vivo, sin cortes, congelamientos ni repeticiones adicionales atribuibles a APE. No confundir porcentaje con uso de CPU/GPU ni prometer cero fallos externos.

    VPS / LAB maestro <---- HTTPS API JSON ----> APK APE UNIFIED
                                                       |
                                     OTT Navigator / MediaSession / SCOT
                                                       |
                                     Actuador local compatible (pendiente)
                                                       |
                                                Imagen y HDMI

La interfaz de actuación en la ruta de vídeo no está verificada para OTT. Tener GPU, permiso de captura o API no acredita esa ejecución. No sustituir OTT ni eludir superficies protegidas. El SDK host y OMEGA son recursos propios de desarrollo, no soluciones homologadas para reproducción interna de OTT. No depender de correos ni solicitar código fuente de terceros como tarea operativa.

## Estado verificable

| Área | Estado al corte |
|---|---|
| API y catálogo | Operativos, 12 perfiles disponibles; salud no prueba filtros |
| VPS planificador 9.5.1 | Observado en respuesta privada desde 7233260 |
| APK UNIFIED | 692 instalada in-place; firma/hash preservados; 693 recuperación sin instalar |
| OSD | Exclusión de doble panel comprobada físicamente |
| AURE | Heartbeats, hashes y reconciliación; 692 reconocida localmente, sin OTA |
| SCOT | Consentimiento y ruta legacy firmada recuperados; state 5 en últimas muestras, captura útil pendiente |
| MediaSession | Puede estar inactiva o tener buffer vencido aunque exista presentación física; resolver observación |
| Live-edge / antirreplay | Control de decisión implementado; adaptador y prueba real de segmentos pendientes |
| Planificador Crystal | LAB 9.5.0 conectado mediante 9.5.1; HUD condicional; sin autorización de escalado efectivo OTT |
| OMEGA / REA | Ejecución espacial medida en material propio, no cadena completa ni integración OTT |
| SDK host | AAR compilado, 4 pruebas, CI aprobado; no instalado en OTT |
| GRAIN-X video, AISR, Crystal/MPEG, cadencia de efecto | Sin recibos de ejecución OTT; cuatro campos de 692 siguen false |
| 13/13 | Objetivo pendiente. Operador reporta 8/13; falta desglose contemporáneo verificado |

Última comprobación de esta consolidación: 15:54:55–15:54:59 Bogotá, Xiaomi MiTV-AFMU1, Android 14/API 34, S905X5M; OTT 1.7.6.1, PlayerActivity, HTTP 200, hold_native, backoff_invalid_capture, SCOT captura ~50 FPS pero state 5. GRAIN-X listo, filtros OTT no verificados. No se certifica la última revisión VPS únicamente por CI. Consulte SSOT para cronología exacta, pruebas y decisiones.

## Fuente oficial y módulos

- [Maestro 12 perfiles](server/APE-Fusion-Premium-OTT-API.json) y [Canary v1.2](server/Canary-Visual-SSOT-v1.2.json) (conservar [original](server/Canary-Visual-SSOT.json) y [v1.1](server/Canary-Visual-SSOT-v1.1.json)). Quince tiers HEVC de referencia, cinco presets espaciales; 720p60 L120, 360p30/60 L63/L90. Referencias, no codec fabricado ni calidad certificada.
- [LAB 9.5.0](lab/LAB_Maestro_APE_ARA_Crystal_UHD_v9.5.0_OMEGA_CRYSTAL_UPSCALE.json), [84 etapas del manifiesto](server/omega-visual-manifest.json), [política de escalera](server/crystal-upscale-runtime.json), [motor de selección](server/crystal_runtime_mandate.py). No copiar las cadenas como si fueran un actuador de OTT.
- [GRAIN-X](grain-x/docs/GRAIN_DOCTRINE.md), sus contratos, Lua, generador, API y auditoría histórica [migración oficial](docs/GRAIN-X%20Official%20Audit.md). INC-001 aprobado en su ámbito, configuración recibida no es aplicación.
- [Arquitectura histórica](docs/Architecture.md), [continuidad live](docs/LIVE_SEGMENT_CONTINUITY.md), [arbitraje OSD](docs/UNIFIED_OSD_OWNER.md), [Live Acceptance](config/Live-Acceptance-Policy.json).
- [Source lock histórico](devices/source-lock.json), [UNIFIED 690](devices/unified-690/README.md), [evidencia 692](devices/unified-690/osd-owner-692-live-acceptance.json), [AURE](devices/aure/README.md), [política de identidad](config/APE-System-Policy.json).
- [OMEGA renderer lab](lab/renderer-actuator/README.md), [SDK REA host](lab/ott-renderer-sdk/README.md), [evidencia compilación SDK](lab/ott-renderer-sdk/build-evidence-local.json). Las pruebas propias, offline y simuladas no se trasladan al OSD de OTT. Neural V6/ESPCN y referencias de codec son laboratorio sin certificación live.
- [Auditor oficial](tools/audit/verify-all.py), [API workflow](.github/workflows/api-release.yml), [reconciliación](.github/workflows/ape-universal-reconciliation.yml), [SDK workflow](.github/workflows/ott-renderer-sdk.yml).

El repo histórico IPTV_Navigator_PRO_v5.4_MAX_AGGRESSION es referencia para REA y fuentes fijadas, no objetivo de despliegue actual ni fuente de APK 692 automáticamente equivalente. Las fuentes privadas exactas, llaves de firma, catálogo del proveedor, OTT APK, backup nativo y tokens no se publican en Git.

## Flujo de trabajo

1. Leer SSOT/SOP; identificar el siguiente bloqueo real, empezando por captura útil y observación de la reproducción.
2. Auditar fuente, estado de dispositivo, API, revisiones, muestras y métricas con alcance autorizado. Preservar continuidad y código previo.
3. Implementar en copia aislada; probar contrato, etapa, casos de fallo y recuperación. Exigir evidencia de la misma sesión.
4. Commit + push al repo correcto. CI/CD del VPS con comprobación efectiva de revisión. APK con hash y firma original, ADB install -r al Xiaomi autorizado, recuperación verificada de versión superior. No desinstalar ni sobrescribir trabajo ajeno.
5. Homologar calidad, cadencia, continuidad, live-edge/no-replay y OSD, según SOP. Registrar resultados y actualizar memoria.

## Pruebas y despliegue

    git status --short
    git rev-parse HEAD
    python tools/audit/verify-all.py

La auditoría del 08-dic recorrió 275/275 archivos del árbol anterior a esta documentación, validó 77 JSON y 78 Python, y aprobó 27/27 módulos: 209 pruebas ejecutadas sin fallos y 6 omitidas (215 contabilizadas). No significa cobertura semántica de cada rama histórica ni 100% visual. El auditor usa baseline histórico fijado; no cambiar el original para satisfacer tests. Para pruebas del SDK, consultar su README; la compilación AAR no instala un renderer.

**Producción existente:** usar reconciliador autorizado y CI/CD, no sustituir JIT, PHP, GRAIN-X ni otros servicios. AURE debe acreditar la revisión/hashes efectivos. Los jobs de verificación pueden pasar aun si se omite despliegue. APK 692 es candidato local ADB reconocido mediante NOOP_LOCAL_ADB; 689 continúa como stable fijado y 693 es recuperación histórica, no versión a instalar de manera ordinaria.

**Instalación independiente:** Install-APE.bat en Windows (WSL Ubuntu con systemd), Install-APE.bat user@host o alias SSH para host remoto autorizado; Linux con sudo bash install/install-linux.sh. Python 3.10+ y systemd. El servicio separado escucha loopback 127.0.0.1:8875; usar HTTPS mediante proxy/túnel autorizado. No reemplaza despliegue preexistente ni instala OTT/ARA. Proveer credenciales por canal privado.

## Contrato API

Rutas bajo /ape/ott; consultar server/server.py, aure_api.py y grain-x/server/api.js. GET osd-health y grain/health para salud. GET config, profiles, visual-config, status y ara-summary con token de lectura; POST ara-feedback con bearer ARA, POST omega-renderer con credencial separada, POST visual-plan y codec-plan con token de agente, runtime para lectura de telemetría reciente. POST backup y GET restore operan sobre respaldo nativo real, no sobre efectos. No compartir valores de token, rutas de canales, claves o media. Una confirmación de transporte o un archivo JSON no es ejecución de imagen.

## Regla de cierre

Solo se declara terminado cuando la evidencia vincula las 13 señales, la misma fuente y sesión, óptica y procesamiento real, sin regresión de continuidad bajo el protocolo de aceptación. Mientras la captura sea inválida o el actuador no exista, mantener protección y documentar el bloqueo, no aumentar el contador artificialmente. El SSOT guarda el avance y el SOP exige actualizarlo tras cada intervención.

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
