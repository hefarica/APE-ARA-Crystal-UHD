# Glosario del cartucho/maestra — términos normativos

**Versión:** 1.1.0 · **Fecha:** 2026-12-10 · **Rama:** `docs/d4-glossary` (worktree `work/docs-wing/wt-d4`) · **Base:** `3458e937dc9fe713b8d428dbcd278a4b99902fa9` (`main`) · **Carril:** d4/t39 (ronda 2, t53) · **Autor:** excel-analyst · **Autoridad:** operador/capitán; este documento **no** sustituye al SSOT (d1), al SOP (d2) ni al README (d3).

**Estado de los documentos hermanos (2026-12-10).** Los cinco están **escritos y commiteados en sus ramas**, ninguno fusionado en `main`: `docs/cartucho/SSOT.md` en `docs/d1-ssot` (`7899269`, SSOT 1.0.1), `docs/cartucho/SOP.md` en `docs/d2-sop` (`7390cae`), `docs/cartucho/README.md` en `docs/d3-readme` (`500301b`), este glosario en `docs/d4-glossary` (`9841b65`, 386 líneas), y `docs/cartucho/EVIDENCE.md` en `docs/d5-evidence` (`25a826e`). Los enlaces `./SSOT.md`, `./SOP.md`, `./README.md` y `./EVIDENCE.md` resuelven en esta rama consolidada y resolverán en `main` tras el merge; el único estado pendiente del ala es ese merge, no la redacción. El nombre canónico del índice de evidencia es `EVIDENCE.md` (d5), no un nombre alternativo.

**Alcance.** Cierra el alcance de la laguna **G-05** de d0 con **33 términos** y sus falsos amigos, incluidos `G5a / Transporte`, `FUSED`, `SIMULATED`, `REA` y `proyección`. **No** crea contratos nuevos, no reescribe definiciones del SSOT y no certifica ningún hecho: cada definición cita el inventario d0 (`work/docs-wing/d0/sources.json`) y declara su nivel de autoridad. Si una definición no se puede anclar en una fuente, **no entra** en este glosario. La acepción única de «cartucho» es **conjunto versionado** (SSOT §2.1); la unidad que se sirve al reproductor es el **objeto mono-canal**, que no se llama «cartucho».

---

## 0 · Cómo leer este glosario

### 0.1 Formato de cada término

Cada entrada tiene cuatro etiquetas fijas:

- **Definición** — qué es, en una o dos frases normativas.
- **Sinónimos / alias** — formas aceptadas y formas **prohibidas** (si las hay).
- **Antipatrón** — el uso incorrecto que este glosario previene.
- **Autoridad** — nivel `E0–E3`, fuentes d0 `[ID]` y secciones de los documentos hermanos.

Cuando un término depende de un artefacto que no está en `main`, se indica la rama y el commit. Las cifras medidas se marcan con su nivel y su fecha; sin recibo se escribe **N/D**.

### 0.2 Niveles de autoridad (heredados de d1 §0.2)

| Nivel | Nombre | Qué es | Qué **no** puede afirmar |
|---|---|---|---|
| **E0** | Configuración escrita | Norma, contrato, política, asset, esquema | que algo ocurra o se aplique |
| **E1** | Prueba estática | Código, tests offline, gates de CI, parser en seco | device, VPS, red, píxeles |
| **E2** | Medición | HTTP/manifiesto/TS/`dumpsys`/facts de una sesión | calidad visual sostenida; aplicación de filtros |
| **E3** | Recibo | Instalación/entrega atestiguada o puerta óptica A7 | extrapolación a otro perfil/canal/sesión |

**No transitividad:** `E0` (escrito) + `E1` (test) no ascienden a `E2`; `E2` (HTTP 200) no asciende a `E3` ni a «filtro aplicado». «Recibir no es aplicar; escrito no es ejecutado; HTTP 200 no es fotograma» (`AGENTS.md:52` [DOC-01]; `docs/QUALITY-DIRECTIVE.md:21,77` [DOC-05]).

### 0.3 Reglas de uso

1. Un término se escribe **como aquí**; si un documento usa un alias, lo declara.
2. Los estados y contadores (`NOT_VERIFIED`, `N/D`, `ASSEMBLED_FAIL`) no se «redondean» a verde.
3. Las definiciones que dependen de conteos se citan con su fuente y fecha; el conteo vivo de hoy es **N/D** hasta nueva medición.
4. Este glosario **enlaza** los documentos hermanos por sección; no copia su contenido.

---

## 1 · Modelo: maestra, cartucho y sus piezas

### maestra

**Definición.** Ensamblador puro canal × perfil y su contrato de objetos (`server/channel_master.py`): resuelve cada canal a un slot, elige la mejor variante real del manifiesto y compone una receta y un fragmento mono-canal. No es una lista ni un reproductor.
**Sinónimos / alias.** «Maestra» (preferido); en código, `channel_master`.
**Antipatrón.** Llamar «maestra» a un `.m3u8` multi-canal o a una lista de canales descargable; pedirle al operador que «actualice la maestra» con una lista.
**Autoridad.** E0/E1 · `[API-01]`, `[API-02]`, `[DOC-07]` §1–§4 · ver [SSOT](./SSOT.md) §2, [SOP](./SOP.md) §1 y §5, [README](./README.md) §1.

### cartucho

**Definición.** Conjunto **versionado** de la maestra (libro → `LAB-Maestro-v9.4.2.json` → asset/API) cuya identidad es versión + sha256 del libro + conteos. No es una lista ni un playlist. La **unidad que se sirve al reproductor** es el **objeto mono-canal** (receta + probe + `selection`, con caducidad y cabeceras); ese objeto **no** se llama «cartucho».
**Sinónimos / alias.** «Cartucho versionado»; «cartucho/maestra» solo como nombre del **conjunto** (no de la unidad). Prohibido: «cartucho» como sinónimo del objeto mono-canal o de una lista.
**Antipatrón.** Empaquetar el cartucho como ZIP de listas o publicarlo como catálogo multi-canal; llamar «cartucho» al fragmento `/ape/ch/<token>.m3u8` o al backup nativo de OTT; usar «cartucho» y «objeto mono-canal» como intercambiables.
**Autoridad.** E0/E1 · `[API-09]`, `[APK-02]`, `[DOC-01]` §1–§2, `[DOC-07]` §1 · ver [SSOT](./SSOT.md) §2.1, [README](./README.md) §1.

### slot

**Definición.** Perfil resuelto para **un** canal, con su procedencia: altura medida del manifiesto > escalera por nombre/grupo > P3 por defecto visible; un escalón arriba si casa token premium; los `.5` nunca se autoseleccionan. El mapa completo `master/slots` es determinista y lleva digest idempotente.
**Sinónimos / alias.** «slot», «perfil asignado», `selection.auto` en la respuesta de canal.
**Antipatrón.** Presentar un slot como medición cuando `default: true` o `measured_height: null`; reutilizar un slot de otro canal; inferir slot por el nombre sin declarar la regla.
**Autoridad.** E0/E1; conteos del snapshot E2 (2026-12-09) · `[API-01]`, `[API-02]`, `[DOC-07]` §4/§8, `[RUN-02]` · ver [SSOT](./SSOT.md) §3, [SOP](./SOP.md) §4.2, [README](./README.md) §3.3.

### perfil (12)

**Definición.** Setting de calidad `P0`…`P5.5` (12 en total) con **pista de decodificación**, FPS, clase (HDR o SDR+RIGOR), umbral, 7 etapas y 5 celdas de canvas. La pista es lo que el perfil debe decodificar; el canvas es un objetivo de escalado y **no** la salida HDMI.
**Sinónimos / alias.** «Perfil de calidad», `profile`; identificadores `P0, P0.5, P1, …, P5.5`.
**Antipatrón.** Usar «perfil» para la cuenta del proveedor, para el perfil de usuario de OTT o para la resolución de salida; suponer que `P0` «emite 8K» por su nombre.
**Autoridad.** E0/E1 · `[API-09]`, `[API-01]`, `[MAT-03]`, `[APK-02]` · ver [SSOT](./SSOT.md) §4.1, [README](./README.md) §3.1.

### variante (84)

**Definición.** **Variante de etapa**: combinación de uno de los 12 perfiles con una de las 7 etapas `L1_dnr`…`L7_memc` (12 × 7 = **84**). Es una unidad de **referencia** de la cadena de calidad; no se declara aplicada en OTT.
**Sinónimos / alias.** «Variante de etapa», «84 variantes». Prohibido usar «variante» a secas para la variante HLS (ver abajo).
**Antipatrón.** Llamar «variante» a una fila del manifiesto HLS; contar 84 como «84 calidades» o «84 canales»; suponer que una variante de etapa se ejecuta.
**Autoridad.** E0/E1 · `[API-09]`, `[MAT-03]`, `[DOC-01]` §2 · ver [SSOT](./SSOT.md) §4.2, [README](./README.md) §3.2.
**No confundir con.** `Variante HLS` — fila real de un manifiesto (`Variant`), con `idx, width, height, codec, bandwidth, fps, hdr, uri`; se lee del manifiesto y **nunca se inventa** (`[API-01]`; [SSOT](./SSOT.md) §2.1).

### celda (60)

**Definición.** Celda de la matriz de raster: un perfil × un objetivo de `8K/6K/4K/1440p/1080p` (12 × 5 = **60**), con criterio de aprobación, comparador, recibo de raster exigido, estado y fallback. Hoy **60/60 `NOT_VERIFIED`**.
**Sinónimos / alias.** «Celda de raster», «celda 12×5», `canvas_cells`.
**Antipatrón.** Leer una celda como certificado de ejecución o de calidad; convertir `NOT_VERIFIED` en `PASS` porque exista una cadena de filtros; sumar celdas de varios perfiles como si fueran canales.
**Autoridad.** E0/E1 · `[API-09]`, `[MAT-03]`, `[MAT-05]`, `[DOC-18]` · ver [SSOT](./SSOT.md) §4.3, [README](./README.md) §3.2.

### norma (13)

**Definición.** Regla de diseño/homologación del bloque **9.5.1** (13 reglas: lado corto, dimensiones, admisión, orden, percepción A/B, evidencia, continuidad, antirregresión, homologación, alcance). Es una regla (**E0**), no un resultado de ensayo.
**Sinónimos / alias.** «Norma 9.5.1», «normativa 9.5.1».
**Antipatrón.** Presentar una norma como recibo de homologación; contar las 13 normas como 13 perfiles o como 13 «hojas históricas».
**Autoridad.** E0 · `[API-09]`, `[DOC-19]` · ver [SSOT](./SSOT.md) §4.4.

### escalera

**Definición.** Orden normativo de objetivos de raster según el **lado corto medido**: ≤1080 → 4K → 1440p → 1080p; >1080 y ≤1440 → 6K → 4K; >1440 y ≤2160 → 8K → 6K; >2160 → solo 8K si es ampliación estricta. Nunca degrada la fuente; sin medición no hay escalón.
**Sinónimos / alias.** «Escalera de objetivos», «escalera 9.5.1».
**Antipatrón.** Elegir el objetivo más alto «porque el perfil lo permite»; usar la escalera de nombre como si fuera altura medida; aplicar la escalera de perfiles (P0–P5.5) como si fuera la de raster.
**Autoridad.** E0 · `[DOC-13]`, `[API-09]`, `[MAT-05]` · ver [SSOT](./SSOT.md) §3/§5, [README](./README.md) §3.2.

### token premium

**Definición.** Marca en el **nombre o grupo** del canal (`DAZN`, `ESPN`, `SKY`, `HBO`, `UFC`, `NBA`, `F1`, `DISNEY`, `NETFLIX`) que, si casa con límite de palabra, sube **un escalón** el slot y lo declara (`premium`, `base`, `escalated`). No es una credencial.
**Sinónimos / alias.** «Token de nombre premium», «marca premium». Prohibido: «token» a secas (ver falsos amigos).
**Antipatrón.** Confundirlo con el token HMAC de `/ape/ch/<token>.m3u8` o con un token de acceso; aplicarlo como igualdad de cadena en vez de `\b`; presentar los 2.642 premium del snapshot como conteo vivo.
**Autoridad.** E0/E1; 2.642 premium en snapshot E2 (2026-12-09) · `[API-01]`, `[DOC-07]` §3/§8 · ver [SSOT](./SSOT.md) §3.1.

---

## 2 · Entrega y proyección

### LIGHT

**Definición.** Proyección **servida estable** (`*_CABLEADA_LIGHT.m3u8`) del pipeline: 26.525 canales, 0 líneas APE, con las tres líneas de contrato `gov/eng/lab` (3/3) y **`tpl` N/D declarado**. No es una proyección pura de su origen ni acredita 4/4.
**Sinónimos / alias.** «LIGHT servida», «lista ligera» solo como término interno (nunca como entrega al operador).
**Antipatrón.** Declarar 4/4 sobre LIGHT; llamarla «lista para el operador»; suponer que `tpl=0` es un fallo cuando el contrato LIGHT lo declara N/D.
**Autoridad.** E2 (medición t31/t32) · `[PRJ-04]`, `[PRJ-05]`, `[VPS-16]` · ver [SOP](./SOP.md) §6.1 y §6.3, [README](./README.md) §4.2.

### PLACEHOLDER

**Definición.** Artefacto que produce `list-publish.php` (`streamlink.m3u8`) y que **sí** permite 4/4 verificado: plantillas + índice comprobados con el proyector ya parcheado (`exthttp <= extinf`, t32). Solo se declara 4/4 si se sirve ese artefacto y se verifica.
**Sinónimos / alias.** «Placeholder de publicación», `streamlink.m3u8`.
**Antipatrón.** Decir «4/4» sirviendo la LIGHT; desplegar el proyector sin el parche 0004; confundir placeholder con un fichero vacío.
**Autoridad.** E2 (medición t32) · `[PRJ-05]`, `[VPS-15]`, `[VPS-16]` · ver [SOP](./SOP.md) §6.2.

### gate [11]

**Definición.** Comprobación técnica de la proyección dentro del gate del VPS, **por tipo** de artefacto: LIGHT exige tags + 0 APE + `gov/eng/lab` (3/3) con `tpl` N/D; PLACEHOLDER exige además `tpl ≥ 1` e índice 1 (4/4). Salida `0` PASS, `1` FAIL, `2` N/D.
**Sinónimos / alias.** «gate [11]», «puerta de proyección»; no confundir con «puerta» comercial o de negocio.
**Antipatrón.** Grepear cabeceras HTTP que no existen como si fueran líneas del cuerpo; exigir `tpl` a la LIGHT; interpretar `skip` como PASS; usar un gate de otro contrato (p. ej. canary) para cerrar [11].
**Autoridad.** E1 + E2 · `[VPS-17]`, `[PRJ-01]`, `[PRJ-04]`, `[PRJ-05]` · ver [SOP](./SOP.md) §7.

### sello/stamp

**Definición.** Fichero `.stamp` que marca la última generación/publicación del productor; el gate [11] lo usa para **frescura**. Su ausencia o vejez hace fallar el gate; **no** es un recibo ni prueba de calidad.
**Sinónimos / alias.** «stamp», «sello de generación».
**Antipatrón.** Presentar un `.stamp` como recibo de entrega; borrarlo para «limpiar»; confundir sello de fichero con sello de sesión A7.
**Autoridad.** E1/E2 · `[PRJ-01]` (stamp + frescura), `[VPS-17]` · ver [SOP](./SOP.md) §7.

### tpl

**Definición.** Indicador de **plantillas** del proyector: `ape-profile-project.js light` puede **producir** plantillas (`tpl=1`) aunque la verificación de reconstrucción falle. En LIGHT se declara **N/D** (no verificado); en PLACEHOLDER se exige `tpl ≥ 1` e índice 1 para 4/4.
**Sinónimos / alias.** «plantillas», `tpl`. Prohibido: «tpl verificado» sin recibo.
**Antipatrón.** Convertir «producido» en «verificado»; inyectar plantillas no verificadas; contar `tpl` como una de las tres líneas `gov/eng/lab`.
**Autoridad.** E2 (medición t31/t32) · `[PRJ-04]`, `[PRJ-05]`, `[VPS-16]` · ver [SOP](./SOP.md) §6 y §7.

### gov/eng/lab

**Definición.** Las **tres líneas de metadatos** del contrato de proyección dentro del **cuerpo M3U8** —gobierno (`gov`), motor (`eng`) y laboratorio (`lab`)—. No son cabeceras HTTP; LIGHT las lleva 3/3. La cuarta pieza del contrato es `tpl` (plantillas), no una cuarta línea.
**Sinónimos / alias.** «líneas gov/eng/lab», «3/3».
**Antipatrón.** Buscar `X-APE-GOVERNANCE/ENGINE/LAB` como cabeceras HTTP (no existen); contar `tpl` como cuarta línea; declarar 4/4 con 3/3.
**Autoridad.** E2 (medición t31) · `[PRJ-04]`, `[VPS-16]`, `[VPS-17]` · ver [SOP](./SOP.md) §7.

### ASSEMBLED_FAIL

**Definición.** Estado **fail-closed** de una receta cuando no hay manifiesto, no hay variante real o no hay TS: el ensamblaje es imposible y **no** hay fallback silencioso. No es `0`, no es `N/D` y no se sirve fragmento.
**Sinónimos / alias.** «ensamblaje fallido».
**Antipatrón.** Servir un fragmento «de emergencia»; degradar a un perfil inferior sin declararlo; tratar `ASSEMBLED_FAIL` como error transitorio que se arregla reintentando sin medir.
**Autoridad.** E0/E1 · `[DOC-01]` §2, `[DOC-07]`, `[API-01]` · ver [SSOT](./SSOT.md) §6.2, [SOP](./SOP.md) §5.

### hold_native

**Definición.** Entrega **sin filtros**: OTT conserva su pipeline nativo; es el único estado honesto cuando no hay actuador medido y no se declara mejora visual. Coherente con `delivery.filters = not_applied`.
**Sinónimos / alias.** «hold nativo», «sin actuador».
**Antipatrón.** Anunciar «filtros aplicados» o «mejora» con `hold_native`; usar la observación SCOT/MediaSession como si actuara sobre el vídeo.
**Autoridad.** E0/E1 · `[DOC-01]` §2, `[DOC-06]`, `[DOC-08]` · ver [SSOT](./SSOT.md) §6.1, [README](./README.md) §4.2.

### not_applied

**Definición.** Valor de `delivery.filters` en recetas y asset: las etapas LAB son **referencia** y **nunca** se declaran aplicadas en OTT. También `stages_are_reference = true` y `video_filter_emitted = false`.
**Sinónimos / alias.** `filters: not_applied`, `not applied`.
**Antipatrón.** Leer `not_applied` como «pendiente de activar» o como «fallo»; cambiarlo a `applied` sin recibo óptico; usar el asset como prueba de filtrado.
**Autoridad.** E1 · `[API-09]`, `[APK-02]`, `[API-01]` · ver [SSOT](./SSOT.md) §6.1, [README](./README.md) §4.2.

### provider_ts

**Definición.** Modo de entrega **TS nativo**: si el primer segmento de la cadena HLS responde 4xx y el endpoint TS del mismo canal responde 200 MPEG-TS, se entrega TS desde el proveedor; altura **N/D**, sin veto por variante y fragmento sin `video-track`. Si tampoco hay TS → `ASSEMBLED_FAIL`.
**Sinónimos / alias.** «TS del proveedor», «entrega TS».
**Antipatrón.** Rellenar la altura con la del nombre; añadir `video-track` al TS; proxear el medio por el bridge; convertir un 10/10 de snapshot en garantía permanente.
**Autoridad.** E0; 10/10 en snapshot E2 (2026-12-09) · `[DOC-01]` §2, `[DOC-07]`, `[API-01]` · ver [SSOT](./SSOT.md) §6.3, [SOP](./SOP.md) §5.

### G5a / Transporte

**Definición.** **G5a** es la puerta de **transporte HTTP** del Excel: 7 pruebas sobre un canal propio (base, UA API, UA Content, atributo, redirección, sin regresión y actuación) que verifican que la petición y la cabecera **llegan** y que el alcance es el declarado. **Transporte** es la capa que lleva UA API/Content, atributos, `#EXTHTTP` y el fragmento hasta el reproductor; el bridge **no** proxya medios y el transporte **no** procesa píxeles. G5a **no** acredita filtros, raster ni efecto visual.
**Sinónimos / alias.** «G5a», «puerta de transporte», «transporte HTTP». Prohibido: «G5a» como sinónimo de puerta óptica A7 o de G5b (bus).
**Antipatrón.** Declarar «aplicado» un filtro porque la cabecera llegó (200 no es fotograma); meter `video-filter` en UA/cabeceras; confundir G5a (transporte) con la puerta óptica A7 o con la puerta del bus G5b.
**Autoridad.** E0/E1 · `[MAT-03]` (filas G5A), `[MAT-05]`, `[DOC-07]`, `[DOC-09]`, `[API-02]` · ver [README](./README.md) §4.4 (remite a este glosario) y [SOP](./SOP.md) §12; no cubierto en SSOT.

### proyección

**Definición.** Lista `.m3u8` **servida** que se construye desde la maestra/JIT —**LIGHT** o **PLACEHOLDER**— y que el **gate [11]** verifica por tipo. No es una lista de entrega al operador ni el cartucho: es el artefacto de proyección. La LIGHT servida declara **3/3** (`gov/eng/lab`) + `tpl` **N/D**; el **4/4** solo se sostiene sirviendo el PLACEHOLDER y verificándolo.
**Sinónimos / alias.** «proyección», «artefacto de proyección», «LIGHT/PLACEHOLDER».
**Antipatrón.** Llamar «lista» a la proyección para entregarla al operador; declarar «proyección pura» la LIGHT; confundir proyección con cartucho u objeto mono-canal; exigir 4/4 a la LIGHT.
**Autoridad.** E0/E2 · `[PRJ-04]`, `[PRJ-05]`, `[VPS-16]`, `[VPS-17]` · ver [SOP](./SOP.md) §6, [README](./README.md) §2/§4.2 y [EVIDENCE](./EVIDENCE.md) §3.3; no cubierto en SSOT.

---

## 3 · Componentes

### ARA

**Definición.** Componente de **observación y feedback** de la app (`server/ara_feedback.py`): registra observaciones y ACK de sesión; **no** aplica filtros, no escribe VPP y un ACK `observed` no acredita presentación. En la tabla de paquetes de SSOT, `com.ape.crystalagent` cumple el rol ARA junto con la integración AURE/SCOT/OMEGA y el arbitraje OSD.
**Sinónimos / alias.** «ARA», «feedback ARA».
**Antipatrón.** Usar un ACK de ARA como prueba de que OTT aplicó una cabecera o un filtro; pedir a ARA que «arregle» la reproducción.
**Autoridad.** E0/E1 · `[DOC-04]`, `[DOC-12]`; código `server/ara_feedback.py` (no inventariado por separado en d0; se cita por ruta y commit `3458e93`).
**No confundir con.** REA (biblioteca de referencia) ni con AURE (actualización/reconciliación).

### AURE

**Definición.** Componente de **actualización e integración** (`server/aure_*.py`): identidad de instalación, heartbeats, hashes y reconciliación de releases; **no** renderiza vídeo ni aplica filtros. El **pin deseado es 689** y el device está en **700**: el pin no cubre lo instalado (`BLOCKED_NEWER`) y **no se repinea** a 700 sin decisión.
**Sinónimos / alias.** «AURE», «reconciliador».
**Antipatrón.** Decir que AURE «reinicia» servicios o «instala» la APK sin recibo; usar AURE como sustituto de la puerta óptica; repinear a 700 para «cuadrar» el estado.
**Autoridad.** E0; pin/estado E2/N4 · `[DOC-04]`, `[DOC-12]`, `[DOC-07]` §8 · ver [README](./README.md) §5.
**No confundir con.** ARA (observación) ni con el actualizador OTA de OTT.

### OSD

**Definición.** Capa de presentación en pantalla con **propietario único**: el render es `com.ape.liveosd` (LiveOSD 8) y el enlace `ape.osd.link/2` lo sirve `com.ape.crystalagent.OttOsdStatusProvider`. Estados de propiedad `OWNER_LEGACY` / `OWNER_INTEGRADA` / `UNKNOWN` y de panel `PANEL_OK` / `PANEL_DUPLICADO` / `PANEL_AUSENTE`; `PANEL_OK` exige fotograma con ROIs (A7) y sin captura es **N/D**.
**Sinónimos / alias.** «OSD», «panel OSD», «LiveOSD».
**Antipatrón.** Declarar `PANEL_OK` con un log o un ACK; tener dos propietarios pintando; usar OSD como prueba de calidad de vídeo o de filtros.
**Autoridad.** E0; estados medidos E2/N2 · `[DOC-14]`, `[EVD-03]`, `[DOC-12]` · ver [SOP](./SOP.md) §11, [README](./README.md) §4.2.

---

## 4 · Evidencia, estados y operación

### FUSED

**Definición.** Componente del estado de perfil `FUSED_SIMULATED_EXECUTED`: las 7 etapas del perfil están **fusionadas** en una cadena única declarada (no se ejecutan como etapas separadas). Es una **referencia de composición**, no una ejecución medida.
**Sinónimos / alias.** «FUSED», «cadena fusionada». Prohibido: «FUSED» como sinónimo de «aplicado».
**Antipatrón.** Leer FUSED como que la cadena se ejecuta en OTT; deducir calidad o raster de una cadena fusionada; separar FUSED del resto del estado y citarlo como PASS.
**Autoridad.** E1 · `[API-09]` (estado del perfil), `[MAT-03]`, `[MAT-05]` · no cubierto en SSOT (el estado se cita en la matriz y el LAB).

### SIMULATED

**Definición.** Componente del estado `FUSED_SIMULATED_EXECUTED`: el resultado es **simulado/declarado**, no una medición física; convive con `calidad NO medida`. «Ejecutado» en ese estado **no** equivale a medido en device ni a PASS.
**Sinónimos / alias.** «SIMULATED», «simulado». Prohibido: «simulado» como «medido».
**Antipatrón.** Presentar SIMULATED como evidencia de ejecución; convertir `calidad NO medida` en verde; usar una simulación local como recibo E2/E3.
**Autoridad.** E1 · `[API-09]`, `[MAT-03]`, `[MAT-05]` · ver [SSOT](./SSOT.md) §6.1 (stages de referencia) y §0.2 (no transitividad).

### REA

**Definición.** **Biblioteca REA**: corpus documental de referencia —REA 1.1, REA 1.2 y el Adicional AXN/Deportes— que aporta D4–D7 (catálogo e identidad, capas y cabeceras, color/audio AXN, deportes 4K y F1). **No** ejecuta, no certifica y no sustituye al LAB. **REA 654** es una APK histórica distinta (objeto de REA/APK, no la biblioteca).
**Sinónimos / alias.** «REA», «Biblioteca REA», «REA v1.1/v1.2». Prohibido: «REA» como sinónimo de la APK 654 o de una prueba de ejecución.
**Antipatrón.** Citar REA como recibo de ejecución; confundir REA 654 (APK) con REA v1.2 (documento); tomar `vlcopt.video-filter` de REA como instrucción ejecutable (es referencia de dialecto).
**Autoridad.** E0/N3 · `[MAT-01]`, `[MAT-03]`, `[MAT-05]` · ver [SSOT](./SSOT.md) §9 (libro/SSOT) y [EVIDENCE](./EVIDENCE.md) §3.4; no cubierto en SSOT como entrada propia.

### N/D

**Definición.** **Sin dato / sin medición**: no hay hecho medido o no está disponible. Se declara con `status` y `reason` tipados; **nunca** se convierte en `0`, `false`, `PASS` ni «verde».
**Sinónimos / alias.** `N/D`, `NOT_VERIFIED` (cuando el estado concreto es de una celda/gate), `unknown` solo si la fuente lo tipa así.
**Antipatrón.** Poner `0` donde falta medición; leer `N/D` como «no ha fallado»; cerrar una puerta con `N/D` y llamarlo PASS.
**Autoridad.** E0 · `[DOC-06]`, `[DOC-01]` §4 · ver [SSOT](./SSOT.md) §0.2, [SOP](./SOP.md) §0.1, [README](./README.md) §4.2.

### SLO

**Definición.** **Objetivo de nivel de servicio** declarado (p. ej. recuperación ≤ 3 s, 4xx/5xx clasificados). Es una promesa de diseño (**E0**), no una garantía: si no se mide, su estado es **N/D**; si se mide y no se cumple, es un hallazgo. t5 midió que los SLO de `docs/QUALITY-BRAIN.md` §6 no se cumplen (**T5-B2**).
**Sinónimos / alias.** «SLO», «objetivo de servicio».
**Antipatrón.** Publicar SLO como garantía; usar «0 errores» como SLO sin ventana ni fuente; convertir un SLO en PASS por CI verde.
**Autoridad.** E0; refutación E2 · `[DOC-06]` §6, `[APK-10]`, d0 `D-02` · ver [README](./README.md) §4.3.

### fail-closed

**Definición.** Ante falta de dato, manifiesto, variante, TS o recibo válido, el sistema **deniega, conserva nativo o devuelve error tipado**; nunca publica a medias ni hace fallback silencioso.
**Sinónimos / alias.** «cierre fallido», «fail closed».
**Antipatrón.** Degradar en silencio a otro perfil; servir un fragmento parcial; convertir un error de red en «sin datos» sin declararlo.
**Autoridad.** E0/E1 · `[DOC-01]` §2, `[API-01]`, `[API-02]` · ver [SSOT](./SSOT.md) §6.2, [SOP](./SOP.md) §5.

### recibo

**Definición.** Artefacto **estructurado** con hash/exit/ámbito, ligado a un artefacto y una sesión (p. ej. `ape.install.receipt/1`, `ape.projection.activation/1`). Acredita lo que declara su ámbito (instalado, entregado, activado) y **no** se extrapola.
**Sinónimos / alias.** «recibo», «receipt». Prohibido: usar «log» como sinónimo.
**Antipatrón.** Llamar recibo a una línea de journal; usar un recibo de instalación como prueba de reproducción; recibo sin hash o sin exit.
**Autoridad.** E2/E3 · `[APK-07]`, `[PRJ-03]` · ver [SOP](./SOP.md) §9, [README](./README.md) §7.

### rollback

**Definición.** Vuelta al **estado anterior** con el artefacto/configuración de respaldo y verificación de que el estado quedó restaurado. Es obligatorio en las puertas de proyección/instalación; un rollback no acredita que el estado anterior fuera bueno, solo que se restauró.
**Sinónimos / alias.** «reversión», «rollback». Prohibido: «deshacer» sin recibo.
**Antipatrón.** Rollback sin backup verificado; llamar rollback a reinstalar otra versión; dejar el servicio a medias.
**Autoridad.** E1/E2 · `[VPS-10]`, `[VPS-11]`, `[PRJ-03]` · ver [SOP](./SOP.md) §9.
**No confundir con.** `roll-forward`.

### roll-forward

**Definición.** Actualización de la APK **solo hacia delante**: firma compatible con la identidad pineada (`1935b440…`), `versionCode` mayor, sin desinstalar ni borrar datos, y con autorización explícita del operador. `BLOCKED_NEWER` significa que el pin deseado es menor que lo instalado y **no** se fuerza un downgrade.
**Sinónimos / alias.** «actualización in-place», «roll-forward firmado».
**Antipatrón.** Instalar 701 o 700 sin autorización; desinstalar para «limpiar»; repinear AURE a 700 para tapar `BLOCKED_NEWER`; llamar roll-forward a un downgrade.
**Autoridad.** E0; instalación 700 E3 (2026-12-09 17:09:07) · `[APK-06]`, `[APK-07]`, `[DOC-04]`, d0 `D-08` · ver [SOP](./SOP.md) §13, [README](./README.md) §5.
**No confundir con.** `rollback`.

---

## 5 · Falsos amigos (lectura obligatoria)

| Término mal usado | Por qué es falso | Qué decir en su lugar |
|---|---|---|
| **«lista»** | Prohibida como entrega al operador; la `APE_LISTA_*` interna es subproducto del catálogo/JIT, no una entrega (`AGENTS.md:5-11` [DOC-01]). | «objeto mono-canal», «fragmento mono-canal», «cartucho versionado» |
| **«cartucho» vs «objeto mono-canal»** | El cartucho es el **conjunto versionado**; la unidad servida en `/ape/ch/<token>.m3u8` es el **objeto mono-canal**. No son intercambiables. | «cartucho versionado» / «objeto mono-canal» |
| **«G5a / Transporte» vs «filtro aplicado»** | G5a verifica que la petición/cabecera **llega**; el transporte no procesa píxeles ni acredita efecto visual. | «transporte (G5a)», «recibido», «sin recibo óptico» |
| **«FUSED / SIMULATED» vs «medido»** | `FUSED_SIMULATED_EXECUTED` describe una cadena fusionada y simulada con `calidad NO medida`; no es ejecución medida ni PASS. | «referencia de composición», «simulado», «calidad N/D» |
| **«REA» vs «REA 654»** | REA es la biblioteca documental (1.1/1.2 + AXN); REA 654 es una APK histórica distinta. | «Biblioteca REA» / «APK REA 654» |
| **«proyección» vs «lista de entrega»** | La proyección es el artefacto `.m3u8` servido y verificado por el gate [11]; no se entrega como lista al operador. | «proyección LIGHT/PLACEHOLDER», «gate [11]» |
| **«4K»** | Puede ser pista de decodificación, canvas de escalado o salida HDMI observada; ninguno acredita **raster activo** ni filtros ([SSOT](./SSOT.md) §4.1; [README](./README.md) §3.4). | «pista 4K», «canvas 4K», «HDMI 2160 observado», «raster N/D» |
| **«aplicado» vs «recibido»** | Recibir una cabecera, un asset o un HTTP 200 no es aplicar un filtro ni presentar un fotograma ([SSOT](./SSOT.md) §6.1; [README](./README.md) §4.2). | «recibido (E2)», «no aplicado», «sin recibo óptico (N/D)» |
| **«variante»** | «Variante de etapa» (84) y «variante HLS» (fila del manifiesto) son objetos distintos. | «variante de etapa» / «variante HLS» |
| **«perfil»** | No es la cuenta del proveedor ni el perfil de usuario; es un setting P0–P5.5. | «perfil P3», «cuenta Xtream», «perfil de usuario» |
| **«token premium» vs «token»** | El premium es una marca de nombre; el token de `/ape/ch/<token>.m3u8` es una credencial HMAC mono-canal. | «token premium» / «token de canal» |
| **«gate»** | El `gate [11]` es técnico; una «puerta» comercial o de negocio no es un gate de entrega. | «gate [11]», «puerta de homologación» |
| **«recibo» vs «log»** | Un log no tiene hash/exit/ámbito ni se liga a artefacto; no acredita. | «recibo», «log/traza» |
| **«N/D» vs «0/false»** | `N/D` es ausencia de medición; `0`/`false` son valores medidos y significan otra cosa. | «N/D (sin medición)» / «0 medido» |
| **«LIGHT» vs «lista ligera»** | LIGHT es una proyección servida con contrato 3/3 + tpl N/D; no es una entrega ni una lista para el operador. | «LIGHT», «proyección servida» |
| **«cartucho» vs «ZIP/lista»** | El cartucho es un conjunto versionado de objetos/contratos; no un ZIP de listas. | «cartucho», «asset/API» |
| **«rollback» vs «roll-forward»** | Uno vuelve atrás; el otro solo avanza con firma y autorización. | «rollback» / «roll-forward» |
| **«decisions» (12 vs 7)** | El asset del cerebro cuenta 12 nombres de decisión; el LAB documenta 7 decisiones. Son objetos distintos (d0 **D-04**). | «decisiones del cerebro (12)» / «decisiones documentales (7)» |
| **«ASSEMBLED» vs «verificado»** | `ASSEMBLED` acredita que hay variante/manifiesto/TS; no acredita calidad ni ejecución. | «ASSEMBLED», «verificado solo con recibo» |
| **«SLO» vs «garantía»** | Un SLO es una promesa de diseño; sin medición es N/D y puede ser refutado (T5-B2). | «SLO», «medición», «hallazgo» |
| **«maestra/lista maestra»** | La maestra es un ensamblador/contrato; «lista maestra» multi-canal está prohibida como entrega. | «maestra», «cartucho» |

---

## 6 · Mapa término → documento

| Término | SSOT (d1) | SOP (d2) | README (d3) | EVIDENCE (d5) | Fuentes d0 |
|---|---|---|---|---|---|
| maestra | §2.1 | §1, §5 | §1 | §3.4 | DOC-01, DOC-07, API-01, API-02 |
| cartucho | §2.1 | §1, §5 | §1 | §3.4 | DOC-01, DOC-07, API-09, APK-02 |
| slot | §3 | §4.2 | §3.3 | §3.4 | API-01, API-02, DOC-07, RUN-02 |
| perfil (12) | §4.1 | §6 | §3.1 | §3.4 | API-09, MAT-03, APK-02 |
| variante (84) | §4.2 | §6 | §3.2 | §3.4 | API-09, MAT-03 |
| celda (60) | §4.3 | §6 | §3.2 | §3.4 / §5 (G-11) | API-09, MAT-03/05, DOC-18 |
| norma (13) | §4.4 | §6, §7 | §3.2 | §3.4 | API-09, DOC-19 |
| escalera | §3.1, §5.1 | §4, §6 | §3.2 | §3.4 | DOC-13, API-09, MAT-05 |
| token premium | §3.1 | §4.2 | §3.3 | §3.4 | API-01, DOC-07 |
| LIGHT | — (no cubierto en SSOT) | §6.1, §6.3 | §4.2 | §3.3 / §4.1 | PRJ-04/05, VPS-16 |
| PLACEHOLDER | — (no cubierto en SSOT) | §6.2 | §4.2 | §3.3 / §4.1 | PRJ-05, VPS-15/16 |
| gate [11] | — (no cubierto en SSOT) | §7 | §4.4 | §4.1 | VPS-17, PRJ-01/04/05 |
| sello/stamp | — (no cubierto en SSOT) | §7 | — (no cubierto en SSOT) | §4.1 | PRJ-01, VPS-17 |
| tpl | — (no cubierto en SSOT) | §6, §7 | §4.2 | §4.1 | PRJ-04/05, VPS-16 |
| gov/eng/lab | — (no cubierto en SSOT) | §7 | §4.2 | §4.1 | PRJ-04, VPS-16/17 |
| ASSEMBLED_FAIL | §6.2 | §5 | §4.2 | §3.4 | DOC-01, DOC-07, API-01 |
| hold_native | §6.1 | §5 | §4.2 | §3.4 | DOC-01, DOC-06, DOC-08 |
| not_applied | §6.1 | §6 | §4.2 | §3.1 (EV-06) | API-09, APK-02, API-01 |
| provider_ts | §6.3 | §5 | §4.2 | §3.4 | DOC-01, DOC-07, API-01 |
| G5a / Transporte | — (no cubierto en SSOT) | §12 | §4.4 | — (no cubierto en SSOT) | MAT-03, MAT-05, DOC-07, DOC-09, API-02 |
| proyección | — (no cubierto en SSOT) | §6 | §2 / §4.2 | §3.3 | PRJ-04/05, VPS-16/17 |
| FUSED | — (no cubierto en SSOT) | — (no cubierto en SSOT) | — (no cubierto en SSOT) | — (no cubierto en SSOT) | API-09, MAT-03, MAT-05 |
| SIMULATED | — (no cubierto en SSOT) | — (no cubierto en SSOT) | — (no cubierto en SSOT) | — (no cubierto en SSOT) | API-09, MAT-03, MAT-05 |
| REA | — (no cubierto en SSOT) | — (no cubierto en SSOT) | — (no cubierto en SSOT) | §3.4 | MAT-01/03/05 |
| ARA | — (no cubierto en SSOT) | — (no cubierto en SSOT) | — (no cubierto en SSOT) | — (no cubierto en SSOT) | DOC-04, DOC-12 |
| AURE | — (no cubierto en SSOT) | §2, §13 | §5 | §3.1 | DOC-04, DOC-12, DOC-07 |
| OSD | — (no cubierto en SSOT) | §11 | §4.2 | §4.3 | DOC-14, EVD-03 |
| N/D | §0.2 | §0.1 | §4.2 | §1.1 | DOC-06, DOC-01 |
| SLO | — (no cubierto en SSOT) | §0.3 | §4.3 | §3.2 (EV-08) | DOC-06, APK-10 |
| fail-closed | §6.2 | §5 | §4.2 | §3.4 | DOC-01, API-01/02 |
| recibo | §8 (E3) | §9 | §7 | §1.1 / §2 | APK-07, PRJ-03 |
| rollback | — (no cubierto en SSOT) | §9 | §2 / §6 | §4.2 | VPS-10/11, PRJ-03 |
| roll-forward | — (no cubierto en SSOT) | §13 | §5 | §3.1 | APK-06/07, DOC-04, D-08 |

**Nota de acepción (D6-03).** Este glosario fija «cartucho» = **conjunto versionado** (SSOT §2.1) y «objeto mono-canal» = unidad servida, en línea con el README. El SOP base `7390cae` §0.2 quedó **alineado** en la rama consolidada `docs/cartucho-v1`: usa «cartucho» para el conjunto y «objeto mono-canal» para la unidad; **no queda ninguna discrepancia pendiente**. El SSOT 1.0.1 (`7899269`) y el README citan el glosario como canónico.

---

## 7 · Índice alfabético

`ARA` · `ASSEMBLED_FAIL` · `AURE` · `cartucho` · `celda (60)` · `escalera` · `fail-closed` · `FUSED` · `G5a / Transporte` · `gate [11]` · `gov/eng/lab` · `hold_native` · `LIGHT` · `maestra` · `N/D` · `norma (13)` · `not_applied` · `OSD` · `perfil (12)` · `PLACEHOLDER` · `proyección` · `provider_ts` · `REA` · `recibo` · `rollback` · `roll-forward` · `sello/stamp` · `SIMULATED` · `SLO` · `slot` · `token premium` · `tpl` · `variante (84)`

---

## 8 · Límites, mantenimiento y control de cambios

- **No inventa definiciones.** Cada entrada cita una fuente de d0 o un documento hermano; si una fuente cambia de commit, se actualiza la cita y se registra en el changelog.
- **No sustituye** al SSOT (contrato), al SOP (runbook) ni al README (entrada); los enlaza por sección y evita duplicar su contenido.
- **No cierra** `N/D` ni `NOT_VERIFIED`: los nombres de estado se conservan tal cual.
- **Sin credenciales** y **sin URLs de proveedor**: solo rutas internas, IDs y nombres de contrato.
- **Estado de los enlaces:** los cinco hermanos existen y están commiteados en sus ramas —`./SSOT.md` (`7899269`, 1.0.1), `./SOP.md` (base `7390cae`; R2 en `docs/cartucho-v1`), `./README.md` (base `500301b`; normalización/R4 en `docs/cartucho-v1`), `./EVIDENCE.md` (`25a826e`) y este `GLOSSARY.md` (base `9841b65`, 386 líneas; R4 en `docs/cartucho-v1`)— y resuelven en la rama consolidada; el único pendiente es el merge a `main`, no la redacción.
- **Cambios:** cualquier término nuevo o cambio de definición exige (a) fuente d0 o documento hermano, (b) nivel de autoridad, (c) actualización del mapa §6 y del índice §7, (d) registro en el changelog. Sin recibo, el cambio queda **N/D**.

## Changelog

| Versión | Fecha | Cambio |
|---|---|---|
| **1.0.0** | 2026-12-10 | Primera redacción d4: 28 términos canónicos, 16 falsos amigos, mapa término→documento, sobre d0 y con enlaces a d1/d2/d3. Base `3458e93`; rama `docs/d4-glossary`. |
| **1.1.0** | 2026-12-10 | Ronda 2 (t53): D6-02 (hermanos commiteados y `EVIDENCE.md` existente), D6-03 (añadidos `G5a / Transporte`, `FUSED`, `SIMULATED`, `REA` y `proyección`; 33 términos), D6-04 (mapa reasignado a secciones reales de SSOT/SOP/README/EVIDENCE), acepción única de «cartucho» = conjunto versionado; objeto mono-canal separado. |
