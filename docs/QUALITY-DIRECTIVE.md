# APE — Directiva única de fuentes, filtros y evidencia

**Estado:** doctrina de ingeniería. Esta directiva integra el mapa de repos por dominio, la asignación de agentes, los límites, las licencias y el orden de ejecución en **un solo documento normativo**. No sustituye `AGENTS.md` (prohibición de listas y contrato de la maestra): lo complementa para todo lo que implique leer, portar o medir filtros, códecs, manifiestos y VPP.

## 0. Propósito y dos preguntas abiertas

Objetivo: pasar de “se ve mejor” a **capacidad demostrada** con evidencia reproducible. La primera fase responde, por código y sin la TV, dos preguntas:

1. **¿OTT ejecuta `vlcopt.video-filter`?** ¿Es sintaxis libavfilter, cadena de filtros VLC, o una etiqueta que OTT ignora porque reproduce con ExoPlayer/Media3?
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

---

**Esta directiva es única y prevalece sobre listas sueltas de repos.** Cualquier excepción se justifica por escrito y se revisa contra las puertas de §5.
