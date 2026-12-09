# APE — Ciclo 03: prueba física de biblioteca y recuperación de MediaSession

**Fecha:** 2026-12-08, 19:11–19:27 Bogotá.
**Base observada de main:** e6155ef41bde2c0f7d55449fecb107b7bfabc326 (merge PR #1; el árbol coincide con el candidato 6481a3c).
**Resultado:** PARCIAL / piloto óptico no acreditado. No se promovió APK ni se modificó runtime de vídeo.

## Cuatro estados independientes

| Estado | Evidencia |
|---|---|
| Código | main e6155ef; CI 48193280946 (API), 48193280768 (auditoría) y 48193280750 (reconciliación): éxito. Job verify success, reconcile skipped. Candidato anterior 6481a3c: sus dos workflows manuales aprobados. |
| Build | 694 SHA-256 f43d5d0a1f929145e41ae512f0389e2e0d5f9178de381fbe7973d1633bd963ca; 695 SHA-256 767b6f6a02ad947a05f4e02abcf18b732258af3e0fab48f2a9a608d11d2b252a; ambos coinciden con los binarios locales existentes. No reconstruidos. |
| Instalación | 692 SHA-256 30f5cc2c4481ada7fa03bfe9c561a314dbaeab994a324381b0eeb6bd84666306, comprobado antes y después. Paquete com.ape.crystalagent. Captura legacy consentida conservada. |
| Función | MediaSession inactiva antes; active=true/playing=true tras retorno a directo. Buffer original vencido; sin ejecución visual. |
| VPS efectivo | No se obtuvo un recibo AURE autenticado completo de 0–300 s. Heartbeats y salud positivos no lo sustituyen. No afirmar deploy efectivo de e6155ef. |

## Prueba ejercida en OTT

Se generó un MP4 propio de control (testsrc2 y modulación de luminancia periódica), 1280×720, 30 FPS, 60 segundos, 1800 fotogramas. SHA-256 08bb98d6844d4a2a809e85d6593b19d7eba8a805d70f91c0fd73aa75e2508c7e. El fragmento es independiente del proveedor y del fixture histórico. El host HTTP temporal se restringió a la interfaz privada y dos IP permitidas (PC y Xiaomi), dos recursos exactos (OTV y MP4), sin rutas de terceros, sin cambios de firewall ni exposición pública; cierre automático y marcador de parada. El host recibió HTTP 200 local y una conexión diagnóstica del shell del Stick con petición mal formada HTTP 400. No confundir accesibilidad de red de shell con acceso de la aplicación.

1. Ajustes de OTT > Biblioteca multimedia > Fuentes proporcionadas por el usuario. Lista inicialmente vacía; reproductor interno seleccionado. Se guardó la entrada OTV privada por UI. La biblioteca no mostró el fragmento y el servidor no registró una solicitud OTV válida procedente de OTT. No se modificó la lista del proveedor.
2. En la vista Carpetas > ajustes de biblioteca se encontró la opción soportada «Añadir enlace temporal a un flujo a la biblioteca». Se creó una única entrada temporal con el MP4 propio. Al seleccionarla y pulsar OK, OTT abrió su propia VodPlayActivity y creó dos capas SurfaceView, una BLAST. Se observó el inicio 00:00 y modo reportado 59,94 Hz; no hubo descarga MP4 válida ni evidencia de avance del vídeo. No declarar que los fotogramas del fixture se reprodujeron. El host registró cero descargas válidas desde OTT en ambas rutas.
3. El primer host terminó por plazo; el segundo terminó tras aparecer un marcador de parada externo a los comandos de esta intervención, con mtime 19:22:04. Se respetó el marcador y no se reabrió. Sin una entrega efectiva del fragmento no procede tomar tres ventanas como prueba de SCOT. No se cambió MediaSession ni otro ajuste del reproductor.
4. Reversión: se salió de VodPlayActivity; la opción disponible de la entrada temporal es «Ocultar» (no Eliminar); se ocultó exclusivamente la entrada propia y se comprobó su desaparición de la vista. Se eliminó la fuente OTV exacta y se comprobó que la lista de fuentes de usuario volvió a estar vacía. Se regresó a emisión en directo con la selección que figuraba al abrir el menú inicialmente; no se conoce un identificador verificable del canal previo, así que no se afirma identidad exacta. Se verificaron PlayerActivity, 55 presentaciones nuevas en el contraste de dos lecturas y captura original activa. Puerto temporal cerrado, cero listeners. La entrada directa está oculta, no se acredita su borrado del almacenamiento interno. No se eliminaron otros elementos.

Referencias oficiales: https://faq.ott-nav.com/features/media-library ; https://faq.ott-nav.com/formats/otv ; https://faq.ott-nav.com/connection/ip-blocked ; https://faq.ott-nav.com/playback/codecs . La opción de enlace temporal se comprobó físicamente en OTT 1.7.6.1.

## Resultado físico antes y después

| Métrica | Antes 19:11–19:12 | Después 19:26 |
|---|---|---|
| MediaSession OTT | active=false, speed=0, actions=0 | active=true, speed=1, actions=5, sin custom actions |
| ARA | session=false, playing=false | session=true, playing=true, buffering=false |
| Reserva | desconocida | position=11, bufferedPosition=5281; publicación vencida 13.164 ms y después 44.169 ms; reserva válida N/D |
| HDMI | 3840×2160, 50 Hz | 3840×2160, 50 Hz; modo 59,94 reportado en VOD intermedio no comparable |
| SCOT | state=2, 30,2–37,1 FPS, P95 6,663–10,197 ms | state=2, 25–26,1 FPS, P95 9,259–15,697 ms en tres registros |
| API | HTTP 200, hold_native | HTTP 200, hold_native, protect=true |
| RAM / térmica | 592–595 MiB, 0 | 541–553 MiB, 0 |
| GRAIN-X | salud pública 12 perfiles | CONFIG_RECEIVED 12 perfiles a 19:26:50 y 19:26:55, applied=false |
| AURE | heartbeat 114–131 ms | heartbeat 117–119 ms; no recibo completo |

La reanudación normal de la emisión produjo recuperación observada de MediaSession, no una garantía de que se mantenga activa ni una corrección de su opción de configuración. No se ha demostrado causa de la inactividad previa. El buffer no se refrescó: no inventar un valor de 5270 ms a partir de posiciones antiguas. No se ejercieron transport controls porque no son filtros; no hay acciones personalizadas. No se acredita una medida de freeze/replay comparativa ni unión óptica con el fragmento propio.

## Matriz de las 13 señales (no lectura simultánea íntegra del OSD)

| ID | Señal | Estado y motivo |
|---|---|---|
| 1 | API | PASS de comunicación: HTTP 200 en lectura final |
| 2 | ACK | NO_VERIFICADO: secuencias del observer, sin recibo anterior completo |
| 3 | OTT | PASS de observación del estado playing en MediaSession activa tras retorno; fuente/epoch integral pendiente |
| 4 | Búfer | NO_VERIFICADO: publicación/callback vencidos |
| 5 | Protección | FAIL para habilitación de opcionales: protect=true, resguardo correcto |
| 6 | HDMI | NO_VERIFICADO integral: físico 4K/50 y frecuencia ARA coinciden, sin recibo de ancho/alto/seq |
| 7 | SCOT | NO_VERIFICADO: estados 2 y P95 válidos en logs, sin edad, contenido propio, reloj ni identidad correlacionados |
| 8 | OTTShim API | NO_VERIFICADO integral: hold_native recibido, no lectura contemporánea del proveedor firmado |
| 9 | Cadencia | NO_VERIFICADO: presentación nativa reanudada, sin recibo de efecto |
| 10 | Crystal/MPEG | NO_VERIFICADO: sin actuador OTT acreditado |
| 11 | AISR | NO_VERIFICADO: sin raster reconstruido |
| 12 | GRAIN-X API | PASS de recepción fresca: 12 perfiles recibidos en ventana final; no prueba de efecto |
| 13 | GRAIN-X video | NO_VERIFICADO: applied=false |

No calcular un nuevo porcentaje OSD de estas pruebas parciales. La [matriz de 60 celdas](LAB-Celdas-Trazabilidad.json) permanece intacta; 0 PASS físico, 60 NOT_VERIFIED, 0 NO_APLICA sin fuente acreditada. P4/4K continúa como candidato de planificación, no celda aplicada.

## Corte exacto y reanudación

- Observación: se recuperó MediaSession mediante retorno normal a directo; falta publicación de buffer vigente y unión captura/fuente/token/epoch. Para control propio, ambas entradas UI existen, pero no se acreditó una transferencia HTTP de vídeo. El host se detuvo y se respetó. El próximo ensayo requiere host privado autorizado disponible durante el piloto, confirmar una respuesta válida de OTT (no solo shell), y luego tres ventanas de 10 s con contenido/edad/identidad/reloj y negativo. No cambiar proxy/firewall ni proveedor para forzar acceso.
- Actuación: OTT interno admite codecs y opciones nativas documentadas, no expone en estas pruebas un punto de inserción de efectos arbitrarios ni recibos de frame/GPU/PTS. AAR propio ya existe, no está incorporado al anfitrión; OMEGA externo no cumple. Una interfaz oficialmente soportada postdecoder con acceso a mismo flujo y recibos de raster/PTS es condición pendiente. No acceder a superficies protegidas ni usar capturas de composición para fingir reinserción.
- VPS: obtener recibo AURE de la instalación autenticada, manifiesto y comprobación funcional. No usar tokens extraídos de APK o cuentas ni considerar el job skip como deploy. No promover nada de este ciclo.
- APK: 694/695 disponibles y firmadas, 692 instalada; no reinstalar mientras no haya prueba de recuperación y piloto autorizado. No se realizó instalación, nueva firma, OTA, A/B, ensayo 7200 s ni 20 zaps.
- Preservación: stop marker intacto, host apagado, lista de proveedores sin cambios, OTT directo y 692 exacta. La operación de prueba sí interrumpió temporalmente el directo; se reanudó después, no afirmar ausencia de interrupción durante el mantenimiento. Ningún runtime, umbral, master, Canary, LAB ni GRAIN-X modificado.

[Diagrama de retorno del ciclo 03](ape-flujo-ciclo-03.mmd). Los recibos y capturas de menús se conservan localmente; no se publican rutas privadas, direcciones, píxeles ni credenciales.
