# Ciclo 04 — HTTPS privado de material propio y prueba VOD en OTT

**Fecha:** 8-dic-2026, Bogotá, 19:31–19:56. **Main y VPS efectivo:** e6155ef41bde2c0f7d55449fecb107b7bfabc326. Continuación del ciclo 03 (0bc05075b7805005c338e42a5787be8e8e74c420). Resultado: alojamiento/revocación PASS; identidad óptica NO VERIFICADA; SCOT VOD FAIL de admisión. Sin certificación 13/13 ni upscale.

## Identidad y acceso

Se reutilizó el archivo sintético propio existente: testsrc2, H.264 yuv420p, AAC, 1280x720, 30 FPS, 1800 frames, 60 s, 67.208.282 bytes, SHA-256 08bb98d6844d4a2a809e85d6593b19d7eba8a805d70f91c0fd73aa75e2508c7e. No regenerado ni subido a Git. El perfil SSH previamente configurado coincide con el dominio APE por resolución de red; conexión autorizada con verificación estricta del host y BatchMode. VPS CONVERGED, commit/content_id coincidentes, edad inicial 28,1 s, deriva API y GRAIN-X vacía, maestro, servicios, HTTPS y artefactos verificados. Puerto temporal del PC: cero listeners antes y después.

## Alternativas y solución ejecutada

Unified/AURE entrega APK/ZIP; no se reutilizó su credencial ni se abrió ese almacén a vídeo. Nginx dispone de secure_link y deniega HTTP sin TLS en /ape/ott/. Se eligieron dos objetos estáticos fijos, fuera de webroot, provisionados por SSH/SCP y con permisos mínimos, utilizando modalidad de entrega privada por URL separada de credenciales de producción. No hay proxy a URLs arbitrarias, listado, escritura pública, nuevo servicio ni nuevo puerto público. La inclusión de configuración se acotó al HTTPS existente. Firma Nginx secure_link MD5 convencional con secreto aleatorio de 256 bits, distinta por objeto y caducidad 900 s, acceso por posesión del enlace hasta revocación; no atestación del dispositivo. No divulgar URLs. Access log off y error log /dev/null en ubicaciones del ensayo; no afirmar ausencia de registros de terceros. Staging Nginx solo en 127.0.0.1, TLS verificado; después reload graceful del HTTPS real, sin reiniciar API/GRAIN-X. No se cambió la prohibición general de HTTP sin TLS.

Staging: 19/19, índice exacto, tipo/tamaño, SHA, rango 206 e inválido 416, no-store, negativas por falta/firma errónea, objeto cruzado, listado, query, POST y objeto desconocido, expiración 410, revocación 404 y cierre del listener. Producción: 18/18, incluidos HTTP sin TLS denegado y salud existente. Ambos ensayos HTTPS contra Nginx del VPS con verificación TLS/SNI del dominio; producción probada mediante loopback, no confundir con consumo del Stick.

## Ensayo físico, sin servidor PC

En OTT 1.7.6.1 se añadió una fuente propia OTV por el menú de biblioteca, no la lista de canales. Se confirmó la fila exacta, pero no apareció el título del índice en la navegación ejercida: ingestión OTV NO VERIFICADA. Se probó la ruta soportada de enlace temporal directo al MP4, se seleccionó la tarjeta propia y se abrió VodPlayActivity nativa. La capa VOD presentó nuevas marcas próximas a 30 FPS. El único enlace del ensayo apuntaba al VPS, sin servidor PC. Sin embargo la comparación RGB 32x18 local (sin retener píxeles) dio MAE 0,393 repetido y no identificó el patrón. No hay recibo independiente de descarga de OTT identificada (access log desactivado). Por tanto NO VERIFICADO el consumo y marcador exactos, aunque la apertura y presentación VOD son reales.

| Ventana diagnóstica | Duración s | Presentaciones nuevas | FPS | P95 ms | Máximo ms | SCOT |
|---|---:|---:|---:|---:|---:|---|
| 1 | 10,44 | 221 | 29,7671 | 50,0497 | 66,7330 | 6 |
| 2 | 10,38 | 399 | 30,0077 | 50,0496 | 50,0500 | 6 |
| 3 | 10,81 | 392 | 30,0084 | 33,3669 | 50,0499 | 6 |

No son ventanas SOP consecutivas y vinculadas: consultas intermedias y dos posibles pérdidas de anillo SurfaceFlinger. No inferir drops, freezes ni FPS del origen. ARA reporta HDMI 3840x2160/59,9401 en VOD, no raster interno. MediaSession OTT no vinculada. Datos VPS frescos (0,87/2,68/0,66 s; sample_age_ms 25/16/21). SCOT=6 paused_outside_ott, hold_native en las tres.

**Bloqueo exacto:** código existente LiveOSD 8, OttListener.ottVisible() solo admite el paquete OTT y clase terminada en .PlayerActivity; alimenta ScotGate.set(foreground). VodPlayActivity excluida y ScotStatus devuelve PAUSED=6. Confirmación física en las tres lecturas y state=2 al regresar al directo. No es evidencia de DRM. No se cambia gate ni APK por mandato de este ensayo. Próxima intervención, si autorizada: admisión VOD limitada al fixture propio, consentimiento, fuente/sesión/epoch y control negativo; no habilitar indiscriminadamente biblioteca ni usar una sesión de otro reproductor. SCOT dentro del clip NO acreditado. Actuación visual fuera de alcance.

## Reversión

Se salió de VOD, ambas URLs revocadas 404, clip/OTV/grant/snippet/directorio temporal retirados; SHA original del vhost restaurado exactamente y nginx -t aprobado; herramienta root temporal retirada. Tarjeta directa ocultada (única opción disponible; no se acredita borrado de almacenamiento). Fuente OTV exacta eliminada, cero filas. Se volvió a directo con selección visual previa (MAE 0,0241 en región del título de guía, no identificador inequívoco). PlayerActivity, 56 presentaciones nuevas, MediaSession playing, SCOT state 2, 25 FPS, P95 8,838 ms; reserva antigua desconocida y protect=true. APK 692 conservada, consentimiento activo; proveedor/lista/credenciales sin cambios. Hubo interrupción temporal por el ensayo VOD y posterior reanudación; no se afirma continuidad sin interrupciones. VPS AURE posterior CONVERGED, mismo SHA/content_id, edad 14,21 s, deriva cero, salud/servicios activos. PC no aloja ni mantiene puerto abierto. No 7200 s, replay ni prueba de filtros.

## Procedimiento reproducible sin secretos

[Herramienta exacta ejecutada](../tools/lab/owned-control-nginx.py). Administración VPS previamente autorizada, certificado válido, secure_link, clip exacto y directorio de ensayo inexistente. Verificar SHA del vhost actual, ejecutar prepare --expected-vhost-sha SHA, copiar únicamente el MP4 fijo por canal privado, stage y comprobar todos los gates. activate prueba HTTPS real; verify comprueba vigencia. Obtener url --object control.otv o marker.mp4 solo en memoria de cliente autorizado, nunca imprimir a consola compartida, chat, logs o capturas. No activar si falla staging. Al salir de VOD ejecutar revoke: verifica ambos 404, restaura inclusión y salud, elimina clip e índice/grant. Conservar salida real de revoke. [Finalizador exacto de este ensayo](../tools/lab/owned-control-finalize.py) solo después de revoke exitoso, fijado al SHA del vhost del ciclo; no ejecutar sobre otra configuración sin revisar; nunca borrar trabajo ajeno. No subir archivo multimedia, grants ni copias de configuración privada. Estas herramientas no se ejecutan por el reconciliador ni son dependencia del player.

## Matriz de cierre

| Requisito | Estado | Evidencia |
|---|---|---|
| VPS y revisión efectivos | PASS | e6155ef, AURE antes/después, deriva cero |
| Clip y SHA | PASS | descarga HTTPS completa exacta |
| Privacidad, rangos y revocación | PASS | 19 staging / 18 producción; expiración staging, revocación 404 real |
| VOD nativo, sin PC servidor | PASS | actividad VOD y marcas; puerto PC 0 |
| Ingestión OTV por OTT | NO VERIFICADO | fuente guardada, título no encontrado |
| MP4 exacto presentado y marcador | NO VERIFICADO | contraste insuficiente, sin recibo de consumo OTT |
| Asociación SCOT | FAIL | state 6 por gate de actividad; sin MediaSession |
| Proveedor y configuración preservados | PASS | no cambios, directo reanudado, salud |
| Continuidad sin interrupciones de sesión original | NO VERIFICADO | intervención temporal VOD, sin prueba 2h |
| Reversión | PASS | URLs 404, SHA original, ruta/clip/grant/directorio retirados; fuente OTV eliminada, tarjeta oculta |

[Recibo de infraestructura y diagnóstico](ape-cycle04-receipt.json). Las 60 celdas y los 13 indicadores no se promueven por esta prueba.
