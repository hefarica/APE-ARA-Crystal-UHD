# SSOT del cartucho/maestra — contrato normativo

**Versión:** 1.0.1 (corrección r2 D6-01/D6-02) · **Fecha:** 2026-12-10 · **Rama:** `docs/d1-ssot` (worktree `work/docs-wing/wt-d1`) · **Base:** `3458e937dc9fe713b8d428dbcd278a4b99902fa9` (`main`) · **Carril:** d1/t36 · **Autor:** policy-engineer · **Autoridad:** operador/capitán; este documento no sustituye al código ni al libro.

**Commit de referencia:** `@3458e93` para todo fichero presente en `main`; `@1807ada` para las fuentes de la rama `policy/s3-emission-guard` (G-03); `@bd001ee` para la rama de la APK 701 (G-04). Las fuentes de `work/` no son commits y se citan por ruta + ID de d0.

**Alcance.** Fija el contrato normativo de la **maestra/cartucho**: objetos, resolución por canal, perfiles/variantes/celdas/normas, cascada de códecs, entrega nativa y estados fail-closed, API read-only y autoridad de la evidencia. **No** es un runbook (d2), ni un README de entrada (d3), ni un índice de recibos (EVIDENCE, d5), ni el glosario canónico (d4): el apéndice C es solo una semilla.

**Ala documental (estado a 2026-12-10).** Correcciones: d1 `@7899269` (SSOT 1.0.1, este documento) · d2 `@7390cae` (`docs/cartucho/SOP.md`) · d3 `@500301b` (`docs/cartucho/README.md`) · d4 `@9841b65` (`docs/cartucho/GLOSSARY.md`, 386 líneas) · d5 `@25a826e` (`docs/cartucho/EVIDENCE.md`). Consolidado publicado en la rama `docs/cartucho-v1` (**sin pin de commit**: cada corrección editorial lo mueve). Los cinco están **escritos y commiteados en sus ramas**; **ninguno está fusionado en `main`**. Ese merge es el único estado pendiente del ala, no la redacción.

**Fuentes primarias.** `AGENTS.md` [DOC-01], `SOP.md` [DOC-03], `docs/CHANNEL-MASTER.md` [DOC-07], `docs/RESOLVE-APE.md` [DOC-09], `docs/QUALITY-DIRECTIVE.md` v1.3 [DOC-05], `docs/BRAIN-ADVICE-CONTRACT.md` [DOC-08], `docs/QUALITY-BRAIN.md` [DOC-06], `server/channel_master.py` [API-01], `server/channel_bridge.py` [API-02], `server/server.py` [API-08], `server/brain_advice.py` [API-07], `server/quality_brain.py` [API-03], `server/LAB-Maestro-v9.4.2.json` [API-09], `devices/unified-700/quality-master.json` [APK-02]. Inventario y lagunas: `work/docs-wing/d0/INVENTORY.md` y `sources.json` (t35/d0).

---

## 0 · Cómo leer este documento: citas y autoridad de evidencia

### 0.1 Convención de cita

Cada afirmación relevante cita **fuente + línea + commit**. Formato: `ruta:líneas @commit · [ID-d0]`. Para fuentes que solo viven en rama se indica `@commit (rama)` y **no** se presentan como disponibles en `main`. Los IDs `[DOC-xx]`, `[API-xx]`, `[APK-xx]`, `[MAT-xx]` remiten a `work/docs-wing/d0/sources.json`; el apéndice A resume los usados. Cuando no hay recibo se escribe **N/D** y se declara el motivo; la ausencia nunca se convierte en cero, en verde ni en «aplicado».

### 0.2 Niveles de autoridad de evidencia

| Nivel | Nombre | Qué es | Qué puede afirmar | Qué **no** puede afirmar | Referencia |
|---|---|---|---|---|---|
| **E0** | Configuración escrita | Norma, contrato, política, asset, esquema | obligación, prohibición, estructura declarada, intención | que algo ocurra o se aplique | `AGENTS.md:13-25`; d0 §1 (N0/N1) |
| **E1** | Prueba estática | Código, tests offline, gates de CI, parser en seco | comportamiento verificable en seco; contrato reproducible | device, VPS, red, píxeles | d0 §1 (N2); `AGENTS.md:44-52` |
| **E2** | Medición | HTTP/manifiesto/TS/`dumpsys`/facts de una sesión | hecho observado en un instante y su ámbito | calidad visual sostenida; aplicación de filtros | d0 §1 (N3/N4 sin óptica); `AGENTS.md:52` |
| **E3** | Recibo | Recibo de instalación/entrega o puerta óptica A7 con fotograma | resultado atestiguado en su ámbito (instalado, entregado, fotograma) | extrapolación a otro perfil/canal/sesión | `docs/QUALITY-DIRECTIVE.md:209-222` |

Reglas de autoridad:

1. **Jerarquía:** `E3 > E2 > E1 > E0` para el mismo hecho y ámbito. Una fuente de nivel superior y más reciente prevalece; si el conflicto no se resuelve, el resultado es **N/D**, no una media.
2. **No transitividad:** `E0` (escrito) + `E1` (test) no ascienden a `E2`; `E2` (HTTP 200) no asciende a `E3` ni a «filtro aplicado». «Recibir no es aplicar; escrito no es ejecutado; HTTP 200 no es fotograma» (`AGENTS.md:52`; `docs/QUALITY-DIRECTIVE.md:21,77`).
3. **Ámbito:** un recibo de instalación acredita instalación, no reproducción; un recibo óptico acredita el fotograma de esa sesión, no todo el catálogo.
4. **Negativo:** una medición `E2/E3` puede refutar una afirmación `E0` (p. ej., documentación que dice 692 frente a un recibo de instalación 700). La discrepancia se registra; no se «arregla» silenciosamente (§11).
5. **Puerta óptica:** sin A7 (fotograma congelado, misma fuente/perfil, tres ROIs y par nativo/candidato) el cierre es deuda, no cierre (`docs/QUALITY-DIRECTIVE.md:209-222`; `AGENTS.md:55-60`).

---

## 1 · Prohibición absoluta de listas: el canal es un objeto

**Norma (E0).** Ningún agente puede pedir, crear, importar o entregar listas de canales o proveedores al operador; ni una lista, ni una «entrada aislada», ni un «prueba esto en OTT». Si una tarea parece exigirlo, el agente **DEBE** detenerse y proponer el camino de objetos/API (`AGENTS.md:5-11` [DOC-01]; `SOP.md:185-187` [DOC-03]).

Consecuencias normativas:

- El canal se consume **como objeto** por la maestra (`server/channel_master.py`) y el servicio (`server/channel_bridge.py`) (`AGENTS.md:9`; `docs/CHANNEL-MASTER.md:5-13` [DOC-07]).
- La URL interna por canal es **mono-canal**: `/ape/ch/<token>.m3u8` con token HMAC-SHA256 y TTL 300 s, servida por el bridge; un token corresponde a un solo canal (`AGENTS.md:10`; `docs/CHANNEL-MASTER.md:55-62`; `server/channel_master.py:543-583` [API-01]).
- La lista interna `APE_LISTA_*_XTREAM.m3u8` es un **subproducto** del catálogo/JIT para el sistema; no es una entrega, no se le pide al operador y no se versiona con credenciales (`AGENTS.md:11`).
- El fragmento entregado tiene **un solo** `#EXTINF`; el catálogo interno es el único otro artefacto con `#EXTINF` y `tests/test-no-lists.py` falla si aparece otro emisor (`tests/test-no-lists.py:13-28,44-61` [N2]; `docs/CHANNEL-MASTER.md:72-76`).
- La API `/ape/ott/master/*` devuelve objetos/JSON; **no** renderiza listas (`tests/test-no-lists.py:51-55`; `server/server.py:279-346` [API-08]).

**Prohibición de entrega.** Este SSOT no autoriza publicar, empaquetar ni enviar listas al operador ni a un proveedor. La verificación es `python tests/test-no-lists.py` y `python tools/audit/verify-all.py` (`AGENTS.md:44`; `SOP.md:185-187`).

---

## 2 · Modelo de objetos

### 2.1 Definiciones normativas

| Objeto | Definición | Campos/características | Fuente |
|---|---|---|---|
| **Channel** | Canal sintonizable identificado por cuenta y `stream_id`; objeto de entrada de la maestra. | `id`, `account`, `stream_id`, `name`, `group`, `logo`, `tvg_id`; `as_obj()` no incluye URL. | `server/channel_master.py:97-110` [API-01] |
| **Variant** | Variante real leída de un manifiesto HLS; nunca inventada. | `idx`, `width`, `height`, `codec`, `bandwidth`, `fps`, `hdr`, `uri`, `codec_tier`. | `server/channel_master.py:80-94,362-394` [API-01] |
| **Profile** | Setting de calidad P0–P5.5 con pista de decodificación, FPS, clase, umbral, 7 etapas y 5 celdas de canvas. | `id`, `name`, `class`, `width`, `height`, `fps`, `threshold`, `stages`, `canvas`; `track` derivada. | `server/channel_master.py:114-133`; `server/LAB-Maestro-v9.4.2.json:145-158` [API-09] |
| **Gate** | Resultado tipado de una comprobación de entrega. | `id`, `status` ∈ `PASS/FAIL/N/D`, `reason`. | `server/channel_master.py:137-143` [API-01] |
| **Recipe** | Receta de entrega de un canal × perfil con gates honestos. | `channel`, `profile`, `source` ∈ `master/source_single/provider_ts/none`, `variant`, `track`, `veto`, `delivery_height`, `player_cap`, `headers`, `buffer`, `internal_url`, `gates`, `status` ∈ `ASSEMBLED/ASSEMBLED_FAIL`; `delivery.filters = not_applied`. | `server/channel_master.py:157-192,421-509` [API-01] |
| **Slot** | Perfil resuelto para un canal, con procedencia y marcas de defecto/premium/medición. | `profile`, `base`, `class`, `rule`, `premium`, `escalated`, `measured_height`, `default`. | `server/channel_master.py:232-261` [API-01] |
| **Cell** | Celda de raster perfil × objetivo (12×5) con criterio y estado. | `profile`, `objective`, `approval`, `comparator`, `raster`, `state`, `fallback`; hoy `state = NOT_VERIFIED` en 60/60. | `server/LAB-Maestro-v9.4.2.json:983-1524`; `docs/LAB-Celdas-Trazabilidad.json:2-10` [DOC-18] |
| **Norm** | Regla 9.5.1 de diseño/homologación (13). | `control`, `rule`, `base`; no es recibo de ejecución. | `server/LAB-Maestro-v9.4.2.json:1525-1591`; `docs/LAB-Normativa-9.5.1.json:2` [DOC-19] |
| **Cartridge / Maestra** | Conjunto versionado de objetos anterior (libro → JSON → asset/API), no una lista ni un playlist. | `ape.lab.master/1`, `version`, `counts`, `profiles`, `canvas_cells`, `norms_9_5_1`, `integrated`, `sources`; identidad por versión + sha256 del libro + conteos. | `server/LAB-Maestro-v9.4.2.json:2-12,145,983,1525,1592,2162-2173` [API-09] |

**Definición operativa.** «Maestra» es el ensamblador puro + contrato de objetos (`channel_master.py`); «cartucho» es el conjunto versionado que viaja y se publica (libro → `LAB-Maestro-v9.4.2.json` → asset `quality-master.json` → proyecciones API). Ninguno de los dos es una lista de canales (`AGENTS.md:9-11`; `docs/CHANNEL-MASTER.md:5-13,31-41`).

### 2.2 Cardinalidades e identidad

| Componente | Cardinalidad | Identidad/verificación | Fuente |
|---|---:|---|---|
| Perfiles | **12** | `P0, P0.5, P1, P1.5, P2, P2.5, P3, P3.5, P4, P4.5, P5, P5.5` | `server/channel_master.py:38-46`; `AGENTS.md:15` |
| Variantes de etapa | **84** | 12 × 7 (`L1_dnr`, `L2_deband`, `L3_deinterlace`, `L4_scale_to_canvas`, `L5_sharpen`, `L6_hdr_colorspace_dither`, `L7_memc`) | `AGENTS.md:16`; `server/LAB-Maestro-v9.4.2.json:4-12` |
| Celdas de raster | **60** | 12 × 5 objetivos (`7680×4320`, `5760×3240`, `3840×2160`, `2560×1440`, `1920×1080`) | `AGENTS.md:16`; `server/channel_master.py:55-56`; `server/LAB-Maestro-v9.4.2.json:4-12,983` |
| Normas 9.5.1 | **13** | `Normas_9.5.1` A4:A16; proyección `norms_9_5_1` | `server/LAB-Maestro-v9.4.2.json:1525-1591`; `docs/LAB-Normativa-9.5.1.json` |
| Cascada de códecs | **13 tiers** | `integrated.codec_cascade` | `server/LAB-Maestro-v9.4.2.json:1592-1711`; `docs/CHANNEL-MASTER.md:10` |
| Niveles premium | **9** | `integrated.premium_levels` (objetos de calidad; no son los 12 perfiles) | `server/LAB-Maestro-v9.4.2.json:1712-1821`; `AGENTS.md:16` |
| Decisiones documentales | **7** | `integrated.decisions` (no confundir con las 12 decisiones del asset APK, D-04) | `server/LAB-Maestro-v9.4.2.json:1822-1858`; d0 `INVENTORY.md:347` |
| Puertas | **7** | `integrated.gates` | `server/LAB-Maestro-v9.4.2.json:1859-` |

**Invariantes de identidad:**

- `LAB-Maestro-v9.4.2.json` **DEBE** declarar `schema = ape.lab.master/1`, `version = 9.4.2-integrated` y los conteos 12/84/60/13 (`server/LAB-Maestro-v9.4.2.json:2-12`).
- La procedencia **DEBE** conservar el sha256 del libro `4892103a…` en `sources[-1].sha256` (`server/LAB-Maestro-v9.4.2.json:2162-2173`; `docs/CHANNEL-MASTER.md:83,97-101`).
- Ningún otro artefacto puede declarar perfiles, etapas o normas por su cuenta; `master/align` **DEBE** devolver `document_aligned: true` y `codec_capacity.fits: 12` con cero gaps (`AGENTS.md:21,50`; `server/channel_bridge.py:599-606` [API-02]).
- Los objetos de canal expuestos por la API **NO DEBEN** llevar URL ni credenciales del proveedor (`AGENTS.md:25`; `server/channel_master.py:107-110`; `server/channel_bridge.py:249-256`).

---

## 3 · Resolución por canal (slot)

### 3.1 Precedencia normativa

Para cada canal sintonizado, el slot se resuelve en este orden **estricto** (`server/channel_master.py:232-261`):

1. **Altura medida del manifiesto** (`measured_height`) si existe: manda sobre el nombre y el grupo. Se mapea a `HEIGHT_SLOT`: ≥4320 → P0/8K; ≥2160 → P1/4K; ≥1080 → P3/FHD; ≥720 → P4/HD; ≥1 → P5/SD (`server/channel_master.py:71-72,243-250`).
2. Si no hay medición, **escalera de nombre+grupo** con `\b` (substring, nunca igualdad) en este orden: 8K/4320 → P0; 4K/UHD/2160 → P1; FHD/1080 → P3; HD/720 → P4; SD/480/360/240 → P5 (`server/channel_master.py:58-66,252-256`).
3. Si no hay coincidencia, **P3 por defecto**, declarado visiblemente con `default: true` y `class: sin_coincidencia`; nunca se presenta como medición (`server/channel_master.py:252,258-261`).
4. **Token premium** (DAZN/ESPN/SKY/HBO/UFC/NBA/F1/DISNEY/NETFLIX): sube **un escalón** mediante `ESCALATION` (`P5→P4`, `P4→P3`, `P3→P2`, `P2→P1`, `P1→P0`, `P0→P0`), y el slot declara `premium`, `base`, `escalated` (`server/channel_master.py:68-70,241-242,257-259`; `AGENTS.md:19`).
5. Los perfiles `.5` (6K emulado) son **elección explícita**; nunca se autoseleccionan (`server/channel_master.py:236-238`; `AGENTS.md:19`).

### 3.2 Propiedades exigibles

- **Determinismo:** mismo catálogo y mismos hechos ⇒ mismo slot. `master/slots` calcula un digest idempotente del mapa completo (`server/channel_bridge.py:488-528`; `docs/CHANNEL-MASTER.md:47,81`).
- **Trazabilidad:** el slot devuelve `rule`, `premium`, `measured_height`, `default`; `channel/<id>` incluye `selection.auto` y la procedencia (`server/channel_bridge.py:383-394`; `docs/CHANNEL-MASTER.md:50`).
- **Una fila por canal:** no se replican canales ni se «muestrea» un canal fijo; `matrix` por defecto reparte 10 canales del catálogo, un slot por canal (`server/channel_bridge.py:396-466`; `docs/CHANNEL-MASTER.md:51,84`).
- **Snapshot vs vivo:** el recibo de aceptación del 2026-12-09 midió **26.525 canales** con slot (P0 584 · P1 964 · P2 1.447 · P3 14.934 · P4 8.458 · P5 138), **2.642 premium** y digest `65e66e23a6da…` idéntico en dos llamadas (`docs/CHANNEL-MASTER.md:80-81`) — **E2, fecha 2026-12-09**. El conteo vivo de hoy es **N/D** hasta nueva medición; no se extrapola.
- **Fail-visible:** un canal sin datos medibles no obtiene un perfil «inventado»; la resolución por nombre es explícita y el probe de entrega decide después (§6).

---

## 4 · 12 perfiles, 84 variantes, 60 celdas, 13 normas

### 4.1 Perfiles P0–P5.5

La pista de decodificación y el FPS nominal son los de la tabla canónica del código; la clase HDR/SDR+RIGOR es la del LAB. El **canvas** del libro es referencia; la pista es lo que el perfil debe decodificar (`server/channel_master.py:36-46`; `server/LAB-Maestro-v9.4.2.json:145-158`).

| Perfil | Pista (decodificación) | FPS | Clase | Etapas | Celdas |
|---|---|---:|---|---:|---:|
| P0 | 7680×4320 | 30 | HDR (BT.2020/PQ) | 7 | 5 |
| P0.5 | 7680×4320 | 60 | HDR (BT.2020/PQ) | 7 | 5 |
| P1 | 3840×2160 | 60 | HDR (BT.2020/PQ) | 7 | 5 |
| P1.5 | 3840×2160 | 60 | HDR (BT.2020/PQ) | 7 | 5 |
| P2 | 3840×2160 | 30 | HDR (BT.2020/PQ) | 7 | 5 |
| P2.5 | 3840×2160 | 60 | HDR (BT.2020/PQ) | 7 | 5 |
| P3 | 1920×1080 | 60 | SDR (BT.709) + RIGOR v1 | 7 | 5 |
| P3.5 | 1920×1080 | 60 | SDR (BT.709) + RIGOR v1 | 7 | 5 |
| P4 | 1280×720 | 30 | SDR (BT.709) + RIGOR v1 | 7 | 5 |
| P4.5 | 1280×720 | 60 | SDR (BT.709) + RIGOR v1 | 7 | 5 |
| P5 | 854×480 | 30 | SDR (BT.709) + RIGOR v1 | 7 | 5 |
| P5.5 | 854×480 | 60 | SDR (BT.709) + RIGOR v1 | 7 | 5 |

Fuente: `server/channel_master.py:38-45` (pista/FPS) y `server/LAB-Maestro-v9.4.2.json:145-158` (clase/título/etapas); sumas verificadas por `master/state` y `master/align` (`server/channel_bridge.py:230-247,566-606`). El APK 700 embarca un asset compacto con estos mismos conteos (`devices/unified-700/quality-master.json:443-450`; `devices/unified-700/make-quality-master.py:340-357`).

### 4.2 Variantes L1–L7

Las **84 variantes** son 12 perfiles × 7 etapas. La etapa es una unidad de **referencia** de la cadena de calidad; no se declara aplicada en OTT (§6). Nombres y roles:

| Etapa | Rol |
|---|---|
| `L1_dnr` | L1 · Denoise (DNR OMEGA) |
| `L2_deband` | L2 · Deband |
| `L3_deinterlace` | L3 · Deinterlace |
| `L4_scale_to_canvas` | L4 · Escalado al canvas |
| `L5_sharpen` | L5 · Sharpen |
| `L6_hdr_colorspace_dither` | L6 · Color science + dither |
| `L7_memc` | L7 · MEMC (interpolación) |

Fuente: `server/LAB-Maestro-v9.4.2.json:145-158` (cada perfil con 7 `stages`), conteo `stage_variants = 84` (`:4-12`); `AGENTS.md:16`. Cada etapa conserva `filter` de referencia y `source` (`server/LAB-Maestro-v9.4.2.json:157-`); **el filtro no se ejecuta en OTT** (ver §6.4).

### 4.3 60 celdas de raster

**60 celdas** = 12 perfiles × 5 objetivos: 8K `7680×4320`, 6K `5760×3240`, 4K `3840×2160`, 1440p `2560×1440`, 1080p `1920×1080` (`server/channel_master.py:55-56`; `server/LAB-Maestro-v9.4.2.json:4-12,983`). Cada celda lleva `approval`, `comparator`, `raster`, `state`, `fallback`; el estado actual es **`NOT_VERIFIED` en 60/60** (`server/LAB-Maestro-v9.4.2.json:983-1524`; `docs/CHANNEL-MASTER.md:10`). Esto **NO** certifica la aplicación de un raster: es una matriz de criterios y estados, no un recibo (`SOP.md:181-183`).

### 4.4 13 normas 9.5.1

**13 normas** de diseño/homologación (`control`, `rule`, `base`), de `Fuente · lado corto ≤1080` a `Alcance de esta edición` (`server/LAB-Maestro-v9.4.2.json:1525-1591`; `docs/LAB-Normativa-9.5.1.json:2`). Su proyección en el repo es `docs/LAB-Normativa-9.5.1*.json`; son reglas (**E0**), no resultados de ensayo (`AGENTS.md:16`; d0 `INVENTORY.md:232`).

---

## 5 · Cascada de códecs y regla de no upscale

### 5.1 Orden y techo

**Norma (E0/E1).** La mejor variante real es la de mayor altura **≤** `min(track del perfil, cap del reproductor)`; nunca se escala hacia arriba. Orden de códec: H.265/HEVC (incluye Dolby Vision `dvh1/dvhe`) < AV1 < H.264; la selección desempata por altura, rango de códec, ancho de banda e índice de variante (`server/channel_master.py:38-54,406-414`; `AGENTS.md:18`).

- Cap del reproductor OTT: **3840×2160** (`PLAYER_CAP["ott"]`), por tanto P0/P0.5 decodifican como máximo 4K en OTT aunque su pista declarada sea 8K (`server/channel_master.py:47-48`; `AGENTS.md:18`).
- `ceil = min(profile.height, cap[1])`; candidatos `0 < height ≤ ceil`; si no hay candidato, **`ASSEMBLED_FAIL`**, no un fallback silencioso (`server/channel_master.py:406-414,490-496`).
- **Veto de pista:** `bl-video-track` lista las resoluciones **estrictamente superiores** a la pista del perfil, nunca la propia (`server/channel_master.py:397-403`; `docs/RESOLVE-APE.md:47-50` [DOC-09]).

### 5.2 Capacidad de códec

- La cascada tiene **13 tiers** con `tier`, `level`, `capacity` (`ancho×alto @ fps`); `capacity_check` busca un tier que cubra pista y fps del perfil y **expone el gap** si no existe (`server/channel_master.py:267-313`; `server/LAB-Maestro-v9.4.2.json:1592-1711`).
- `master/align` devuelve `codec_capacity.fits` y `gaps`; el gate exige **12/12** y cero gaps (`AGENTS.md:50`; `server/channel_bridge.py:566-606`).
- La comprobación es **declarativa** (capacidad del maestro contra pista), no una medición de encoder; un `fits` **no** prueba decodificación física (`server/channel_master.py:296-301`).

### 5.3 Prohibiciones

- **NO** se inventa una variante, altura, codec ni bandwidth ausentes del manifiesto (`server/channel_master.py:362-394`).
- **NO** se upscala ni se sirve una variante por encima del techo; **NO** se declara una calidad que el manifiesto no contiene (`AGENTS.md:18,24`).
- **NO** se usa el vocabulario de ajustes (`codec=hard,system,soft_vlc`) como atributo de canal: el vocabulario no está verificado (`docs/RESOLVE-APE.md:18-20,63`).

---

## 6 · Entrega nativa en OTT y estados fail-closed

### 6.1 Principio: los stages son referencia, no ejecución

**Norma (E0).** En OTT la entrega es **nativa**: se elige variante/perfil y se entrega; **no** se filtran píxeles, **no** se recodifica y **no** se proxya el medio. Los stages LAB son referencia y **nunca** se declaran aplicados: `delivery.filters = not_applied`; `hold_native` (`AGENTS.md:17`; `docs/QUALITY-DIRECTIVE.md:21,77`).

Evidencia de contrato/asset:

- `Recipe.delivery.filters = "not_applied"` (`server/channel_master.py:178-186`).
- `Bridge.state` publica `filters_applied: false` y `delivery: "native_ott"` (`server/channel_bridge.py:230-247`).
- `Bridge.alignment` publica `delivery: {filters: not_applied, source: native_ott}` y `document_aligned` por conteos (`server/channel_bridge.py:599-606`).
- Asset 700: `delivery.filters = not_applied`, `stages_are_reference = true`, `video_filter_emitted = false`, `vpp_phase = 1`, `real_filter_path = vpp_native_phase2 | own_player_omega` (`devices/unified-700/quality-master.json:453-471`; `devices/unified-700/make-quality-master.py:340-357`).
- El bridge no proxya medios ni reescribe módulos: el TS se pide al proveedor desde la IP del reproductor (`AGENTS.md:23`; `docs/CHANNEL-MASTER.md:5-13,62`).

### 6.2 Receta, gates y estados

| Concepto | Valores normativos | Fuente |
|---|---|---|
| `source` | `master` (variante de un master), `source_single` (media playlist), `provider_ts` (TS nativo), `none` | `server/channel_master.py:484-500` |
| `status` | `ASSEMBLED` o `ASSEMBLED_FAIL` | `server/channel_master.py:462,477-483,496-500` |
| Gate `manifest` | `PASS/FAIL/N/D` según variantes/segmentos | `server/channel_master.py:441-448,464-470,479-487` |
| Gate `segment` | `FAIL` con el HTTP medido | `server/channel_master.py:471-476` |
| Gate `ts` | `PASS/FAIL/N/D` | `server/channel_master.py:448-461,473-476` |
| Gate `track/height` | `N/D` cuando la geometría no se midió (TS) | `server/channel_master.py:454-455` |
| Gate `filters` | `PASS` con texto «not applied: delivery is native; LAB stages are reference only» | `server/channel_master.py:502` |
| Gate `headers/buffer` | `PASS` o `N/D` según se adjunten | `server/channel_master.py:503-506` |

**Fail-closed (E0, verificado E1).**

- Sin manifiesto ni TS ⇒ `ASSEMBLED_FAIL`; sin variante real ⇒ `ASSEMBLED_FAIL`; sin medición ⇒ `N/D`; prohibido el fallback silencioso (`AGENTS.md:23-24`; `docs/CHANNEL-MASTER.md:39-40`).
- El fragmento del bridge **no se sirve** si la receta no está `ASSEMBLED`; devuelve `503 assembly failed` (`server/channel_bridge.py:608-628`).
- Las pruebas cubren ambos caminos: `tests/test-channel-master.py:100-107,128,232`; `tests/test-channel-bridge.py:177,205,247` [N2].

### 6.3 Entrega `provider_ts`

Si el primer segmento de la cadena HLS responde 4xx y el endpoint TS del mismo canal responde 200 MPEG-TS, la entrega es `provider_ts`: altura **`N/D`** (no medida), **sin** `video-track`/`bl-video-track`, con `#EXTHTTP`, y el TS se pide desde la IP del reproductor (`AGENTS.md:23`; `docs/CHANNEL-MASTER.md:39,62`; `server/channel_master.py:441-463,521-527`). Si tampoco hay TS ⇒ `ASSEMBLED_FAIL` (`AGENTS.md:23-24`). La aceptación 2026-12-09 midió 10/10 `provider_ts` en dos corridas (E2, snapshot; `docs/CHANNEL-MASTER.md:84`), **no** una garantía permanente.

### 6.4 Forma del fragmento y etiquetas muertas

- **Mono-canal:** exactamente **1** `#EXTINF`; el header `#EXTM3U` es opcional según el constructor (`header=True/False`) — el resolver de producción lo omite; el fragmento del bridge lo incluye (`server/channel_master.py:512-531`; `server/channel_bridge.py:628`; `docs/RESOLVE-APE.md:52-66`; `docs/CHANNEL-MASTER.md:60`).
- **Atributos:** `video-track="<pista>"` y `bl-video-track="<veto>"` en HLS; el TS no los declara (`server/channel_master.py:521-527`). Sin atributo `codec` por canal (`docs/RESOLVE-APE.md:63`).
- **Cabeceras:** `#EXTHTTP:{...}` mínimo; `EXTVLCOPT` solo las claves HTTP medidas (`http-user-agent`, `http-referrer`, `http-origin`; el parser admite además `sub-file`) (`vps/production_mirror/resolve.php:128-136` [API-?]; `devices/unified-700/quality-master.json:456-467`).
- **Etiqueta muerta:** `#EXTVLCOPT:video-filter` y `#KODIPROP` **NO DEBEN** emitirse hacia OTT. OTT 1.7.6.1 descarta la primera en el parser (lista blanca de 4 claves) y la segunda es lista cerrada; la cadena `vlcopt.video-filter` queda **solo** como referencia de dialecto del LAB v9.5.0, no como entrega (`docs/QUALITY-DIRECTIVE.md:138-170`; `AGENTS.md:17`). La referencia no se ejecuta ni se traduce a opciones arbitrarias.
- **Aviso de autoridad:** la mera presencia de `#EXTHTTP`/`EXTVLCOPT` en un fragmento es **E1/E2** de transporte; no acredita que OTT las envíe ni que el player aplique algo (ver §8).

---

## 7 · API read-only

### 7.1 Prefijo `/ape/ott/master/*`

El servidor enruta el prefijo al bridge por loopback, con token interno; el cliente usa un **token de lectura** `Bearer` (`server/server.py:279-281,329-346` [API-08]). Sin auth ⇒ `404 Not found`; bridge caído o respuesta >256 KB ⇒ `503` (`server/server.py:331-336,343-346`).

| Ruta | Devuelve | Fuente |
|---|---|---|
| `GET /ape/ott/master/state` | cuentas ok/error, canales, perfiles, conteos LAB, sync, `filters_applied:false`, `delivery:native_ott` | `server/channel_bridge.py:230-247` |
| `GET /ape/ott/master/slots` | mapa completo de canales→slot, conteos por perfil, premium, digest idempotente, settings, muestra | `server/channel_bridge.py:488-528` |
| `GET /ape/ott/master/profiles` | 12 settings con 84 variantes, 60 celdas, escalera, premium, versión/procedencia del LAB, integrados (códec, premium, decisiones, puertas) | `server/channel_bridge.py:530-564` |
| `GET /ape/ott/master/channels?offset&limit` | objetos canal sin URL (paginado) | `server/channel_bridge.py:249-256` |
| `GET /ape/ott/master/channel/<id>` | receta + probe + `selection`; `?p=` fija perfil | `server/channel_bridge.py:383-394` |
| `GET /ape/ott/master/matrix?ids&profiles` | matriz canal×perfil; por defecto 10 canales repartidos, un slot por canal | `server/channel_bridge.py:396-466` |
| `GET /ape/ott/master/token/<id>` | URL interna mono-canal con el slot; TTL 300 s | `server/channel_bridge.py:468-486` |
| `GET /ape/ott/master/align` | recibo de alineación: versión/procedencia/conteos, digests, slots, capacidad de códec, `delivery` | `server/channel_bridge.py:566-606` |

Documentación contractual y acceptación: `docs/CHANNEL-MASTER.md:44-53,78-95`; `AGENTS.md:29-36`. Las respuestas **NO DEBEN** contener URL/host del proveedor, cuentas ni credenciales; `channel_recipe` enmascara cabeceras y `channels` usa `as_obj()` sin URL (`server/channel_bridge.py:383-394,249-256`; `AGENTS.md:25`).

**Endpoint de fragmento (bridge):** `GET /ape/ch/<token>.m3u8` se sirve **antes** de la auth local del bridge y valida el token HMAC; un token inválido/caducado ⇒ `403`, canal desconocido ⇒ `404`, assembly fallido ⇒ `503` (`server/channel_bridge.py:657-696,698-704`). No es un endpoint `/master/*`, pero forma parte del contrato de entrega.

**Códigos del bridge:** `401` sin token local en rutas internas; `403/404/503` de token/canal/assembly; `400` petición inválida; `503` fallo inesperado (`server/channel_bridge.py:665-696`). El `master/*` del servidor propaga el status del bridge (`server/server.py:344`).

### 7.2 `GET /ape/ott/brain/advice` (device-scoped)

Ruta read-only, **solo** credencial de instalación AURE + `X-APE-Device-ID` que coincida exactamente con su scope; GET, sin query; el token de operador/lectura/escritura/agente recibe `404` (`server/server.py:356-371`; `docs/BRAIN-ADVICE-CONTRACT.md:87-99`).

| Situación | Código | Cuerpo |
|---|---|---|
| Credencial ausente/incorrecta, scope `owner`, header ausente/distinto, query, método ≠ GET | `404` | `Not found` (texto) |
| Dispositivo válido sin publicación | `404` | `ape.brain.advice.nodata/1`, `reason=NO_PUBLICATION` |
| Dispositivo válido con publicación caducada | `404` | `ape.brain.advice.nodata/1`, `reason=STALE` |
| Fichero ilegible, corrupto, alterado o de otro dispositivo | `503` | `Advice unavailable` |
| Directiva fresca | `200` | `ape.brain.advice.receipt/1` |

Fuente: `docs/BRAIN-ADVICE-CONTRACT.md:101-107`; implementación `server/server.py:356-371`, `server/brain_advice.py:345-407` [API-07]. El `200` es una **proyección cerrada** (no expone hechos, cuentas, canales, URLs ni credenciales); `settings` solo app-level; `effect` declara `policy_deltas=NOT_WRITTEN`, `system_settings=false`, `vpp_phase=1`, flag por defecto 0 (`docs/BRAIN-ADVICE-CONTRACT.md:109-139`; `server/brain_advice.py:305-327,365-407`).

**Frontera del cerebro (E0).** No escribe `policy_deltas` ni ajustes de sistema; la fase 2 VPP está documentada **no implementada** y un flag distinto de `0` falla (`server/brain_advice.py:80-84,410-415`; `docs/QUALITY-BRAIN.md:134-149`; `docs/BRAIN-ADVICE-CONTRACT.md:12-46,162-191`). Las 9 claves app-level salen de `quality_brain.SETTINGS_ALLOWLIST` (`server/quality_brain.py:24-38`; `server/brain_advice.py:67-116`), y las claves `pq_*`, `ai_*`, `aipq_*`, `aisr_*`, `com.amazon.tv.*`, `match_content_frame_rate`, `hdr_conversion_mode` están prohibidas (`server/brain_advice.py:69-78,107-114`).

**Lectura de la respuesta:** `200` solo con `state=FRESH`; `404`/`503` significan **N/D**, no «aplicar defaults»; el consumidor conserva la última configuración app válida y declara `advice_state="N/D"` (`docs/BRAIN-ADVICE-CONTRACT.md:141-160`). Un `200` **no** acredita que el device haya consultado ni aplicado: eso requiere E2/E3 del consumidor (deuda T5-B1, §11).

### 7.3 Qué NO hace la API

- No renderiza listas ni sirve catálogos multi-canal al operador (`tests/test-no-lists.py:51-61`).
- No proxya medios, no recodifica y no aplica filtros (`AGENTS.md:17,23`; `docs/CHANNEL-MASTER.md:12,62`).
- No escribe ajustes de sistema ni `policy_deltas` (`AGENTS.md:39`; `docs/QUALITY-BRAIN.md:141-149`).
- No garantiza estado vivo por el hecho de responder `200`: `master/state` es una foto del bridge, y `state`/`align` declaran `filters_applied:false`/`not_applied` (`server/channel_bridge.py:230-247,599-606`; §8).

---

## 8 · Autoridad de evidencia aplicada al cartucho

| Afirmación típica | Nivel mínimo exigible | Fuente/ejemplo | No autoriza |
|---|---|---|---|
| «El contrato exige 12/84/60/13» | E0 | `AGENTS.md:15-16`; `server/LAB-Maestro-v9.4.2.json:4-12` | nada ejecutado |
| «El ensamblador selecciona sin upscale y falla cerrado» | E1 | `server/channel_master.py:406-414,490-496`; tests | device/VPS |
| «`master/slots` mapeó 26.525 canales el 2026-12-09» | E2 (fecha y ámbito) | `docs/CHANNEL-MASTER.md:80-81` | conteo vivo hoy |
| «El bridge sirvió `provider_ts` en una corrida» | E2 | `docs/CHANNEL-MASTER.md:84` | calidad visual o aplicación sostenida |
| «La APK 700 está instalada in-place» | E3 (recibo de instalación) | `work/verify-t4/captain-install-700.json` [APK-07]; d0 `INVENTORY.md:344` | que OTT use la médula o aplique filtros |
| «El filtro X está aplicado en OTT» | **E3 óptico A7** | `docs/QUALITY-DIRECTIVE.md:209-222` | — (hoy N/D) |
| «El device consultó `/brain/advice`» | E2/E3 del consumidor | deuda T5-B1 (`INVENTORY.md:346`) | aplicación de settings |
| «La LIGHT servida es proyección pura» | E2/E3; hoy N/D | D-06 (`INVENTORY.md:349`) | — |

**Reglas de redacción para d2/d3/d4/d5:** cada tabla de estado lleva **fecha**, **nivel** y **ámbito**; las afirmaciones sin recibo se marcan `N/D` con motivo; los estados «vivo» de VPS/device solo se citan si provienen de un recibo identificado; nunca se promociona un `PASS` de CI a «instalado» ni un `200` a «aplicado» (`SOP.md:120,164`; `AGENTS.md:52`).

---

## 9 · SSOT del libro y proceso libro → JSON → tests → deploy

### 9.1 Identidad del libro

- Libro: **`APE - Maestro integrado de calidad sintética`**, **43 hojas**, sha256 **`4892103a2cbdd26cce8c1140def48e6690472f5a11496ca38bfb987c408f2aa8`**; es la fuente única de la capa de calidad (`docs/CHANNEL-MASTER.md:83,97-99`; `server/LAB-Maestro-v9.4.2.json:2162-2173`; `AGENTS.md:21`).
- Proyección versionada: `server/LAB-Maestro-v9.4.2.json`, `schema ape.lab.master/1`, `version 9.4.2-integrated`, conteos 12/84/60/13, 13 tiers de códec, 9 niveles premium, 7 decisiones y 7 puertas (`server/LAB-Maestro-v9.4.2.json:2-12,1592-1859`; `docs/CHANNEL-MASTER.md:10,99`).
- El asset APK 700 `devices/unified-700/quality-master.json` es un **derivado compacto** con los mismos conteos y `delivery.filters=not_applied`; `make-quality-master.py --check` falla si deriva de la SSOT o del cerebro (`devices/unified-700/README.md:11`; `devices/unified-700/quality-master.json:443-471`; `AGENTS.md:51`).

### 9.2 Proceso obligatorio de cambio

Cualquier cambio de perfiles, etapas, normas, cascada de códecs o niveles premium **DEBE** seguir este orden, sin atajos (`AGENTS.md:21`; `docs/CHANNEL-MASTER.md:97-101`; `SOP.md:112-131`):

1. **Libro** — modificar el libro (fuente única) y registrar su nuevo sha256.
2. **JSON** — regenerar `server/LAB-Maestro-v9.4.2.json` desde el libro; no editar el JSON a mano.
3. **Tests de integridad** — ejecutar como mínimo `python tests/test-normativa-operativa.py`, `python tests/test-channel-master.py`, `python tests/test-channel-bridge.py`, `python tests/test-no-lists.py` y `python tools/audit/verify-all.py`; el PASS de un test **no** es certificación física (`SOP.md:164`; `AGENTS.md:44-50`; `.github/workflows/ape-full-audit.yml:24-27`).
4. **Alineación** — `GET /ape/ott/master/align` debe devolver `document_aligned: true`, `codec_capacity.fits: 12` y cero `gaps`; si falta, libro y despliegue no están alineados (`AGENTS.md:50`; `server/channel_bridge.py:566-606`).
5. **Despliegue autorizado** — solo por la vía sancionada (CI/reconciliador autorizado; nunca sustituir JIT/PHP/GRAIN-X por error), con autorización y recibo; `api-release.yml` verifica y empaqueta, `ape-full-audit.yml` audita, pero **un PASS no significa instalación** (`SOP.md:112-131`; `.github/workflows/api-release.yml:1-51`; `.github/workflows/ape-full-audit.yml:1-33`).

### 9.3 Cambios prohibidos

- Editar `LAB-Maestro-v9.4.2.json` sin pasar por el libro o sin actualizar el sha256 de procedencia (`AGENTS.md:21`; `docs/CHANNEL-MASTER.md:99`).
- Declarar perfiles/etapas/normas desde otro artefacto o desde una lista (`docs/CHANNEL-MASTER.md:99`; `AGENTS.md:9-11`).
- Omitir `align` o presentar un `fits` declarativo como decodificación medida (`server/channel_master.py:296-301`; §5.2).
- Publicar/instalar el asset o la APK sin autorización explícita del operador (`AGENTS.md:51`; §11).

---

## 10 · Propiedad y control de cambios

| Activo | Dueño operativo | Cambios permitidos | Gate mínimo |
|---|---|---|---|
| Libro de calidad (SSOT) | operador/capitán | solo por el proceso §9.2, conservando sha256 | libro + JSON + tests + `align` |
| `server/LAB-Maestro-v9.4.2.json` | server-engineer | regeneración desde el libro | `--check`/tests + diff revisado |
| `server/channel_master.py`, `channel_bridge.py` | server-engineer | contrato de objetos, resolución, gates | tests maestra/bridge + `test-no-lists` |
| `server/server.py`, `brain_advice.py`, `quality_brain.py` | server-engineer | rutas read-only, allowlist, frescura | tests API/brain + `verify-all` |
| Asset APK 700 y `make-quality-master.py` | apk-engineer | derivado reproducible; sin cambiar la SSOT | `--check` + `verify-700.py`; instalación solo con autorización |
| Contrato tipado/política/decision (s5/s8) | policy-engineer | política versionada, esquema, validador | `--check` + tests; **hoy en rama, no en `main`** (G-03) |
| `docs/cartucho/SSOT.md` (este documento) | policy-engineer (d1) | correcciones con fuente/hash/nivel | revisión capitán; sin push directo a `main` |
| README (d3), SOP (d2), GLOSARIO (d4) y EVIDENCE (d5) | d3/d2/d4/d5 | solo tras este SSOT y con referencias estables; correcciones commiteadas (d3 `500301b`, d2 `7390cae`, d4 `9841b65`, d5 `25a826e`) | revisión capitán/operador; pendiente solo el merge a `main` |

**Reglas de cambio:**

- Todo cambio **DEBE** ser auditable: commit descriptivo, diff revisado, tests ejecutados, sin credenciales ni material privado (`SOP.md:116-120`).
- No se aceptan «arreglos» que cambien semántica sin actualizar la versión de la política/libro y sin registrar la fuente.
- Las contradicciones entre fuentes se resuelven por §0.2; si no, **N/D** y deuda declarada.
- Este SSOT **NO** autoriza instalar, publicar, promover a `stable`, escribir en el device, tocar OTT/VPP ni desplegar. Cualquier instalación exige autorización explícita del operador y conserva identidad/firma (`AGENTS.md:51`).

---

## 11 · Discrepancias abiertas y deudas (con procedencia; no se corrigen aquí)

Se conservan porque afectan a lo que el cartucho puede afirmar. Fuente: d0 `INVENTORY.md:340-365`; cada fila cita su evidencia. Las discrepancias de fuentes no se resuelven aquí; las lagunas documentales cerradas por el ala se anotan al final de la sección.

| ID | Severidad | Hallazgo | Evidencia | Nivel | Estado en este SSOT |
|---|---|---|---|---|---|
| D-01 / G-07 | medium | README del repo y `SSOT.md` declaran APK 692 instalada; el recibo de instalación del 2026-12-09 17:09:07 mide **700** (`c1702e8c…`) in-place. | `README.md:38`; `SSOT.md:95`; `work/verify-t4/captain-install-700.json` [APK-07]; d0 `INVENTORY.md:344,363` | E3 vs E0 | Discrepancia declarada; este SSOT usa **700 instalada (E3)** y no reescribe README/SSOT. |
| D-08 | medium | `devices/unified-700/README.md:3` dice «Candidato no instalado y no publicado» pese a la instalación medida. | `devices/unified-700/README.md:3-6`; APK-07; d0 `INVENTORY.md:351` | E0 vs E3 | Se cita el texto y el recibo; no se edita el README del build (d3). |
| D-02 | high | `docs/QUALITY-BRAIN.md` §6 declara SLOs (4xx/5xx 100%, 2 reintentos+1 failover, recuperación ≤3 s) que t5 midió como no cumplidos; t5-B3 añade 7/12 decisiones inertes. | `docs/QUALITY-BRAIN.md:151-156`; d0 `INVENTORY.md:345` | E0 vs E2 | Deuda abierta; no se usa como garantía del cartucho. |
| D-03 / T5-B1 | high | BRAIN-ADVICE y el asset 700 asumen consumo por device; t5 midió que el device no consulta `/ape/ott/brain/advice` y AgentService no se declara. | `docs/BRAIN-ADVICE-CONTRACT.md:141-160`; d0 `INVENTORY.md:346` | E0 vs E2 | El contrato HTTP se documenta; **consumo/aplicación = N/D**. |
| D-04 | medium | El asset `quality-master.json` cuenta `decisions: 12`; el LAB `integrated.decisions` son 7. Son objetos distintos con el mismo nombre. | `devices/unified-700/quality-master.json:443-450`; `server/LAB-Maestro-v9.4.2.json:1822-1858`; d0 `INVENTORY.md:347` | E0 | Se distinguen explícitamente; no se igualan. |
| D-06 | low | La LIGHT servida no es proyección pura de su origen (1 línea distinta por canal); `tpl` queda N/D en LIGHT. | d0 `INVENTORY.md:349` (PRJ-04/05) | E2/N-D | Fuera del contrato de objetos; se declara N/D para proyección. |
| D-07 / T-01 | low | El croma del Excel está coaccionado a fracción de día; el LAB conserva la intención textual. El contrato s5 lo marca `unsupported`, no se adivina. | d0 `INVENTORY.md:350`; MAT-03/MAT-10; `work/visual-policy/matrix/REPORT.md` T-01 | E0/E1 | Se cita como deuda; **NO** se normaliza a `04:04:04`. |
| G-03 | high | El contrato tipado s5, la política 1.0.0, el motor s8 y sus docs viven en `policy/s3-emission-guard` (`1807ada`), no en `main`; `main` no puede citarlos por ruta estable. | d0 `INVENTORY.md:359`; MAT-09..15; API-10/11 | E1/E2 | Se citan como rama; no se presentan como main. |
| G-04 | high | APK 701 construida en `fix/t5-b1-agent-service-701` (`@bd001ee`), no instalada/publicada; el device sigue en 700 con T5-B1 abierto. | d0 `INVENTORY.md:360`; APK-12/13 | E2/E1 | Se declara construida, no instalada; efecto N/D. |
| G-06 | high | **Estado vigente:** baseline `@ab8a744` (r2/activation) **desplegada** el 2026-12-10T02:46:25Z bajo `docs/EXCEPCION-A0-2026-12-09.md` (r2/activation `@ab8a744`); recibo `at=20261210T024617Z` con `gate_before/after=PASS`, `headers=3/3`, `latency_ms=100`, `F5 PASS 3/3`, `F6/optical=N/D`, `rolled_back=null`, `status=N/D` por F6; aceptada, no se revierte. Candidata `@4ecfb3a` (t35) **no desplegada**. El `ROLLED_BACK` es el intento **histórico** R2/t26 (`work/a0/vps-projection-activation.json`, sha256 `137bae8f…`, F3), no el estado actual. | `work/a0/vps-activation-2026-12-10T0246Z.json` (sha256 `81325bcc…`); `work/a0/REGISTER.md:133-140` (R7); `EV-17`…`EV-19` (d5 `@25a826e`); recibo histórico `work/a0/vps-projection-activation.json` | E3 (recibo); F6 N/D | Baseline desplegada, sin rollback; F6 N/D. Se distinguen los dos hechos y no se invierte la decisión A0. |

**Lagunas documentales cerradas por el ala (escritas, no fusionadas).** G-01 queda cubierta por d1–d5 (`SSOT.md`, `SOP.md`, `README.md`, `GLOSSARY.md`, `EVIDENCE.md` escritos y commiteados); G-05 por d4 (`GLOSSARY.md`, `9841b65`, 386 líneas; incluye `G5a/Transporte`, `FUSED`, `SIMULATED`, `REA`); G-08 por d5 (`EVIDENCE.md`, `25a826e`). El único pendiente es el merge a `main`, no la redacción ni el commit.

**Regla:** estas filas no son «verdades del cartucho»; son el estado de las fuentes. Cualquier lector que necesite una decisión operativa **DEBE** escalar al operador/capitán y no convertir una discrepancia en una promesa.

---

## Apéndice A · Índice de fuentes citadas

IDs y hashes completos: `work/docs-wing/d0/sources.json` (t35/d0). Commit base de fuentes presentes: `3458e93`; rama de fuentes G-03: `1807ada` (`policy/s3-emission-guard`).

| ID | Fuente | SHA-256 (corto) | Nivel d0 | Uso aquí |
|---|---|---|---|---|
| DOC-01 | `AGENTS.md` | `3b5b1ea68392a857…` | N0 | reglas, contrato, API, verificación |
| DOC-03 | `SOP.md` | `dda9b43203f9d3c7…` | N0 | doctrina de canales, despliegue, pruebas |
| DOC-05 | `docs/QUALITY-DIRECTIVE.md` | `35438adc3e6360ea…` | N0 | D2, puerta óptica, evidencia |
| DOC-06 | `docs/QUALITY-BRAIN.md` | `4554ef2f86a3ab6f…` | N0 | frontera y API del cerebro |
| DOC-07 | `docs/CHANNEL-MASTER.md` | `a55fd44672a980e1…` | N0 | objetos, API, token, aceptación, SSOT del libro |
| DOC-08 | `docs/BRAIN-ADVICE-CONTRACT.md` | `022d1e58d37dd6ce…` | N0 | contrato HTTP, 200/404/503, consumidor |
| DOC-09 | `docs/RESOLVE-APE.md` | `c6f21882d94facef…` | N0 | fragmento, veto, límites |
| DOC-18 | `docs/LAB-Celdas-Trazabilidad.json` | `7775af4e60c36c85…` | N1 | 60 celdas/estados |
| DOC-19 | `docs/LAB-Normativa-9.5.1.json` | `97b5ee91b0fa107a…` | N1 | 13 normas |
| API-01 | `server/channel_master.py` | `58fe4e0318bd2596…` | N2 | objetos, resolución, cascada, fragmento, token |
| API-02 | `server/channel_bridge.py` | `4a183e2828a7312d…` | N2 | API, slots, profiles, align, fragmento |
| API-03 | `server/quality_brain.py` | `02dcd78b694810dc…` | N2 | decisiones y allowlist |
| API-07 | `server/brain_advice.py` | `f4b0678eb38bcc22…` | N2 | publicación, receipt, N/D, fase 2 |
| API-08 | `server/server.py` | `53fa8b87cb253651…` | N2 | rutas, auth, proxy, advice |
| API-09 | `server/LAB-Maestro-v9.4.2.json` | `85100583d1ef485e…` | N1 | conteos, perfiles, etapas, celdas, normas, libro (árbol CRLF; blob Git LF `5adabf58…`) |
| APK-02 | `devices/unified-700/quality-master.json` | `41040d337ad88343…` | N1 | asset 700, delivery, counts |
| APK-06 | `devices/unified-700/README.md` | `8c1f0cd02cbcba17…` | N0 | receta del build 700 (y D-08) |
| APK-07 | `work/verify-t4/captain-install-700.json` | — | N4 | recibo de instalación 700 |
| MAT-03 | `work/visual-policy/matrix/matrix.json` | `ee35035444237166…` | N3 | matriz REA 290 filas (fuera de main) |
| MAT-09 | `config/Quality-Directive-Policy.v1.json` (rama) | `44e7bc60… (git)` | N1 | política 1.0.0 (G-03) |
| MAT-06/16 | `work/visual-policy/evidence/s5|s8/README.md` | `80c7ee79…` / `ca07a5c4…` | N3 | evidencia de contrato/decisión |
| d2 | `docs/cartucho/SOP.md` (rama `docs/d2-sop`) | `9b3634fb…` | N0 | runbook hermano, base `@7390cae`; R2 alineado en `docs/cartucho-v1`, no fusionado |
| d3 | `docs/cartucho/README.md` (rama `docs/d3-readme`) | `e54cdfcd…` | N0 | entrada hermana, base `@500301b`; normalización/R4 en `docs/cartucho-v1`, no fusionada |
| d4 | `docs/cartucho/GLOSSARY.md` (rama `docs/d4-glossary`) | `94b59aa8…` | N0 | glosario canónico (G-05, 386 líneas), corregido y commiteado `@9841b65`, no fusionado |
| d5 | `docs/cartucho/EVIDENCE.md` (rama `docs/d5-evidence`) | `42bc245b…` | N1 | índice de evidencia (G-08), corregido y commiteado `@25a826e`, no fusionado |

## Apéndice B · Tabla rápida de códigos HTTP

| Superficie | 200 | 404 | 503 | Otros |
|---|---|---|---|---|
| `/ape/ott/master/*` | JSON del bridge | sin/invalid auth; ruta desconocida | bridge caído, respuesta >256 KB | status del bridge propagado |
| `/ape/ch/<token>.m3u8` | fragmento mono-canal | canal desconocido | assembly fallido / clave no disponible | `403` token inválido/caducado; `401` auth local en rutas internas |
| `/ape/ott/brain/advice` | receipt `FRESH` | auth/scope/device, sin publicación, caducada | fichero ilegible/corrupto/ajeno | — |
| `/ape/ott/brain/state|budget` | JSON del cerebro | sin auth / sin estado | estado ilegible | — |
| `/ape/ott/osd-health` | readiness `ready:true`, `playback_verified:false` | — | — | — |

Fuente: `server/server.py:272-371`; `server/channel_bridge.py:657-696`; `docs/BRAIN-ADVICE-CONTRACT.md:101-107`; `docs/CHANNEL-MASTER.md:44-53`.

## Apéndice C · Términos operativos (semilla; el GLOSARIO canónico es d4 `9841b65`)

| Término | Definición normativa | Fuente |
|---|---|---|
| **Maestra** | Ensamblador puro de canal×perfil y su contrato de objetos. | `server/channel_master.py`; `docs/CHANNEL-MASTER.md:5-13` |
| **Cartucho** | Conjunto versionado libro→JSON→asset/API; no es lista ni playlist. | §2.1; `AGENTS.md:9-11` |
| **Slot** | Perfil resuelto para un canal con su procedencia. | §3; `server/channel_master.py:232-261` |
| **Variante** | Fila real de un manifiesto HLS (resolución/códec/bandwidth). | `server/channel_master.py:80-94` |
| **Celda** | Perfil×objetivo de raster (12×5) con estado; hoy `NOT_VERIFIED`. | §4.3 |
| **Norma 9.5.1** | Regla de diseño/homologación (13); no recibo. | §4.4 |
| **`provider_ts`** | Entrega TS nativa cuando HLS no es reproducible y el TS responde 200; altura N/D. | §6.3 |
| **`ASSEMBLED_FAIL`** | Ensamblaje imposible por falta de manifiesto/variante/TS; sin fallback. | §6.2 |
| **`NOT_VERIFIED`** | Estado declarado sin recibo; no es PASS ni FAIL. | §4.3; `server/LAB-Maestro-v9.4.2.json` |
| **N/D** | Dato no medido o no disponible; nunca cero ni verde. | §0.2; `AGENTS.md:24,52` |
| **E0–E3** | Niveles de autoridad de evidencia | §0.2 |
| **`hold_native`** | Entrega sin filtros; OTT conserva su pipeline nativo. | §6.1 |
| **`video-filter`** | Cadena libavfilter de referencia; no se emite a OTT. | §6.4; `docs/QUALITY-DIRECTIVE.md:138-170` |

---

## Changelog de este documento

| Versión | Fecha | Cambio |
|---|---|---|
| **1.0.1** | 2026-12-10 | Corrección r2 de d6: (a) G-06 declara la baseline `@ab8a744` desplegada el 2026-12-10T02:46:25Z con gate PASS, headers 3/3, F5 PASS 3/3, F6 N/D y sin rollback, y separa el `ROLLED_BACK` histórico de R2/t26; (b) hermanos d1–d5 escritos y commiteados, G-01/G-05/G-08 cerradas por el ala y GLOSARIO atribuido a d4. |
| **1.0.0** | 2026-12-10 | Primera redacción d1: contrato de objetos, resolución, conteos, cascada, entrega/fail-closed, API, niveles E0–E3, SSOT del libro, propiedad/cambios y discrepancias con procedencia. Base `3458e93`; rama `docs/d1-ssot`. |

**Estado de verificación de este documento:** normas y conteos citados contra `3458e93`; cifras de aceptación de 2026-12-09 marcadas como E2 snapshot; discrepancias con d0 `INVENTORY.md:340-365`; sin credenciales ni URLs de proveedor. Los puntos sin recibo se declaran N/D y no se cierran aquí.
