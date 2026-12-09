# APE — SOP de operación, desarrollo, pruebas y despliegue

**Edición:** 1.0 · 2026-12-08 · America/Bogota
**Vigencia:** aplicar a cada nueva intervención del proyecto.
**Memoria obligatoria:** [SSOT.md](SSOT.md). Entrada: [README.md](README.md).

## 0. Qué constituye una tarea resuelta

El VPS decide; API/JSON transporta; APE UNIFIED ejecuta localmente; OTT Navigator mantiene la reproducción; SCOT y métricas de presentación verifican la salida. La meta es 13/13 señales funcionales simultáneas, calidad Crystal UHD propia de APE y continuidad sin cortes, freezes ni replay adicionales. Un commit, HTTP 200, AAR compilado, una foto del OSD o un shader en otra sesión no son solución final. No detener un ensayo en fallo sin registrar causa y aplicar la corrección segura que resulte viable; tampoco forzar un resultado ni prometer continuidad absoluta frente a factores externos.

## 1. Reentrada obligatoria: no repetir ni olvidar trabajo

1. Leer README, SSOT y este SOP. Revisar instrucciones más recientes del operador, alcance exacto y restricciones. Identificar pendientes y no volver a implementar componentes ya existentes.
2. Confirmar repositorio hefarica/APE-ARA-Crystal-UHD, rama main y HEAD remoto. Comprobar working tree; nunca sobreescribir trabajo local no relacionado. Conservar el baseline y los recibos.
3. Consultar histórico y ramas por REA antes de crear código. Source-lock fija el repo histórico de ARA; no desplegar allí por equivocación. Revisar fuente privada exacta de la APK que realmente está instalada, no reconstruir desde un branch incompatible. Los archivos originales del maestro, Canary, LAB, GRAIN-X y 12 perfiles son inmutables salvo orden explícita y versión aditiva.
4. Verificar alcance por dispositivo: únicamente el Xiaomi identificado, nunca el televisor principal ni otro stick. No utilizar ADB como mecanismo operativo continuo. No tocar proveedor, credenciales, permisos, app OTT, TV, ni redes ajenas fuera de la tarea autorizada. Leer sin escribir si la instrucción es auditoría.
5. Si hay cambio, preparar rama/copia aislada y plan de reversión; registrar hipótesis, evidencia, criterio de éxito y bloqueos. No pedir repetidamente datos ya registrados. No depender de que el operador contacte al fabricante o consiga código fuente.

Comprobación reproducible desde la raíz:

    git status --short
    git remote -v
    git rev-parse HEAD
    git ls-remote origin refs/heads/main
    git ls-tree -r --name-only HEAD
    python tools/audit/verify-all.py

Si el clone es shallow y falta el baseline del auditor, obtener únicamente el commit histórico ffff605d0e5b38939889d690de21d5495c0cfc3c autorizado. Usar el auditor oficial porque dispone los tests legacy con su maestro; no mover ni editar un test para esconder un error de ruta. Si la prueba tiene skips, informar el número y motivo; módulos con validaciones propias pueden no contar en unittest. No declarar cobertura semántica total por enumerar todos los blobs.

## 2. P0: asegurar observación de imagen y reproducción

### 2.1 Línea base física

Antes de intervenir, registrar fecha/hora, modelo, Android/API, build/firmware, versión de OTT y APE, hash firmado, actividad actual, modo HDMI, RAM, thermal, CPU si disponible, estado red/API, OSD completo y perfil si acreditado. Identificar fuente/epoch sin divulgar URL ni nombre privado del canal. Capturar exclusivamente datos requeridos y consentidos; evitar persistir imágenes fuera de pruebas autorizadas.

Consultas de laboratorio por ADB en el Xiaomi confirmado (sin efecto sobre reproducción):

    adb devices -l
    adb -s <xiaomi> shell getprop ro.product.model
    adb -s <xiaomi> shell dumpsys activity activities
    adb -s <xiaomi> shell dumpsys media_projection
    adb -s <xiaomi> shell dumpsys media_session
    adb -s <xiaomi> shell dumpsys SurfaceFlinger --list
    adb -s <xiaomi> logcat -d -s ARA-OTT:I APE-SCOT:I APE-LiveOSD:I APE-GRAIN:I APE-AURE-LIVE:I

Filtrar campos antes de guardar o mostrar: solo estado, FPS, tiempos, métricas numéricas, hash público, versión y errores redactados. No copiar logs completos con rutas media, credenciales, datos de cuentas o títulos sensibles. SurfaceFlinger --latency sobre la capa única y confirmada de vídeo es diagnóstico, no hook disponible automáticamente en producción. Tomar ventanas sucesivas no solapadas, descartar timestamps inválidos y duplicados de la misma medición, incluir intervalos entre ventanas; confirmar que hay nuevos timestamps, misma capa y actividad. No usar timestamps antiguos como frames actuales.

### 2.2 SCOT: adquisición útil primero

- Confirmar un único propietario de captura y vínculo firmado entre LiveOSD y ARA. Preferir la ruta legacy firmada activa mientras el proveedor integrado esté sin autorización. No duplicar MediaProjection. En 692, restaurar compatibilidad SCOT anterior si la captura autorizada pertenece al paquete legacy y la aplicación está leyendo el integrado; comprobar la interfaz, no escribir flags privados a ciegas.
- Usar consentimiento normal de Android; el usuario concede MediaProjection en el diálogo del sistema. No automatizar la aceptación de un nuevo permiso amplio, persistir un token de consentimiento, usar bypass ni acceder a superficies protegidas. SCOT actual: captura 320x180 y métricas de rejilla 120x64 (ver código), procesa localmente y transmite solo cifras; no graba contenido ni sube imágenes.
- Validar primero una fuente propia clara/controlada, luego un canal autorizado. Mantener OTT en primer plano y distinguir vídeo de menú, OSD, animaciones estáticas o contenido protegido; comprobar que la muestra representa contenido de vídeo, no solo composición de UI. No asumir DRM por pantalla negra: puede ser limitación de composición o estado. No eludir si no está disponible.
- Medir state, edad, frames, FPS de captura, P95 de análisis, media/desviación luma, porcentaje oscuro/brillante, bordes y movimiento. state=2 con edad <=500 ms es criterio OSD; además validar presupuesto <=30 ms y coherencia con misma sesión. state 5 es dark/unavailable, state 3 degradado; no aprobar por recibir 50 FPS de imágenes negras. No igualar FPS de captura con FPS de fuente.
- Si la captura es inválida: verificar permiso, propietario, foreground, gate, proveedor firmado y entrega de métricas. Probar material claro propio para aislar. Medir coste; ante muestras inútiles persistentes o memoria/presentación comprometida, reducir trabajo de observación compatible con política o detener la captura por su mecanismo legítimo cuando sea necesario, dejando constancia. El backoff 1000->2000 ms actual reduce consultas de ARA, no necesariamente adquisición física de SCOT. No incrementar carga ni continuar a filtros si no se puede observar. Devolver N/D y causa, no falsear datos.
- Aceptar P0-CAP solamente con evidencia óptica útil en la ruta que se quiere certificar. Si el sistema no tiene interfaz autorizada para esos fotogramas, mantener reproducción nativa y seguir evaluando rutas soportadas; no sustituir OTT automáticamente.

### 2.3 MediaSession y HUD: sincronización, no actuación inventada

Comprobar que el token pertenece exactamente al paquete OTT y a la reproducción actual, callbacks registrados, generación, timestamp original, tiempo de recepción, estado y metadata. Volver a enlazar tras invalidación de sesión, reinicio o cambio de token. Rechazar callback de generación vieja. Leer solo acciones publicadas; actions=0 o custom actions vacías no autoriza enviar comandos supuestos. No confundir actividad PlayerActivity con estado playing verificado. No extrapolar el buffer al momento de consultar: la publicación debe tener <=2000 ms de edad y recepción <=2000 ms, posición válida y delta bufferedPosition-position medible; buffer >=3000 ms en OSD. Probar mediante eventos normales permitidos; no mantener un polling de segundos como si publicara nuevas mediciones. Si MediaSession no publica dato, emplear únicamente un adaptador soportado con medición nueva; mantener desconocido si falta. La etiqueta de HUD (altura/FPS/bitrate) puede orientar una previsualización del plan, no convertirla en geometría del decoder ni certificación de FPS o buffer. HUD fresco <=3000 ms incluido sample_age, fuente progresiva y epoch correctos.

## 3. P0: continuidad en vivo y antirrepetición

- Recoger baseline sin filtros antes de cualquier candidato; medir bitrate/throughput, ventana live, reserva real, RAM, thermal, PTS, presentación, drops, rebuffer, freeze y latencia. Un contador de frame puede avanzar aunque el contenido se repita. Un intervalo de refresh no es latencia del directo.
- No tocar señal del proveedor; mantener variante nativa elegible, hardware decoder compatible, relación de aspecto y FPS. No usar transcodificación, reconexiones innecesarias, paralelismo de proveedor, buffer largo indiscriminado o prefetch agresivo para ocultar fallos. El buffer es un amortiguador de continuidad, no una grabación a reproducir de nuevo.
- Governor/continuity: limitar memoria y trabajos opcionales, predecir caída de buffer y actuar localmente a tiempo, aplicar histéresis; no desactivar protect para elevar OSD. Resolver bloqueo desde la razón efectiva: datos vencidos, perfil no asignado, origen desconocido, falta de decoder/actuador, RAM, thermal, red. Respetar autorización, rate limit y backoff. No insistir ante 401/403/407, 404/410 o 429; utilizar fuente autorizada y no eludir controles.
- Live-edge: el adaptador que controla reproducción debe reportar identidad opaca de fuente y timeline, tiempos normalizados de segmento, ventana/borde frescos, target de latencia y checkpoint de presentación completada; HLS media/discontinuity sequence, TS/timestamped-live PTS desenvueltos en mismo epoch. No avanzar cursor por descarga, retry o manifiesto. Conservar high-water mark durante reconexiones; guardar checkpoint duradero local autorizado para rebind tras expiración/reinicio. El servidor ya asesora, pero el productor/ejecutor OTT sigue pendiente.
- Candidato duplicado: no volver a presentarlo; validar reelección hacia adelante. Solapamiento: suprimir solo presentación ya consumida, conservar dependencias de decoder. Salto de timeline o hueco: exigir nueva evidencia; no certificar continuidad. Si borde no avanza, diagnosticar origen/red, no repetir como si fuera directo. Si está detrás del target, evaluar recuperación segura hacia adelante; no forzar salto ni vaciar buffer. DVR desactivado en OTT es configuración preventiva, no prueba anti-replay de proveedor.
- Cualquier repetición, freeze o pérdida de continuidad adicional invalida el candidato; revertir solo procesamiento opcional a última configuración homologada y preservar sesión/imagen nativa. Si el origen falla, reportarlo por separado. No prometer simultáneamente latencia cero y continuidad absoluta.

## 4. Diseño del actuador visual y bucle API

Identificar por REA código propio, SDK, capacidades públicas MediaCodec/GPU/VPP, rutas compatibles de control del dispositivo y acciones realmente publicadas por OTT. La instalación de una APK normal no otorga privilegios sobre decoder/surface ajeno. ADB con permisos de shell puede observar estadísticas que una aplicación no puede leer. MediaProjection captura composición, no inyecta píxeles en OTT. No tocar APK de terceros, interceptar superficies privadas, usar APIs ocultas, forzar root/permissions, desproteger contenido ni afirmar que una captura se convierte por sí sola en imagen presentada. El SDK AAR y el renderer propio son recursos de desarrollo reutilizables, no el objetivo final ni dependencia de enviar un correo. OMEGA puede demostrar ejecución real en una fuente propia; nunca marcar ejecución OTT con ese resultado.

Diseñar/usar actuador **solo** si hay una interfaz compatible, local y autorizada, con control de parámetros y lectura de estado. Enumerar capacidades y restricciones antes de pedir efecto. Validar con imagen propia clara, probar disponibilidad y coste sobre el dispositivo concreto, y activar en OTT solo cuando se demuestre la inserción efectiva compatible. Si no hay ruta visual autorizada, no declarar P1-ACT cerrado; mantener protección, documentar limitación y evaluar rutas soportadas alternativas sin sustituir OTT. No hacer cambios a ciegas en claves de Android o del televisor.

Contrato de ejecución objetivo (propuesta de implementación, no equivalencia de campos ya existentes):
- VPS calcula perfil/etapa/candidato y política con presupuesto, fallback y lease. APK valida identidad de instalación, session, epoch, seq/command_id, TTL, hash de política, origen, capacidad, permiso y riesgo local. Rechazar comandos vencidos, repetidos, otro canal/renderer, fixture ajeno, parámetros fuera de rango o fuente desconocida.
- ACK recibido indica recepción. ACK aplicado exige operación real, parámetros aplicados, raster interno y tipo de algoritmo, generación, contador de trabajo completado, timestamps y presentación, drops/underruns y medición óptica asociada. Separar las cuatro pruebas de ejecución (cadencia, Crystal/MPEG, AISR, GRAIN-X) y nunca reutilizar un recibo genérico para todas.
- Protección local inmediata con TTL/fallback; no esperar RTT remoto por fotograma. Medir tiempo de cálculo, ida/vuelta, cola y ejecución por separado. El objetivo de milisegundos no se satisface declarando arbitrariamente <10 ms ni usando scripts a través de ADB.
- Si expira el lease o cambia la generación, cancelar orden anterior, retirar solo efectos opcionales de manera segura, preservar reproducción y enviar rechazo con motivo. Desplegar cambios idempotentes y evitar doble listener o doble aplicación.
- Conectar los cuatro campos OttOsdStatusProvider a los productores de evidencia correlacionados y frescos una vez que existan. Probar positivo legítimo y negativos: no actuador, ACK observed, fuente desconocida, dato vencido, fixture, otra sesión, hash distinto, etapa parcial, fallo/rollback. No modificar LiveCapacity para alterar porcentaje.

## 5. REA visual, 12 perfiles y reconstrucción sintética

1. Consultar maestro, Canary histórico, manifest OMEGA, LAB v9.5.0 y runtime 9.5.1 del SSOT, hashes y variantes por perfil. Usar fuentes exactas. No reintroducir ruido sintético/skip de deblocking sin contrastar; no eliminar filtros previos ni duplicar GRAIN-X/Crystal.
2. Verificar decoded geometry, SAR, progresivo/interlazado, codec/perfil/bit-depth, color/HDR, FPS, bitrate, ruta, límites reales de GPU, memoria/thermal. Etiqueta HUD es condicional. Identificar clase GRAIN-X por evidencia, no por etiqueta de resolución.
3. Evaluar cadena original por etapas y sus normalizaciones. Aplicar reducción de grano y banding, restaurar detalle, preservar cromas y color, desentrelazar cuando corresponde, reconstruir sintéticamente según peldaño. Comparar el resultado al Canary y a la línea base. Las aproximaciones espaciales REA no son exactitud FFmpeg ni MEMC; el aprendizaje Neural offline no habilita AISR automáticamente.
4. Probar la mayor resolución sintética sostenible de la escalera 9.5.1, respetar fuente y aspecto, no bajar por debajo del origen, distinguir geometría activa, raster interno y HDMI. Si un candidato falla memoria, GPU, continuidad o calidad, registrar motivo y evaluar siguiente peldaño; no declarar activo hasta medir. 8K/6K/4K son objetivos condicionales, no garantías del Stick. Si ninguna opción sostenible existe, native fallback y trabajo pendiente, no escalado falso. Para fuente 8K no inventar upscale superior. No forzar 120 FPS/Hz; preservar cadencia real y probar interpolación solo cuando el modo y actuador compatibles permitan una mejora.
5. Preservar colores, HDR y calidad pura. Evitar sobreafilado/halos, blur temporal, fantasma, flicker, artefactos de movimiento y texto deformado. Eliminar ruido indeseado sin borrar detalle. Proteger contornos, piel, césped, líneas y marcador. No apilar dos motores sin probar si se potencian o degradan mutuamente.

## 6. Homologación: pruebas de laboratorio y en vivo

### Prueba A/B

A: reproducción nativa; B0: mismo mecanismo propio sin efecto, si aplica; B1: tratamiento candidato autorizado. Comparar exactamente el mismo fragmento, contenido, geometría, modo HDMI, rango dinámico, codec, condiciones de red y dispositivo. El fragmento sintético de referencia local de 1280x720/30 FPS, 22 s, 660 frames tiene SHA-256 b1e8cea5a00ed6354a6f6454ccb6fee1f9cc8e2e4fc038603182f849b0be4c8d según medición histórica; revalidar antes de reutilizar. No comparar un partido distinto con un fixture como si fuera A/B. Para autorización real OTT, probar en misma ruta con material propio o autorizado y un acto que se pueda medir; no capturar el contenido protegido. Una vista visual humana y métricas cuantitativas son complementarias, no prueba por sí solas del actuador.

| Evidencia requerida | Puerta |
|---|---|
| Origen | Resolución, SAR, FPS, codec, perfil y color verificados |
| Actuación | Sesión/epoch/seq/hash, etapas, valores, raster efectivo y GPU completada (no solo CPU submit) |
| Presentación | Conteos, PTS, intervalos P95/P99 y máximos, drops, judder, frames repetidos, audio/vídeo |
| Calidad | Ruido antes/después, detalle, contornos, overshoot, banding, blur, movimiento, color; sin regresión de texto/textura |
| Continuidad | Cero drops, freezes, underruns, cortes/replays adicionales; cobertura throughput >=1,3 |
| Release | 7200 s continuos, >=20 ciclos zap, objetivo post-zap <=10 s, misma sesión y comparación según Live Acceptance |

Aplicar también overshoot luma y croma <=2%, contorno RMS <=0,5 px, grano/flicker/croma sharpen añadidos=0 y tolerancia de múltiplo entero de frecuencia 0,02 Hz cuando corresponda. Prueba corta es piloto, no homologación de 2 h. Repeticiones normales del display por múltiplos de cadencia no equivalen a replay de segmentos. Mantener evidencia de causa y duración del fallo.

### Verificación OSD y observabilidad

Revisar las 13 condiciones del SSOT, no solo porcentaje. Obtener desglose contemporáneo del panel. Probar 3 arranques en frío como mínimo y zaps, además de las 20 transiciones de homologación: una ventana APE-OTT-Live-Linked por ciclo, detalle 10 s, banner 10 s, desaparición, sin ventanas huérfanas. Legacy listener conserva render cuando está configurado; integrado lo suprime, independiente de SCOT. Si aparecen dos, capturar PID/horas y corregir código de arbitraje, no deshabilitar autorizaciones de captura arbitrariamente. Cadencia nativa observada no permite poner cadence_execution_verified a true sin evidencia correspondiente.

## 7. Despliegue obligatorio y recuperación

### Repositorio

Trabajar sobre copia/branch controlado. No subir credenciales, material de firma, contenido, URLs privadas, APK privada, archivos generados ni backups. Asegurar que los cambios están en repo oficial, comparar hashes del maestro, Canary y fuentes preservadas; ejecutar suite completa y pruebas de cada módulo modificado, comprobar diff --check y archivos staged. Usar commits descriptivos y push fast-forward sin sobrescribir. Revisar workflows específicos y los artefactos generados; si falla CI, investigar y corregir el módulo/entorno, no suprimir pruebas. Registrar SHA exacto.

### VPS por CI/CD

API-release verifica y empaqueta; full audit y reconciliation construyen manifest y comparan hashes, pero un PASS no significa instalación. El job SSH requiere configuración autorizada (no exponer secretos ni elevar alcance); cuando omite reconcile, usar el reconciliador/timer autorizado de producción existente, no un despliegue manual que sustituya otros servicios. Verificar HEAD del VPS, content_id/hashes, servicios, HTTPS, prueba de respuesta nueva y AURE CONVERGED. Distinguir health ready y revisión realmente aplicada. No volver a instalar el servicio independiente o reemplazar JIT/PHP/GRAIN-X por error. El instalador de este repo es para despliegue separado; no confundirlo con actualización del VPS existente. Verificar artefacto incluye los módulos nuevos y contratos necesarios. Si no hay autorización, no realizar una mutación fuera del alcance y declarar bloqueado.

### APK mediante ADB (solo Xiaomi)

1. Validar que base y destino son únicos y correctos. Extraer hash de APK instalada, comparar package/versionCode, signer, min/target SDK, ABI, no-debug, permisos, UID, listeners y configuración. Usar fuente exacta de 692 y receta de integración; no reemplazar con 674/689/690 de firma o versión incompatibles.
2. Construir candidato nuevo superior al instalado y a versiones reservadas; no reutilizar 693 recuperación. Conservar copia y preparar recuperación compatible de versión superior, probar firma, tests y hash antes de instalar. Si recupera 690, puede reintroducir OSD doble; considerar recuperación funcional equivalente a última base homologada para cambios futuros.
3. AAR no se instala como APK. No publicar privado por repositorio público. Verificar firma (apksigner), package (aapt), testReleaseUnitTest y assembleRelease. Comparar inventario de permisos y recursos. No desinstalar, no borrar datos, no hacer downgrade forzado.
4. Actualizar mediante adb -s <xiaomi> install -r <candidato-firmado>. Solo si autorizado, paquete correcto y gates previos aprobados. Verificar Success, versión, SHA-256 del base.apk instalado, UID y autorizaciones preservadas; reanudar servicio AURE por vía normal si se detuvo. No conceder nuevos permisos sin acción autorizada del usuario.
5. Registrar candidato local exacto en política/recibo AURE si corresponde, reconocimiento NOOP_LOCAL_ADB sin habilitar entrega OTA de binario privado ni degradar a stable. Verificar no multiplicar OSD, SCOT y sesiones.
6. Prueba física: arranque frío, primer canal, zaps, captura útil, telemetría, continuidad y óptica. Restituir OTT al estado autorizado; no dejar pantallas de prueba sin motivo. No desplegar nueva APK solo por documentación.

Si algo falla: detener efectos opcionales, preservar reproducción y señal, conservar evidencias, aislar causa, revertir solo cambio propio compatible, ejecutar regresión, volver a verificar. No apagar toda la protección ni degradar el origen. Si no puede completarse homologación, registrar fallo y dependencia específica, no confundir una solución parcial con 100%.

## 8. Rutina de cierre y memoria persistente

Completar un registro en SSOT después de cada intervención. README se modifica si cambian arquitectura, punto de entrada o instrucciones; SOP si cambia el procedimiento/gate. Referenciar evidencia original en vez de duplicar archivos de código o reescribir JSON. Añadir recibos pequeños y sin datos sensibles cuando haya cambios funcionales.

Plantilla de registro:

    Fecha/hora Bogotá:
    Objetivo y alcance:
    Commit inicial / final:
    Fuente canónica y hashes relevantes:
    Cambios y decisión adoptada:
    Pruebas ejecutadas / omitidas / fallidas:
    CI runs y resultado:
    VPS revisión observada / hash / salud:
    APK paquete / versión / signer / hash:
    OSD 13 señales con evidencia actual:
    Fuente/epoch, raster real y HDMI:
    Baseline y candidato: FPS, P95/P99, drops, buffer, freeze, replay:
    Evidencia óptica y alcance:
    Fallback o recuperación:
    Qué queda pendiente, causa y siguiente acción concreta:
    Resultado: VERIFICADO / PARCIAL / BLOQUEADO / NO VERIFICADO

Una intervención no debe repetir diagnósticos sin producir evidencia nueva o una corrección concreta. Cuando el acceso legítimo no permite el siguiente paso, informar qué se probó y la limitación técnica precisa. No inventar números, logs ni accesos. El objetivo 13/13 sigue abierto mientras falten evidencias de actuación y continuidad conjunta.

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
