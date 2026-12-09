# APE — Directiva única de fuentes, filtros y evidencia

**Estado:** doctrina de ingeniería. Esta directiva integra el mapa de repos por dominio, la asignación de agentes, los límites, las licencias y el orden de ejecución en **un solo documento normativo**. No sustituye `AGENTS.md` (prohibición de listas y contrato de la maestra): lo complementa para todo lo que implique leer, portar o medir filtros, códecs, manifiestos y VPP.

**Versión:** v1.3 — 2026-12-09. Changelog en §10. La v1.1 añade el protocolo recursivo sin bloqueo (§16) y la puerta óptica como condición de cierre; la v1.2 corrige D2 con la semántica de `video-filter` (A1); la v1.3 cierra D2 con el parser de OTT (A5) y anota D3 medido.

## 0. Propósito y dos preguntas abiertas

Objetivo: pasar de “se ve mejor” a **capacidad demostrada** con evidencia reproducible. La primera fase responde, por código y sin la TV, dos preguntas:

1. **¿OTT ejecuta `vlcopt.video-filter`?** **Respondida (v1.3, A1+A5):** la cadena es libavfilter; OTT 1.7.6.1 la descarta en el parser (opción c). No se emite. Ver §16.2 D2.
2. **¿El pipeline de OTT tolera la excepción?** Si el filtro no existe, ¿falla la reproducción, se ignora la etiqueta o se degrada?

Ninguna de las dos se responde por fe: se responde leyendo el parser del reproductor y el de los repos de referencia.

## 1. Reglas de oro (no negociables)

- **Nada se clona dentro del repo de producción.** Espacio aparte (`work/sources/<dominio>/`), commit fijado (SHA), licencia identificada y nota de origen antes de copiar una línea.
- **No se instala nada en el device, no se usa root, LSPosed, Magisk ni frida sobre producción** sin autorización explícita y reversible. La instrumentación en caliente es laboratorio, no doctrina.
- **No se toca OTT ni su cuenta.** La reproducción sigue siendo nativa; APE no proxya ni recodifica el flujo del proveedor.
- **Los filtros solo se declaran aplicados cuando hay fotograma medido en la ruta propia** (OMEGA/Media3). Sobre OTT no se filtran píxeles: a lo sumo se elige variante/perfil y se entrega.
- **Fail-closed y N/D:** sin medición no hay verde; sin recibo no hay afirmación.
- **Licencias primero:** ver §6. Sin licencia clara, el código no entra; se cita y se reimplementa.

## 2. Mapa de dominios: qué extraer y qué ignorar

| # | Dominio | Repos | Extraer | Ignorar |
|---|---|---|---|---|
| 1 | Núcleo propio | `hefarica/APE-ARA-Crystal-UHD`, `hefarica/IPTV_Navigator_PRO_v5.4_MAX_AGGRESSION`, `ottnav/ottnav.github.io` | SSOT/SOP/normativa, generador de catálogo, workflows, FAQ de OTT (formato OTC, M3U, precedencia de UA, backup). Del tercero, **solo documentación**: es la fuente autorizada del contrato del cliente | Código que no exista; copias de listas; credenciales |
| 2 | Vídeo/color/escalado | FFmpeg, libplacebo, zimg, mpv, VLC, libass | Semántica exacta de `nlmeans`, `hqdn3d`, `atadenoise`, `bwdif`, `unsharp`, `cas`, `zscale`, `minterpolate`, `tonemap`, `gradfun`; kernels y orden de etapas GPU; parser de `--video-filter` de VLC y de `:option`; subtítulos y escalado | El CLI completo como runtime; el motor entero de VLC/mpv |
| 3 | Reconstrucción/movimiento | FSR, NIS, Anime4K, ArtCNN, Real-ESRGAN, realsr-ncnn-vulkan, rife-ncnn-vulkan, RIFE, ncnn, VapourSynth (+znedi3, Mvtools) | EASU/RCAS, NIS; shaders GLSL con presets por coste; contrato de superresolución (escala, outscale, tiles, pesos); inferencia ARM/GPU; banco de pruebas de filtros | Binarios, modelos pesados, runtimes completos |
| 4 | Medición | VMAF, ssimulacra2, butteraugli, psy-ex/metrics, ffmpeg-quality-metrics, MediaInfo, Av1an | VMAF/NEG, alineación temporal; métricas perceptuales; PSNR/SSIM tabular; raster/SAR/perfil/PTS; segmentación de escenas | Servicios externos, firmas de pago |
| 5 | Streaming/manifiestos | mp4ff, shaka-packager, hls.js, shaka-player, m3u8-parser, grafov/m3u8, yt-dlp | fMP4/CMAF, init segments, `EXT-X-MAP`; conformidad LL-HLS; parser tolerante y tests negativos; sondeo de orígenes | Reproductores completos; DRM propietario |
| 6 | EPG/catálogo | XMLTV, iptv-org/epg, iptv-org/iptv, Threadfin, xTeVe, ErsatzTV, tunarr | DTD y reglas `epg_id`/`epg_shift`/`xmltv_ns`; pipeline por región; catálogo de volumen para pruebas; mapeo EPG-canal; parrilla FAST | `xTeVe` para código nuevo (usar Threadfin); catálogos con derechos |
| 7 | Android reproducción | androidx/media, AOSP frameworks_base, graphics-samples, scrcpy, perfetto | `setVideoEffects`, `GlEffect`, `GlShaderProgram`, `LoadControl`, HDR; overlays/SurfaceControl; EGL/SurfaceTexture/timing; MediaProjection y latencia; trazas de relojes reales | El sistema operativo; parches de plataforma |
| 8 | Amlogic/VPP | CoreELEC common_drivers, linux-amlogic, libamcodec, akbuilder, AmlogicKitchen, device_amlogic_k200 | `amvecm`/`ppmgr`, nodos PQ, escalado; nombres y semántica del kernel vendor; `PPSCALER_PATH`; permisos de `init.amlogic.rc`; empaquetado de firmware | Blobs de firmware; imágenes completas |
| 9 | REA de APK | jadx, apktool, androguard, dex2jar, MobSF, ghidra, frida, LSPosed, Magisk | Decompilado y llamadores; manifest/smali; análisis programático; triage de superficie; nativo si aparece `.so`; instrumentación de laboratorio | Instalar Magisk/LSPosed en producción; parchear el APK de OTT |
| 10 | Automatización | uiautomator2, adbutils, appium, stf | Árbol de accesibilidad, pulsaciones y esperas; cliente ADB con estado; suites; multidispositivo | `input tap` a ciegas; automatización sin fixtures |
| 11 | Base | digital_video_introduction, ffmpeg-libav-tutorial | Muestreo/color/compresión; modelo de pipeline | — |
| 12 | Orquestación | autogen, crewAI, LangGraph, MCP servers | Grafo con estado y puertas (LangGraph encaja con el bucle de gates); MCP de filesystem/git/shell | Frameworks que sustituyan la doctrina APE |

## 3. Asignación: un agente, un dominio, un límite

| Agente | Dominios | Límite escrito |
|---|---|---|
| A1 Contratos | 1, 5 | No escribe código de imagen; decide sintaxis y semántica con citas |
| A2 Filtros CPU | 2, 3 | Solo traduce a GLSL/Media3; no toca red ni producción |
| A3 GPU/Media3 | 3, 7 | Solo laboratorio; no publica APK ni declara aplicación |
| A4 VPP/Amlogic | 8 | Solo lectura hasta que pase G4a |
| A5 REA | 9 | Solo análisis; sin instalar, sin parchear OTT |
| A6 Automatización | 10 | Solo fixtures, logs y observación |
| A7 Medición | 4 | Solo informa; no aprueba |
| A8 EPG/Streaming | 5, 6 | No toca producción |

Si un agente necesita dos dominios para una misma tarea, la tarea está mal partida: se divide con una dependencia explícita.

## 4. Orden de ejecución (primera fase: bloques 2 y 9)

**No requiere la TV.** Se ejecuta en espacio aparte, con commits fijados y sin tocar producción.

1. **A1 · preguntas de sintaxis (bloque 2):**
   - Leer el parser de `--video-filter` de VLC (`modules/video_filter/`, `src/libvlc-module.c`) y el puente `vlcopt`/`:option`.
   - Leer el parser de grafos de FFmpeg (`libavfilter/avfilter.c`, `graphparser.c`) y la tabla de filtros.
   - Entregable: decisión por código de si `nlmeans=...`, `hqdn3d=...`, `bwdif=...` son aceptados como cadena de filtros VLC, como grafo libavfilter o como etiqueta opaca; con archivo:línea.
2. **A5 · parser real de OTT (bloque 9):**
   - Decompilar **OTT 1.7.6.1** (jadx/REA) y localizar `#EXTVLCOPT`/`vlcopt` y el pipeline de reproducción.
   - Confirmar si OTT ejecuta VLC/libVLC o ExoPlayer/Media3; si ignora la etiqueta, si la mapea a `MediaItem`/`setVideoEffects`, y qué excepción tolera (catch, fallback, crash).
   - Entregable: árbol de decisión con evidencia y límites; sin instalar nada en el device.
3. **A2 · portabilidad (bloque 3), solo si 1 y 2 habilitan filtro real:** mapear el dialecto a GLSL/Media3 con kernels de libplacebo/FSR y coste medido.
4. **A7 · medición (bloque 4):** banco VMAF/ssimulacra2/butteraugli, MediaInfo, clips segmentados; umbrales de las puertas (overshoot ≤2%, RMS ≤0,5 px).
5. **A3/A4** entran después con G4a y autorización; **A8** en paralelo solo para contratos y fixtures.

## 5. Entregables y puertas

- Cada agente entrega **nota de evidencia** (archivo:línea o hash) + decisión + límites; no prosa sin fuente.
- Puerta de sintaxis: A1 + A5 coinciden por código; si no, `N/D` y no se declara filtro.
- Puerta de aplicación: fotograma medido en la ruta propia con recibo (PTS, búfer, presentación); OTT nunca se declara filtrado.
- Puerta de regresión: cero pérdidas atribuibles al LAB; sin medición no hay promoción.
- Todo lo admitido se versiona como nota en `docs/` y, si es código, con licencia y origen.

## 6. Licencias (revisar antes de copiar)

- **Permisivas (MIT/BSD/Apache):** FSR, NIS, Anime4K, ArtCNN, Real-ESRGAN, ncnn, shaka, Media3, jadx, apktool, uiautomator2. Copiar con aviso.
- **Copyleft:** FFmpeg (LGPL; GPL si se compila con partes GPL), VLC (GPLv2+), mpv (GPLv2+), Magisk, LSPosed. Si se distribuye APK cerrada, FFmpeg debe ir en LGPL y sin `--enable-gpl`.
- **GLSL:** la licencia es la del repo/shaders concreto; no se asume por el proyecto.
- **Regla:** nada entra al árbol de producción sin licencia identificada, commit fijado y nota de origen.

## 7. Lo que no se clona

Forks abandonados de `tv_grab_*`; firmware con blobs (gigas sin código legible); `xTeVe` para código nuevo; cualquier “IPTV player” genérico; listas o catálogos con derechos; APKs o binarios de terceros sin licencia.

## 8. Relación con la médula espinal APE

- Los resultados de esta directiva alimentan el **LAB/maestro** y el **cerebro** (`quality_brain`): perfil, variante, búfer y fallback se deciden con el libro, no con intuición.
- El cerebro **no modifica módulos**: solo publica settings/advice; esta directiva tampoco autoriza a tocar `resolve.php`, `ape-pulse`, `ape-jit` ni la cuenta de OTT.
- La única vía de aplicación en OTT es la que OTT mismo exponga y se demuestre por código; si no, se entrega nativo y se declara `filters: not_applied`.

## 9. Cómo se admite un repo (checklist)

1. Dominio y pregunta que responde.
2. Commit fijado (SHA) y licencia.
3. Qué se extrae y qué se ignora (tabla §2).
4. Agente y límite (§3).
5. Evidencia mínima y entregable.
6. Espacio de trabajo fuera del repo de producción.
7. Nota de origen si se copia código; si no, solo cita.

## 10. Versión y changelog

| Versión | Fecha | Cambio |
|---|---|---|
| v1.0 | 2026-12-09 | Mapa de 15 bloques, asignación A1–A8, licencias, prohibiciones y orden inicial (bloques 2 y 9). |
| **v1.1** | **2026-12-09** | Añade §16 (protocolo recursivo sin bloqueo), topes de recursión por agente, certificación de la puerta óptica por A7, arranque de A5/A1 en paralelo y G4d en `GATES.md`. |
| **v1.2** | **2026-12-09** | §16.2 D2 corregida con A1/t8: las cadenas `=` son grafo libavfilter (no VLC), VLC 3.0.21 solo acepta `video-filter` global y la opción por ítem se ignora en silencio; el motor de OTT (A5/t7) decide si la ruta de etiqueta está viva. |
| **v1.3** | **2026-12-09** | A5/t7 cierra D2: OTT 1.7.6.1 ignora `#EXTVLCOPT:video-filter` en el parser (opción c); la ruta de etiqueta muere y no se emite. D3 medido: `catch` envuelve la llamada al resolver y degrada (5xx); un `Error` escapa a la red global; confirmación runtime en deuda. |

## §16 — Protocolo recursivo sin bloqueo

> Numeración reservada: §11–§15 quedan para anexos posteriores. §16 es el bloque aprobado en v1.1.

### 16.1 Ley de no-bloqueo

El bucle no se detiene: **se sustituye**. "No se puede" no es un estado válido. Un parte de bloqueo solo se acepta si trae al menos dos rutas alternativas ya probadas o encoladas con su sonda escrita.

Cuatro movimientos, en orden, antes de diferir:

1. **Reformular**: cambiar el ángulo de la misma hipótesis.
2. **Sustituir**: bajar un peldaño de la escalera del dominio.
3. **Simular**: reproducir el fenómeno fuera del dispositivo para aislar la variable.
4. **Diferir con deuda**: registrar qué falta, quién lo desbloquea y qué se mide al volver.

Diferir no cierra el nodo. Lo deja abierto con deuda y fecha.

### 16.2 Escalera de sustitución

Cada dominio tiene su escalera escrita. Se baja de una en una, sin saltos.

**D2 · Ejecución de filtros**

> Evidencia medida (A1/t8, sonda `probe_a1_video_filter.py`, PASS 30/30 + 8/8):
> las cadenas `nlmeans=…`, `hqdn3d=…`, `bwdif=…` son **grafo libavfilter** (FFmpeg), no cadena
> VLC. VLC 3.0.21 solo conoce la opción **`video-filter`** (`avfilter` no existe; `postproc`
> es un módulo, no una opción) y **ignora en silencio** `:video-filter=`/`#EXTVLCOPT` por
> ítem (tipo `MODULE_LIST` + `b_safe=false`): solo la opción **global** (CLI/args libVLC/vlcrc)
> llega al vout. Dialectos distintos: FFmpeg `filtro=opt=val:filtro2`; VLC `filtro{opt=val}:filtro2`.
> Un nombre desconocido en VLC solo registra `Failed to add filter` y **no** tumba el zap.
>
> Evidencia medida (A5/t7, APK 1.7.6.1, estática): OTT **descarta la directiva en el parser** —
> lista blanca de 4 claves (`http-origin`, `http-referrer`, `http-user-agent`, `sub-file`);
> el literal `video-filter` no existe en las 2.289 entradas del APK ni en los 4 DEX; libVLC
> solo recibe UA y network-caching que OTT construye; Media3 ausente (ExoPlayer2 sin filtros);
> `#KODIPROP` es otra lista cerrada. **La etiqueta es correo muerto: no se emite.**

| Peldaño | Sonda | Si falla |
|---|---|---|
| 1. ¿Qué motor usa OTT y qué hace con la etiqueta? | **MEDIDO (A5/t7)**: OTT 1.7.6.1 descarta `#EXTVLCOPT:video-filter` en el parser (opción c); ni libVLC ni Media3/ExoPlayer lo reciben | Ruta muerta: no emitir `video-filter`; pasar a 7 (VPP) o a reproductor propio en ruta OMEGA |
| 2. ¿La opción llega al vout? | Solo si un motor libVLC la honrara (hoy refutado para OTT). VLC 3.0.21: por ítem **no**; solo global (args libVLC/vlcrc) | Bajar |
| 3. ¿La cadena es del dialecto del motor? | A1: `=` ⇒ libavfilter; VLC exige `nombre{opt=val}`. Solo aplica si el motor es libVLC (OTT no) | Bajar |
| 4. ¿La cadena se reduce a lo que el build sí tiene? | recortar módulo a módulo; VLC no tiene `nlmeans`/`bwdif`; `postproc` es GPL (`libpostproc`). Solo si 2–3 aplican | Bajar |
| 5. Reproductor propio (solo ruta OMEGA; no sustituye a OTT) | Media3 + `setVideoEffects` con el mismo efecto | Bajar |
| 6. Overlay + shader (solo ruta propia; **prohibido** filtrar píxeles de OTT sin poseer el surface) | MediaProjection + `setTrustedOverlay` | Bajar |
| 7. Nativo + VPP | `hold_native` con la cadena en el maestro; fase 2, `APE_BRAIN_VPP_WRITE` default 0 | Fin: deuda declarada |

**Regla de dialecto:** nunca emitir `filtro=opt=val` esperando VLC ni `filtro{opt=val}` esperando
FFmpeg; son gramáticas distintas. Un peldaño no se declara aplicado sin puerta óptica (§16.5).

**Regla de médula:** ningún resolver, lista o módulo emite `#EXTVLCOPT:video-filter` para OTT;
es correo muerto. El LAB v9.5.0 (`lab/LAB_Maestro_APE_ARA_Crystal_UHD_v9.5.0_OMEGA_CRYSTAL_UPSCALE.json`)
guarda cadenas `vlcopt.video-filter` como plantilla de referencia de dialecto, no como entrega;
el maestro 9.4.2 no las incluye.

**D3 · Semántica de fallo del bus**

| Peldaño | Sonda |
|---|---|
| 1. Traza ascendente de `o53.e` | **MEDIDO (A5/t7)**: `Ldf;->invoke` envuelve la llamada al resolver en `try` con `catch java/lang/Exception` que construye resultado y retorna (0 `throw`); `CoroutineExceptionHandler` ausente; 3 `setDefaultUncaughtExceptionHandler` |
| 2. Si propaga: ¿degrada o mata el zap? | **Predicción estática**: 5xx ⇒ degrada; un `Error` (no `Exception`) escapa a la red global. Confirmación runtime: deuda `D3-OPT-2` |
| 3. Blindaje en el resolver | el resolver **nunca** falla: 200 con la URL original (regla aunque exista el catch) |
| 4. Si aun así mata: perfil en `codec` en lugar de en URL | probar |

**D5 · Actuador**

| Peldaño | Sonda |
|---|---|
| 1. `settings global` con `WRITE_SECURE_SETTINGS` | escritura + lectura + A/B |
| 2. `amvecm` si es escribible | escritura de un nodo + lectura |
| 3. Servicio binder de vendor | `service list` + `dumpsys` |
| 4. Sin actuador | `hold_native`, GPU-only |

### 16.3 Recursión

Cada sonda puede abrir hasta **3 hijos**. Profundidad máxima **D3**.

- **Huella** por nodo: `sha1(dominio|hipótesis|parámetros)`. Nodo con huella repetida no se re-ejecuta: se enlaza.
- **Convergencia**: se poda la rama con dos hijos consecutivos sin ganancia marginal (sin cambio de estado medible).
- **Herencia**: todo hijo hereda L1–L12 y la obligación de puerta óptica. La recursión no relaja nada.
- **Anti-deriva**: un hijo no amplía alcance sin declararlo en su línea de registro.

### 16.4 Oficio: las cinco condiciones de una sonda

Una sonda que no cumple las cinco no se ejecuta:

1. **Reproducible**: script en `work/`, no comandos a mano.
2. **Falsable**: control negativo que debe fallar.
3. **Acotada**: ≤15 minutos y un solo parámetro variable.
4. **Medible**: salida numérica o binaria, no impresión.
5. **Cerrada en imagen**: termina en §16.5.

### 16.5 Puerta óptica obligatoria

Ninguna iteración cierra con log. Cierra con fotograma.

Cadena de captura, por admisibilidad:

| Vía | Admisible cuando | Límite |
|---|---|---|
| `scrcpy` frame | Sin DRM | Puede no capturar capa segura |
| `screencap` | UI y HUD | No captura SurfaceView de vídeo |
| Captura HDMI | Cualquier caso, incluido DRM | Requiere capturadora |
| Cámara al panel | Última instancia | Ruido y moiré; solo comparativo |

Captura válida exige: contenido congelado, misma fuente, mismo perfil, misma marca de tiempo relativa, y **tres ROIs** —césped o textura fina, objeto en movimiento, marcador o texto— más un fotograma de referencia nativo en la misma sesión.

Sin par nativo/candidato en la misma sesión, la comparación no se admite.

### 16.6 Tercera vía

Tras dos intentos convencionales fallidos, es obligatorio generar **una vía no obvia**: transferencia de otro dominio. Ejemplos válidos: tomar el control de escalado de `libplacebo` para portarlo a GLSL; usar el broadcast de playback de OTT como disparador de perfil; leer `TvProvider` para identidad sin OCR.

La tercera vía se registra aunque no se ejecute. Es material de la siguiente iteración.

### 16.7 Deuda

Formato de deuda, obligatorio al diferir:

```
deuda: <id>
falta: <hecho concreto>
desbloquea: <humano | credencial | hardware | versión>
al volver: <sonda exacta>
```

Deuda sin sonda de retorno es abandono encubierto.

### 16.8 Topes

- 3 hijos por nodo, 3 niveles.
- 2 ramas sin ganancia → poda.
- 5 nodos por sesión de dispositivo.
- Un solo parámetro por sonda.
- Si el presupuesto de sesión se agota, se cierra con puerta óptica del último estado válido y se registra.

### 16.9 Registro

Árbol en `work/ott-rea/tree/<dominio>.jsonl`, fuera del repo de producción. Una línea por nodo: `id`, `parent`, `hipotesis`, `sonda`, `resultado`, `hijo`, `deuda`. Sin secretos.

### Anexo consumible

```yaml
no_blocker:
  ley: "se sustituye, no se detiene"
  parte_valido_si: ">=2 alternativas probadas o encoladas"
  movimientos: [reformular, sustituir, simular, diferir_con_deuda]
recursion:
  max_hijos: 3
  max_profundidad: 3
  dedupe: "sha1(dominio|hipotesis|params)"
  poda: "2 hijos sin ganancia"
  herencia: [L1..L12, puerta_optica]
sonda:
  condiciones: [reproducible, falsable, acotada_15m, medible, cierra_en_imagen]
  un_parametro: true
optica:
  cadena: [scrcpy, screencap, hdmi, camara]
  exige: [congelado, misma_fuente, mismo_perfil, roi_x3, par_nativo]
tercera_via:
  disparo: "2 intentos convencionales fallidos"
  obligatorio_registrar: true
deuda:
  campos: [falta, desbloquea, al_volver]
```

---

**Esta directiva es única y prevalece sobre listas sueltas de repos.** Cualquier excepción se justifica por escrito y se revisa contra las puertas de §5. La v1.1 añade que un cierre sin puerta óptica (§16.5) no es cierre: es deuda.
