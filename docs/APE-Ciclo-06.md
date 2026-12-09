# Ciclo 06 — Diagnóstico real del circuito API bilateral

Fecha 08-dic-2026, Bogotá, 20:57–21:05. Repositorio oficial main e6155ef41bde2c0f7d55449fecb107b7bfabc326; base documental 86835764695c5c1e88eb27bd27c019cfbca4ab60. Alcance: canal activo de OTT, sin modificación de listas, proveedor, reproducción, configuración, APK, filtros ni permisos. No se levantó servidor auxiliar ni se reabrió VOD.

## Mandato de transporte

ADB no es el mecanismo operativo de APE. Puede usarse en mantenimiento autorizado, nunca para que MediaSession, SCOT, control, calidad o verificación dependan de él. La inspección inicial de laboratorio leyó identidad instalada y actividad; la primera medición ADB no terminó al fallar una consulta media_session. A petición del operador se interrumpieron las consultas al dispositivo por ADB. El diagnóstico posterior se efectuó exclusivamente sobre el intercambio HTTPS API existente APK/VPS, consultando desde administración SSH los registros de recepción y acuse que produce la propia API. SSH tampoco es canal de control del dispositivo. No se introdujeron solicitudes sintéticas haciéndolas pasar por el Xiaomi. Ninguna lista M3U/M3U8/OTC podrá modificarse ni añadirse para estos ensayos.

## Identidad y base

UNIFIED 692, hash 30f5cc2c4481ada7fa03bfe9c561a314dbaeab994a324381b0eeb6bd84666306. LiveOSD 8, hash 651d0159d196d5ad87f2ba3ed477b88150a6277851b0278fb5a16cea7b885589. OTT Navigator 1.7.6.1, versionCode 26110708, hash 407d4cbb28325e4980071c17e03810ebdbe90e4331d9ad1e72fba97108f27570. Inventario físico inicial; AURE posteriormente reporta UNIFIED NOOP_LOCAL_ADB (clasificación de artefacto instalado, no transporte de la sesión), OSD/AURE/OMEGA NOOP. El consentimiento MediaProjection legacy está vigente según base inicial; la API no certifica autorización de fuente ni acceso a superficie decodificada. No recompilar 694/695 ni instalar. Main y VPS coinciden; content_id c2e6d8c02844db43998e0e1eef5c3f2c00d322c3f7fc7634292046e88023b4df, deriva cero, tres servicios activos, HTTPS operativo. Recibo AURE final edad 50,105 s. Nginx recuperó SHA original 0c34f3e5a767087d9732c584d5db29a3b406ab0239f29d26c78d094920538eff y no quedan snippet, grant o formato de logs del ensayo temporal.

## Circuito completo ya existente

POST ara-feedback: APK -> VPS observa; VPS devuelve directiva y observer_control; siguiente petición confirma ACK y observer_receipt. No confundir una instrucción actual con el acuse de la anterior. Comprobado: seq actual 2597, ACK previo 2596 observed, poll 2000 ms, gap cliente 2048 ms, llegada servidor 2048,924 ms. AURE heartbeat autenticado, seq 6075, edad 6,005 s, RTT 113 ms, RAM 577 MiB, térmica 0. Esto prueba comunicación bilateral y ajuste del intervalo de consultas del observador, no un cambio de captura física ni procesamiento de vídeo. No se modificó el polling ni sus umbrales.

## Tres ventanas API de 10 s

Recibo JSON adjunto. Duración observada en reloj monotónico del servidor 30,028 s. Se recogieron 8 registros distintos persistidos por la API (persistencia nominal >=3 s, no todas las solicitudes). Ventanas 3/3/2 registros. Todos los ACK observed y observer_receipt client_reported_schedule_consistent; todas las muestras de luma 16/sd 0/bordes 0/movimiento 0; SCOT dark_or_unavailable y capture_valid=false. No se registraron imágenes ni píxeles. Captura reportada 24,916–25,088 FPS, edad 7–51 ms, P95 6,808–10,306 ms. sample_age_ms 19–38. Intervalo ordenado 2000 ms, intervalo cliente 2027–2046 ms, servidor 2010,438–2044,120 ms. playing, buffer_ms, geometría fuente y perfil ausentes o nulos en las ocho; captura sin identificador scot_capture_session. HDMI reportado 3840x2160/50 Hz. Estado hold_native/protect=true, filtros cero, apply_authorized=false, acks_applied=0. Las ventanas son registros de API, no ventanas homologadas del SOP: sin vínculo de fuente/generación y reloj del dispositivo ni evidencia física de presentación contemporánea.

## Localización de causa y alternativas

A. SCOT: el propietario real es com.ape.liveosd versión 8. ScotService.onImage calcula localmente desde ImageReader RGBA 320x180, toma región central y rejilla 120x64, publica ScotStatus; ScotObservationBridge lee proveedor firmado y copia números sin sustituirlos. La uniformidad ya existe en las métricas de entrada a ARA y se mantiene en el VPS. No se ha aislado si la entrada ImageReader, recorte o composición es la causa exacta; no se concluye DRM. La condición local dark_pct>=98 y sd<=3 puede clasificar luma 16 uniforme como state 2/3; el servidor ya rechaza esa firma explícitamente (luma<=16, sd<=2). No cambiar estado para aparentar recuperación. La ruta legacy tampoco emite scot_capture_session, por lo que no demuestra identidad de captura y fuente. Una corrección de clasificación local no recupera imagen. Siguiente intervención propia mínima, si se autoriza release, instrumentación numérica local acotada del ImageReader y recorte y unión de captura/sesión/generación/reloj, vía contrato API existente, sin ampliar captura ni eludir restricción. Requiere comprobar dueño y build/recuperación, no es una operación disponible en el contrato actual.

B. Búfer: OttCompanionMonitor usa callbacks originales PlaybackState del propietario OTT, exige publicación y callback <=2000 ms, posiciones comparables y delta <=900000 ms. En referencia 20:52 había publicación antigua (94,6 s), buffer_ms=-1. En registros API actuales playing y buffer_ms ausentes; no se deduce parada física. El consumidor hace bien en no publicar una reserva inventada. La vía de API/JSON debe recibir callback original y generación desde el dispositivo. No se fuerza callback con ADB ni se cambia ajuste OTT. Falta productor de reserva fresco; no se puede reconstruir de heartbeat, RTT, cadencia o posición extrapolada.

C. Actuación: ara_feedback.py limita de manera expresa companion no-fixture a hold_native, filtros 0, no_verified_ott_effect_actuator, native_ott_control=false, protect=true. La ruta MediaSession/SCOT es observación; el AAR REA ya existente necesita anfitrión cooperante con inserción soportada postdecoder. No hay interfaz del dispositivo o de OTT acreditada para efecto sobre fotograma de esa reproducción. No sustituir OTT, no pedir fuente privada, no bypass, no forzar perfil o cambiar umbrales. Sin productor de fuente/PTS/actuación y recibo GPU/raster/presentación, ninguna celda elegible está homologada.

## Matriz final

| Puerta | Antes (20:52) | Después (circuito API 30 s) | Estado |
|---|---|---|---|
| Comunicación bilateral | HTTP 200 hold_native | 8/8 ACK observación consistentes, inventario AURE fresco | PASS de comunicación |
| SCOT útil misma fuente | Luma 16, sd/bordes/movimiento 0 | 8/8 uniformes, capture_valid=false, falta identidad | FAIL |
| Búfer fresco | 94,6 s de antigüedad; N/D | No publicado en 8/8 | NO VERIFICADO |
| Efecto aplicado | Cero ACK de aplicación | Cero ACK de aplicación, source desconocido, sin actuador | NO VERIFICADO |

La calidad no se puede homologar si falta la entrada óptica y el productor de reserva. No se modificó código runtime ni se desplegó nueva APK; no se hicieron zaps, ni pruebas de 2 horas ni A/B. El canal y lista no se tocaron. Se preserva hold_native. No se certifica 13/13 ni 60/60. No se repite el ensayo VOD o M3U. Los archivos de este ciclo son documentación y recibo de la prueba API real, no un nuevo mecanismo de producción.
