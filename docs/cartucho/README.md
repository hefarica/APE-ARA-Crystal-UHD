# README del cartucho/maestra

| Campo | Valor |
|---|---|
| Documento | `docs/cartucho/README.md` — d3 (t37) |
| Versión | 1.0.0 · **corte 2026-12-10** |
| Rama | `docs/d3-readme` (aislada; **no** toca `main`) |
| Base | `main` = `3458e93`; inventario d0 = **101 fuentes** (`work/docs-wing/d0/INVENTORY.md`, `sources.json`) |
| Autoridad | **SSOT del cartucho (d1)**. Este README no la sustituye: la enlaza y la resume |
| Estado | Puerta de entrada. Las cinco piezas están escritas y commiteadas en sus ramas; ninguna fusionada en `main` (§6.2) |

> **Regla de la casa.** Recibir no es aplicar; escrito no es ejecutado; HTTP 200 no es fotograma; **N/D no es verde**. Cada afirmación se cita con `[ID]` del inventario d0, hash y nivel N0–N4 ([DOC-01]; d0 §1). Lo no medido se declara **N/D**.

> **Nota de rama.** Este README vive en `docs/d3-readme` (base `44e2fd6`; corrección `500301b`). Los cinco hermanos están escritos y commiteados en sus ramas (d1 `7899269`, d2 `7390cae`, d3 `500301b`, d4 `9841b65` — 386 líneas —, d5 `25a826e`); consolidado en la rama `docs/cartucho-v1` (**sin pin de commit**); ninguno fusionado en `main`. Los enlaces `./SSOT.md`, `./SOP.md`, `./GLOSSARY.md` y `./EVIDENCE.md` resuelven en esta rama; hasta el merge usa los respaldos de §6.2.

---

## 0 · Qué es este documento (y qué no)

Es la **puerta de entrada** para un ingeniero o un operador nuevo: qué es la maestra/cartucho, cómo fluye una petición de canal, qué está medido al corte y qué no puede afirmarse. Debe leerse **antes** de tocar código, VPS, device u OTT.

No es:

- el **SSOT** (autoridad y versiones: d1/t36), ni el **SOP** (runbooks: d2/t38);
- el **GLOSARIO** canónico (d4/t39) ni el **índice EVIDENCIA** (d5/t40);
- una promesa de calidad, disponibilidad o ausencia de fallos;
- una lista de canales ni un sustituto de la API.

Si buscas una regla, un contrato o un procedimiento, ve al documento hermano que corresponda (§6.2). Si buscas el estado medido, ve a §5 y al registro A0 [EVD-01].

---

## 1 · Qué es la maestra/cartucho y por qué no se entregan listas

**La maestra** es el **ensamblador puro + contrato de objetos** (`server/channel_master.py`) que resuelve cada canal a un perfil, variante y receta; no es una playlist ([DOC-01] §2; [DOC-07] §3; [API-01]). El **cartucho** es el **conjunto versionado que viaja y se publica** (libro → `LAB-Maestro-v9.4.2.json` → asset `quality-master.json` → proyecciones API); la **unidad que se sirve al reproductor** es el **objeto mono-canal** (`/ape/ch/<token>.m3u8`, HMAC-SHA256, TTL 300 s, **1** `#EXTINF`), con su variante, pista, cabeceras, búfer y gates ([DOC-01] §1; [DOC-07] §2 y §5; [API-01], [API-02]). El GLOSARIO corregido (d4/t53) fija la acepción única: **cartucho = conjunto versionado**; la unidad es **objeto mono-canal** y no se llama «cartucho». En ambos casos: **el canal se consume como objeto**, no como lista.

### Por qué no se entregan listas

1. **Doctrina.** `AGENTS.md` §1 prohíbe pedir, crear, importar o entregar listas al operador, incluida una “entrada aislada” ([DOC-01]).
2. **Identidad y seguridad.** El token es **mono-canal**: un multi-canal rompería el aislamiento, la caducidad de 300 s y la atribución por canal ([DOC-07] §5).
3. **Slot y receta por canal.** Cada canal tiene su perfil, variante, cabeceras y gates; una lista congela un snapshot global y pierde esa decisión ([DOC-07] §3).
4. **Fail-closed.** Una lista no puede expresar `ASSEMBLED_FAIL` ni `N/D` por canal; el sistema sí ([DOC-01] §2).
5. **Anti-listas verificado.** `tests/test-no-lists.py` falla si aparece un emisor multi-canal fuera del catálogo interno o si el fragmento deja de ser mono-canal ([DOC-01] §4).

La `APE_LISTA_*_XTREAM.m3u8` interna es un **subproducto** del catálogo/JIT para el sistema: no es una entrega, no se le pide al operador y no se versiona con credenciales ([DOC-01] §1).

El **objeto mono-canal** **no es** un reproductor, ni un proxy de medios, ni un recodificador, ni una cadena de filtros aplicada a OTT. Es una **decisión de entrega** (qué variante/pista/cabeceras/búfer) que el reproductor real consume.

---

## 2 · Arquitectura en una página

```
Xtream activo (registro de cuentas)                      [DOC-07] §3
  └─ catálogo (xtream_catalog) → JIT (ape-jit/current)   subproducto interno, no entrega
       └─ maestra/slots (channel_master)                  12 perfiles · 84 etapas · 60 celdas · 13 normas
            └─ cartucho versionado (libro→JSON→asset)     contrato; entrega nativa
                 └─ objeto mono-canal /ape/ch/<token>.m3u8     HMAC · TTL 300 s · 1 EXTINF · sin proxy
                      └─ resolver (resolve.php)                pista/perfil; fragmento < 700 B
                           └─ proyección (LIGHT | PLACEHOLDER) gate estático [11] + inyector; baseline r2 ab8a744 desplegada; candidata t35 en rama
                                └─ OTT Navigator 1.7.6.1       reproductor real; APE no lo toca
                                     └─ OSD (LiveOSD 8)        13 señales; no certifica calidad
                                     └─ cerebro (brain/advice) settings app-level; sin policy_deltas
```

El **cartucho versionado** no se sirve al operador: lo que viaja al reproductor es el **objeto mono-canal**.

| Etapa | Qué hace | Contrato / verificación | Qué **no** prueba |
|---|---|---|---|
| Catálogo / JIT | Hereda el Xtream activo y publica el JIT | timers y servicios; sin listas al operador ([DOC-07] §3) | que el proveedor entregue o que OTT pinte |
| Maestra / slots | Asigna slot, variante y receta por canal; digest idempotente | `master/slots` sin red; 26.525 canales ([DOC-07] §8) | producción viva ni calidad |
| Cartucho (conjunto) / objeto mono-canal | Versiona el contrato y entrega la unidad mono-canal con caducidad y cabeceras | libro→JSON→asset + HMAC-SHA256, TTL 300 s, 1 `#EXTINF` ([DOC-07] §5; [API-02]) | que OTT consuma la URL interna ni que el asset se ejecute |
| Resolver | Declara pista/perfil y responde el fragmento | 70/70 pruebas; sin `#EXTM3U`; < 700 B ([DOC-09]) | codec del player ni efecto visual |
| Proyección | Inyecta gov/eng/lab y plantillas; gate estático | LIGHT 3/3 + `tpl N/D`; PLACEHOLDER 4/4 ([PRJ-04], [PRJ-05]) | píxeles, presentación ni cadena del proveedor |
| OTT | Reproduce el proveedor; publica MediaSession | OTT intacto; entrega nativa ([DOC-07] §8) | que APE filtre o module la imagen |
| OSD | Panel de 13 señales con dueño único | `LiveOSD 8`; propiedad fail-closed ([DOC-14], [EVD-03]) | calidad óptica ni aplicación de filtros |
| Cerebro | Decide settings app-level con hechos medidos | `brain/advice` por device; sin sistema ([DOC-06], [DOC-08]) | que el device lo consuma (hoy T5-B1) |

**Fronteras que no se cruzan** ([DOC-01] §1–§2; [DOC-05] §1):

- **Control ≠ medios.** El bridge no proxya medios: el TS se pide al proveedor desde la IP del reproductor ([DOC-07] §5).
- **APE ≠ OTT.** No se toca la cuenta, el APK ni la reproducción de OTT; solo se observa lo que OTT publica.
- **Cerebro ≠ sistema.** `policy_deltas` y settings de Android no se escriben; la escritura VPP está en fase 2 con flag `0` ([DOC-06] §5; [DOC-08] §5).
- **Sin secretos.** Ni credenciales ni URLs de proveedor en documentos, logs, tokens o recibos ([DOC-01] §2).

### Endpoints de lectura (token `Bearer`; `404` sin auth, `503` si el bridge cae)

`GET /ape/ott/master/state` · `slots` · `profiles` · `channels` · `channel/<id>` · `matrix` · `token/<id>` · `align` ([DOC-01] §3; [DOC-07] §4). El cerebro añade `GET /ape/ott/brain/state`, `budget` y `advice` — este último con credencial de instalación AURE y `X-APE-Device-ID` propio ([DOC-08] §3).

---

## 3 · La maestra en números: 12 perfiles y sus variantes

### 3.1 · Los 12 perfiles

Fuente: **pista de decodificación y FPS** de `server/channel_master.py:36-46` (fijados por el SSOT del cartucho, §4.1); **clase** del LAB 9.4.2 ([API-09]; [APK-02]). El asset 700 usa `track` = 5760×3240 en los `.5` porque ahí guarda el **canvas emulado**, no la pista de decodificación: no se confunden ([APK-02]).

| Perfil | Nombre | Pista de decodificación | Canvas 6K (`.5`) | FPS | Clase |
|---|---|---|---:|---:|---|
| P0 | 8K Master | 7680×4320 | — | 30 | HDR (BT.2020/PQ) |
| P0.5 | 6K Emulated (P0) | 7680×4320 | 5760×3240 | 60 | HDR (BT.2020/PQ) |
| P1 | 4K UHD Pro | 3840×2160 | — | 60 | HDR (BT.2020/PQ) |
| P1.5 | 6K Emulated (P1) | 3840×2160 | 5760×3240 | 60 | HDR (BT.2020/PQ) |
| P2 | 4K Balanced | 3840×2160 | — | 30 | HDR (BT.2020/PQ) |
| P2.5 | 6K Emulated (P2) | 3840×2160 | 5760×3240 | 60 | HDR (BT.2020/PQ) |
| P3 | FHD 1080p | 1920×1080 | — | 60 | SDR (BT.709) + RIGOR v1 |
| P3.5 | 6K Emulated (P3) | 1920×1080 | 5760×3240 | 60 | SDR (BT.709) + RIGOR v1 |
| P4 | HD 720p | 1280×720 | — | 30 | SDR (BT.709) + RIGOR v1 |
| P4.5 | 6K Emulated (P4) | 1280×720 | 5760×3240 | 60 | SDR (BT.709) + RIGOR v1 |
| P5 | SD 480p | 854×480 | — | 30 | SDR (BT.709) + RIGOR v1 |
| P5.5 | 6K Emulated (P5) | 854×480 | 5760×3240 | 60 | SDR (BT.709) + RIGOR v1 |

**Ojo con las columnas.** `pista de decodificación`, `canvas` de escalado y **modo HDMI** son tres cosas distintas ([DOC-04] §4; [DOC-02] §“Revisión 3.0”). El «6K emulado» de los `.5` es un **canvas** elegido explícitamente; no es la pista que el perfil decodifica. El SSOT del cartucho (d1) fija la tabla canónica; el GLOSARIO corregido (d4/t53, 33 términos) fija las acepciones, incluidos G5a/Transporte, FUSED, SIMULATED y REA.

### 3.2 · Las variantes: 84 + 60 + 13

| Objeto | Cuenta | Qué es | Estado |
|---|---:|---|---|
| **Variantes de etapa** | **84** = 12×7 | 7 etapas L1–L7 por perfil: DNR, deband, deinterlace, escalado, sharpen, color/dither y MEMC ([APK-02]; [DOC-01] §2) | referencia de cadena; **no** se aplican a OTT |
| **Celdas de raster** | **60** = 12×5 | 12 perfiles × 5 objetivos: 8K, 6K, 4K, 1440p, 1080p ([APK-02]) | **todas `NOT_VERIFIED`** |
| **Normas 9.5.1** | **13** | reglas de selección de candidatos y raster ([DOC-07] §9) | normativa, no resultado |

Las 84 etapas y las 60 celdas son **referencia**, no entrega: la entrega a OTT es nativa y se declara `delivery.filters = not_applied`, `video_filter_emitted = false`, `stages_are_reference = true` ([APK-02]). Las 60 celdas son **criterios de aceptación**, no 60 resultados positivos ([DOC-02] §“Integración obligatoria”).

### 3.3 · Slot por canal (cómo se elige el perfil)

1. Escalera real del envoltorio sobre `<nombre> <grupo>` con `\b`: 8K→P0, 4K→P1, FHD→P3, HD→P4, SD→P5; defecto **P3** ([DOC-07] §3).
2. Un token premium (DAZN/ESPN/SKY/HBO/UFC/NBA/F1/DISNEY/NETFLIX) sube **un** escalón.
3. **La altura medida del manifiesto manda sobre el nombre**.
4. Cap del reproductor **2160** y `height ≤ min(track del perfil, 2160)`; codec H265 > AV1 > H264; **nunca upscale** ([DOC-01] §2; [DOC-07] §3). P0/P0.5 tienen pista 8K, pero con el cap 2160 el manifiesto se filtra a ≤4K en OTT: es una regla **declarativa** del selector, no una medición de raster ([API-01]).
5. Los `.5` son **elección explícita**, nunca automáticos.

Corte medido (2026-12-09): **26.525 canales** con slot; P0 584 · P1 964 · P2 1.447 · P3 14.934 · P4 8.458 · P5 138; **2.642 premium**; digest idempotente `65e66e23a6da…` ([DOC-07] §8; [RUN-01], [RUN-02]). Matriz por defecto: **10/10 `provider_ts`** y un `ASSEMBLED_FAIL` fail-closed ([DOC-07] §8).

### 3.4 · Dos nombres que se confunden

- **«decisions»**: el asset del cerebro cuenta **12** nombres de decisión (`HOLD`, `RAISE_BUFFER`, `FAILOVER_TS`, …), mientras el LAB documenta **7** decisiones. Son objetos distintos con el mismo nombre (d0 **D-04**): no se mezclan.
- **Perfil vs pista vs canvas vs HDMI**: el perfil es una etiqueta de selección; la pista es su resolución declarada; el canvas es el objetivo de escalado; el modo HDMI es la salida observada. Ninguno de los cuatro acredita **raster activo** ni filtros aplicados.

---

## 4 · Qué garantiza y qué **no** puede afirmarse

### 4.1 · Garantías de contrato (N0/N1)

- **Sin listas** al operador; canal como objeto; token mono-canal ([DOC-01] §1).
- **Mono-canal y caducidad**: HMAC-SHA256, TTL 300 s, 1 `#EXTINF` ([DOC-07] §5).
- **Fail-closed**: sin manifiesto ni TS = `ASSEMBLED_FAIL`; sin medición = `N/D`; sin fallback silencioso ([DOC-01] §2).
- **Entrega nativa**: los stages son referencia; `filters: not_applied`; no se declara 8K cuando el cap es 2160 ([APK-02]; [DOC-07] §3).
- **Idempotencia**: mismo catálogo → mismo digest de slots ([DOC-07] §8).
- **Sin secretos**: ni credenciales ni URLs de proveedor en respuestas, logs o tokens ([DOC-01] §2).
- **OTT intacto**: APE no modifica OTT ni su cuenta; no proxya medios ([DOC-05] §1; [DOC-07] §5).
- **Cerebro app-level**: no escribe `policy_deltas` ni settings de Android; VPP write en fase 2 con flag `0` ([DOC-06] §5; [DOC-08] §5).

Estas son garantías **de contrato**: describen lo que el sistema se obliga a hacer, no un efecto medido en píxeles.

### 4.2 · Lo que **no** puede afirmarse (lectura obligatoria)

| Afirmación tentadora | Por qué no se sostiene | Evidencia |
|---|---|---|
| **«La entrega es 4K» (raster)** | «4K» es un **techo de pista/selección** (`≤ min(track, 2160)`), no una medida de raster activo. P0/P0.5 tienen pista 8K pero el cap 2160 los deja en ≤4K en OTT. Un modo HDMI observado (3840×2160@50 Hz) es un **modo de salida**, no raster decodificado. Las 60 celdas de raster están `NOT_VERIFIED`; no se aprueba por canvas ni por contador de draws. | [DOC-04] §4; [DOC-02] §“Revisión 3.0”; [APK-02]; [DOC-07] §3 |
| **«Los filtros nativos están aplicados en OTT»** | La entrega es **nativa** y se declara `filters: not_applied`. OTT 1.7.6.1 **descarta** `#EXTVLCOPT:video-filter` en el parser (lista blanca de 4 claves; el literal no existe en el APK). Un 200/ACK/HUD no acredita aplicación. | [DOC-05] §16.2; [APK-02]; [EVD-03] |
| **«La LIGHT tiene plantillas verificadas / 4/4»** | La **LIGHT servida** mantiene **3/3** (gov/eng/lab) + **`tpl` N/D** declarado: no es una proyección pura de su origen (1 línea/canal). El **4/4** exige servir el **PLACEHOLDER** (`streamlink.m3u8`) y que el proyector parcheado verifique (`tpl≥1`, `index==1`). Hoy el PLACEHOLDER no se sirve. La **baseline r2 `ab8a744` está desplegada** desde 2026-12-10T02:46:25Z (F5 PASS 3/3, gate PASS, F6 N/D, sin rollback; recibo `work/a0/vps-activation-2026-12-10T0246Z.json`, sha256 `81325bcc…`); el `ROLLED_BACK` (F3) es el intento **histórico** R2/t26. La candidata `4ecfb3a` (t35) no está desplegada. | [PRJ-04]; [PRJ-05]; [VPS-16]; [EVD-01] R7 |
| **«N/D es un cero / un verde»** | **N/D = no medido / no aplica / no disponible**, nunca 0, `false` ni OK. Ejemplos vigentes: OSD observado del 700 **N/D**; F6 óptica **N/D**; 60 celdas `NOT_VERIFIED`; `tpl` de LIGHT **N/D**. | [DOC-01] §2; [DOC-05] §1; [EVD-01] R1; [EVD-01] R7 |
| **«0 errores» = 365/24/7 sin fallos** | «0 errores» se mide como **pruebas/gates fail-closed con ventana y recibo**, no como promesa de disponibilidad. Los SLO del §6 del cerebro **no se cumplen** (t5-B2/B3); la puerta óptica F6 está N/D; no hay ventana de producción 365/24/7. | [DOC-06] §6; [APK-10]; [EVD-01] R7 |
| **«El device consume la directiva / 13/13»** | La revisión t5 midió que `AgentService` **no está declarado** en el manifiesto del 700 y la médula/BrainClient no se ejecutan; el device no consulta `brain/advice` (T5-B1). El OSD observado es N/D; los 4 booleanos de ejecución siguen `false` ⇒ techo teórico 9/13, no 13/13. | [APK-10]; [EVD-01] R1; [EVD-03] |
| **«Calidad homologada»** | No hay comparación A/B aprobada para esa variante; la puerta óptica exige fotograma congelado, misma fuente/perfil, **tres ROIs** y par nativo/candidato en la misma sesión (A7). Sin captura = N/D. | [DOC-05] §16.5; [DOC-01] §5; [EVD-01] |
| **«APK 701 operativa»** | 701 está **construida** en la rama `fix/t5-b1-agent-service-701` (`bd001ee`), **no instalada ni publicada**; el device sigue en 700 con T5-B1 abierto. Instalar exige autorización explícita del operador. | [APK-12]; [APK-13]; [EVD-01] R1 |

### 4.3 · Cómo se mide «0 errores» (y por qué no es una promesa)

1. **Pruebas offline**: recuento al corte (p. ej. auditoría del repo en `main`: 42/42 módulos, 479 pruebas, 0 fallos [APK-10]; en la rama `t35/unified-projection` (candidata): 46/46 módulos, 513 pruebas, 0 fallos [EVD-01] R7). Es un resultado **de las pruebas ejecutadas**, no de producción.
2. **Gates fail-closed por artefacto**: gate estático [11] (tags/conteos del m3u8), F5 de la URL pública y F6 óptica; un `PASS` estático no es presentación ([PRJ-04], [PRJ-05], [EVD-01] R7).
3. **SLO con ventana y recibo**: los SLO del cerebro (§6) están **declarados pero no cumplidos** al corte (t5-B2): no hay rama 5xx, `retry_*` es `wired:declared`, la “recuperación ≤ 3 s” no existe (`freezeMs=4000` y el guard no recupera); además 7/12 decisiones son inertes desde el productor vivo (t5-B3) y la frescura OTT es N/D (t5-B4) ([APK-10]; [DOC-06] §6).
4. **Regla**: si falta la medición, el SLO es **N/D**, no “0 errores”. «Cero fallos en lo ejecutado» ≠ «cero fallos en producción».

### 4.4 · Puertas y su estado

| Puerta | Qué acredita | Estado al corte |
|---|---|---|
| **Transporte (G5a del Excel)** | Que la petición/cabecera llega y el alcance es el declarado | El GLOSARIO corregido (d4/t53) define **G5a/Transporte, FUSED, SIMULATED y REA** (33 términos). G5a sólo acredita **transporte** (7 pruebas sobre un canal propio) y **no** píxeles, filtros ni raster; un 200 no es fotograma. |
| **Gate estático [11]** | Tags/conteos del artefacto de proyección (LIGHT/PLACEHOLDER) | LIGHT: 3/3 + `tpl N/D`; PLACEHOLDER: no servido ([PRJ-04], [PRJ-05]) |
| **F5 de la URL pública** | Que lo servido coincide con lo instalado (bytes + líneas) | Baseline `ab8a744` desplegada: **F5 PASS 3/3**, gate PASS, F6 N/D, sin rollback (recibo `20261210T024617Z`; [EVD-01] R7). El fallo F3 + rollback es el intento **histórico** R2/t26 ([PRJ-03]). |
| **Óptica F6 / A7** | Presentación real (fotograma, 3 ROIs, par nativo/candidato) | **N/D** — sin captura (`work/a0/vps-activation-2026-12-10T0246Z.json` F6 N/D; [EVD-01] R7; [DOC-05] §16.5) |
| **Calidad homologada** | A/B aprobada para una variante | **N/D** — sin A/B ([EVD-01]) |

---

## 5 · Estado al corte (2026-12-10)

> Todo lo de esta tabla es **estado declarado con fuente y fecha**. No es promoción. La decisión A0 de cada entrega manda: **ninguna está cerrada**.

| Área | Estado medido | Nivel | Fuente |
|---|---|---|---|
| Documentación del cartucho | Al inicio del ala **no existía** `docs/cartucho/` (G-01). Las cinco piezas están escritas y commiteadas en sus ramas: d1 `7899269`, d2 `7390cae`, d3 `500301b`, d4 `9841b65` (386 líneas), d5 `25a826e`; consolidadas en la rama `docs/cartucho-v1` y ninguna fusionada en `main` | N0/N3 | [DOC-21]; d0 **G-01** |
| Maestra / slots | 26.525 canales con slot; 12 perfiles; LAB **12/84/60/13**; digest `65e66e23a6da…`; 10/10 `provider_ts` | N0 + N4 (snapshot 2026-12-09) | [DOC-07] §8; [RUN-01], [RUN-02] |
| Resolver | `resolve.php` 8.728 B, sha256 `3369874f…`; 70/70 pruebas; desplegado; no probado contra el proveedor real ni con OTT | N0/N2 + N4 (despliegue medido) | [DOC-09]; [VPS-08] |
| Proyección r2 | **Baseline `ab8a744` desplegada** el 2026-12-10T02:46:25Z: `gate_before/after PASS`, cabeceras 3/3, F5 PASS, F6 N/D, **sin rollback**; candidata `4ecfb3a` (t35) no desplegada; LIGHT servida 3/3 + `tpl N/D`; PLACEHOLDER no servido; `vps/projection/*` **no está en main**. El `ROLLED_BACK` (F3) es el intento **histórico** R2/t26 | N2/N3/N4 | `work/a0/vps-activation-2026-12-10T0246Z.json (81325bcc…)`; [EVD-01] R7; `EVIDENCE.md` EV-17…EV-19; [PRJ-04]; [PRJ-05]; [VPS-16]; d0 **G-02/G-06**; histórico [PRJ-03] |
| APK 700 | Instalada in-place 699→700 el **2026-12-09 17:09:07**; sha256 `c1702e8c…`; proceso vivo; **T5-B1 abierto** (AgentService no declarado ⇒ médula no ejecuta) | N4 | [APK-01]; [APK-07]; [APK-10]; [EVD-01] R1 |
| APK 701 | Construida y firmada en `fix/t5-b1-agent-service-701` (`bd001ee`), sha256 `6d575171…`; **no instalada ni publicada** | N3 | [APK-12]; [APK-13]; d0 **G-04** |
| AURE / pin | Pin deseado **689**; device en **700**: el pin no cubre lo instalado (`BLOCKED_NEWER`); no se repinea a 700 | N4 | [DOC-07] §8; [EVD-01] R1 |
| OTT | **1.7.6.1** (26110708); sin tocar; entrega nativa; filtros no aplicados | N4 | [DOC-07] §8; [EVD-01] |
| OSD | `LiveOSD 8` dueño único; contrato `ape.osd.link/2` auditado; **observación OSD del 700: N/D** (sin captura) | N2 | [EVD-03]; [EVD-01] R1 |
| Cerebro | Activo (pid 25466); publicación fresca por TTL **pero** medición de playback no fresca (`advice=OBSERVE/NO_FRESH_MEASUREMENT`, `facts.session=UNKNOWN`); SLO §6 no cumplidos | N4/N1 | [EVD-01] R5; [APK-10] |
| Contrato tipado / política | Contrato 290/887, política 1.0.0 y motor s8 en `policy/s3-emission-guard` (`1807ada`), **no en main** | N1/N2 | [MAT-09], [MAT-10]; d0 **G-03** |
| Docs raíz (README/SSOT) | Congelados en **692**; no reflejan 700/701 | N0 | [DOC-02], [DOC-04]; d0 **D-01/G-07** |

**Decisiones A0:** **8 filas R1–R8** — R1 (APK 700) **retener** por T5-B1; R2 (piloto HTTP) **retener**; R7 (proyección t31/t32) **retener** con F6 N/D; **R8 (cerebro honesto t41, `1345352`, rama no fusionada) retener**; R3/R4/R5/R6 **continuar**; **cerradas: 0**; deudas **A0-D2 y A0-D5 cerradas**. Ninguna se cierra por estar fusionada ([EVD-01] §2; `work/a0/register.json`).

---

## 6 · Quickstart y mapa de documentos

### 6.1 · Por dónde empezar según tu rol

| Rol | Secuencia mínima |
|---|---|
| **Agente nuevo** | 1) `AGENTS.md` [DOC-01] → 2) este README → 3) SSOT del cartucho (d1, `7899269`; sin fusionar); mientras, §5 + [DOC-04] como historia → 4) el contrato del dominio que vas a tocar (maestra, cerebro, resolver, proyección) → 5) verifica con git/auditoría; **no pidas ni crees listas**; **no instales** sin autorización |
| **Operador** | §5 (estado) → §2 (flujo) → endpoints de lectura con `<token-lectura>` → cualquier activación/instalación la decide A0 con autorización explícita; el canal se consume como objeto, no como lista |
| **On-call / ops** | SOP del cartucho (d2/t38) → fail-closed y rollback → triage 4xx/5xx → no editar el VPS a mano, no `systemctl restart` ni `nginx -s reload`; escalar a A0 |
| **Medición / calidad** | `docs/QUALITY-DIRECTIVE.md` [DOC-05] §16 (A7, cinco condiciones, tres ROIs) → gates §4.4 → sin fotograma = N/D |

### 6.2 · Mapa de documentos

| Documento | Estado al corte | Para qué | Enlace |
|---|---|---|---|
| **SSOT del cartucho** (d1/t36) | **escrito; sin fusionar** (rama `docs/d1-ssot`, `7899269`) | Autoridad, versiones, invariantes, estados con fecha | [`./SSOT.md`](SSOT.md) |
| **SOP del cartucho** (d2/t38) | **escrito; sin fusionar** (rama `docs/d2-sop`, `7390cae`) | Runbooks: instalar/verificar/rollback, gates, incidentes | [`./SOP.md`](SOP.md) |
| **GLOSARIO** (d4/t39) | **escrito; sin fusionar** (rama `docs/d4-glossary`, `9841b65`, 386 líneas; corrección t53 con 33 términos) | Términos canónicos y sinónimos prohibidos | [`./GLOSSARY.md`](GLOSSARY.md) |
| **EVIDENCIA** (d5/t40) | **escrito; sin fusionar** (rama `docs/d5-evidence`, `25a826e`) | Índice de recibos con hash, nivel, fecha y caducidad | [`./EVIDENCE.md`](EVIDENCE.md) |
| Reglas de agente | vigente (N0) | Prohibición de listas, contrato de la maestra, verificación | [`../../AGENTS.md`](../../AGENTS.md) |
| Directiva de calidad | vigente v1.3 (N0) | Fuentes, filtros, A1–A8, §16 y puerta óptica | [`../QUALITY-DIRECTIVE.md`](../QUALITY-DIRECTIVE.md) |
| Maestra / token | vigente (N0) | Objetos, slots, `/ape/ch/<token>.m3u8`, aceptación | [`../CHANNEL-MASTER.md`](../CHANNEL-MASTER.md) |
| Cerebro (contrato) | vigente (N0) | `brain/advice`, auth, TTL, consumidor 700 | [`../BRAIN-ADVICE-CONTRACT.md`](../BRAIN-ADVICE-CONTRACT.md) |
| Cerebro (frontera/SLO) | vigente (N0); **§6 no cumplido** | Frontera, facts, API, SLO declarados | [`../QUALITY-BRAIN.md`](../QUALITY-BRAIN.md) |
| Resolver | vigente (N0) | Perfiles, `bl-video-track`, respuesta, límites | [`../RESOLVE-APE.md`](../RESOLVE-APE.md) |
| Catálogo Xtream | vigente (N0) | Registro, propiedades, JIT | [`../XTREAM-CATALOG.md`](../XTREAM-CATALOG.md) |
| OSD (dueño único) | vigente (N0) | Arbitraje integrado vs legacy | [`../UNIFIED_OSD_OWNER.md`](../UNIFIED_OSD_OWNER.md) |
| README/SSOT raíz | **históricos 692** (D-01/G-07) | Contexto y memoria; **no** estado actual | [`../../README.md`](../../README.md) · [`../../SSOT.md`](../../SSOT.md) |
| Inventario d0 | entregado; **fuera del repo** (N3) | 101 fuentes, IDs, hashes, lagunas y discrepancias | `work/docs-wing/d0/INVENTORY.md` · `sources.json` |
| Asset de la médula | vigente (N1) | 12/84/60/13, `delivery`, slots, pisos de búfer | [`../../devices/unified-700/quality-master.json`](../../devices/unified-700/quality-master.json) |
| LAB 9.4.2 | vigente (N1) | Perfiles/etapas/normas de la SSOT | [`../../server/LAB-Maestro-v9.4.2.json`](../../server/LAB-Maestro-v9.4.2.json) |
| Anti-listas | vigente (N2) | Test que falla si se emite multi-canal | [`../../tests/test-no-lists.py`](../../tests/test-no-lists.py) |
| Auditoría | vigente (N2) | `verify-all.py` | [`../../tools/audit/verify-all.py`](../../tools/audit/verify-all.py) |

### 6.3 · Comandos mínimos (sin secretos, sin efectos)

```bash
git rev-parse HEAD                 # revisión efectiva; no confiar en la memoria
git status --short                 # árbol limpio antes de medir
python tests/test-no-lists.py     # doctrina anti-listas
python tools/audit/verify-all.py  # auditoría offline
```

Lectura de la maestra (sustituir `<host>` y `<token-lectura>`; nunca pegar credenciales en un documento):

```bash
curl -s -H "Authorization: Bearer <token-lectura>" https://<host>/ape/ott/master/slots | head -c 400
```

**Prohibido en este quickstart:** pedir/crear listas, instalar APK, `adb install`, `systemctl restart`, `nginx -s reload`, editar `/opt`, `/etc` o `/var/www` a mano, y publicar URLs de proveedor. La vía de despliegue/activación es A0 + CI/CD o el envoltorio sancionado ([DOC-01] §1; SOP d2).

Si mides el APK 700 con `verify-700.py`, recuerda que **escribe** `devices/unified-700/build-evidence.json` por defecto (d0 **D-05**): usa `--out` o una copia para no mutar el recibo versionado ([APK-04], [APK-05], [APK-10]).

---

## 7 · Mapa de evidencia

Los IDs y hashes completos viven en el inventario d0 (`sources.json`, 101 fuentes, N3, fuera del repo). Aquí se resume **qué prueba y qué no** cada fuente; el índice EVIDENCIA (d5, `25a826e`) lo normaliza por entrega.

**Niveles** (d0 §1): **N0** doctrina (obligación) · **N1** contrato (forma) · **N2** estático (código) · **N3** laboratorio (medido fuera de producción) · **N4** producción (recibo con hora). Un N2 no se cita como N4.

**Equivalencia con el SSOT del cartucho** (d1 §0.2): N0/N1 ≈ **E0** (escrito); N2 ≈ **E1** (estático); N3/N4 sin óptica ≈ **E2** (medición); recibo de instalación o puerta óptica A7 ≈ **E3**. Este README usa N0–N4 porque deriva del inventario d0; el SSOT es la autoridad para el mapeo fino.

| Subsistema | Autoridad | Medición / recibo | Qué prueba | Qué **no** prueba | Estado |
|---|---|---|---|---|---|
| Maestra / slots | [DOC-07] `a55fd44672a980e1` (N0) · [API-01] `58fe4e03…` (N2) | [RUN-01]/[RUN-02] (N3); §8 de [DOC-07] (N0) | 26.525 slots, digest idempotente, 10/10 `provider_ts` | producción viva al leer; calidad | contrato vivo |
| Cartucho (conjunto) / objeto mono-canal | [DOC-01] `3b5b1ea6…` (N0) · [API-02] `4a183e28…` (N2) | SOP d2, `7390cae` (sin fusionar) | mono-canal HMAC TTL 300, 1 `#EXTINF`, sin proxy | que OTT consuma la URL | contrato vivo |
| Resolver | [DOC-09] `c6f21882…` (N0) · [VPS-08] `3369874f…` (N2) | 70/70 en [DOC-09] | pista/perfil, `bl-video-track`, fragmento < 700 B | proveedor real, OTT, efecto | desplegado; no atribuido |
| Proyección r2 | [VPS-17] `a34cf968…` (N2, rama) | `work/a0/vps-activation-2026-12-10T0246Z.json` `81325bcc…` (N4) · [EVD-01] R7 (N1) · `EVIDENCE.md` EV-17…EV-19 · [PRJ-04] `66ac11df…` (N3) · [PRJ-05] `65d7c5e6…` (N3) · [VPS-16] `0ade61c0…` (N3); histórico [PRJ-03] | baseline desplegada: gate PASS, 3/3, F5 PASS, F6 N/D, sin rollback; LIGHT 3/3 + `tpl N/D`; 4/4 exige PLACEHOLDER | presentación; candidata no desplegada | baseline desplegada; F6 N/D |
| APK 700 | [APK-02] `41040d33…` (N1) | [APK-01] `c1702e8c…` (N4) · [APK-07] `7f62b817…` (N4) · [APK-10] `d8d4e170…` (N3) | identidad/instalación byte-idéntica; T5-B1 | que la médula se ejecute | **retener** (T5-B1) |
| APK 701 | [APK-13] rama `bd001ee` (N2) | [APK-12] `6d575171…` (N3) | build firmado; corrige T5-B1/B5 | instalación/publicación | **no instalada** |
| OSD | [DOC-14] `f5eb4289…` (N0) · [EVD-03] `60de9dce…` (N2) | [EVD-01] R1 (N1) | dueño único; contrato `ape.osd.link/2` | presentación; 13/13 | observación **N/D** |
| Cerebro | [DOC-06] `4554ef2f…` (N0) · [DOC-08] `022d1e58…` (N0) · [API-03] `02dcd78b…`/ [API-05] `b24283cd…`/ [API-07] `f4b0678e…` (N2) | [RUN-03] `cfdf309a…` (N4) · [EVD-01] R5 (N1) | decisión determinista, publicación device-scoped | consumo por device; SLO §6 | activo; T5-B1/B2/B3 |
| Contrato tipado | [MAT-09] `44e7bc60…` (N1, rama) · [MAT-10] `25941b1e…` (N1, rama) | s5/s8 (N3, fuera de main) | 290 entradas/887 campos; 63 tests | main, HTTP, ejecución | **no en main** (G-03) |
| Matriz REA v1.2 | [MAT-03] `ee350354…` (N3) · [MAT-05] (N3) | — | 290 filas, contraste 432/432, 420/420, 39/39 | ejecución; certificación | fuente fuera del repo |
| Docs cartucho | [DOC-21] (histórico G-01) | d0 (N3) + cinco ramas | lagunas G-01…G-08 y discrepancias D-01…D-08; cinco piezas escritas y commiteadas | consolidación en `main` | cinco ramas, sin fusionar |

**Lectura del mapa:** la autoridad dice **qué se debe**; el código dice **qué haría**; la medición dice **qué se midió**. Ninguna fila autoriza promoción. Una fila sin recibo N4 es **N/D** en producción, aunque su N0/N1 esté aprobado.

---

## 8 · Límites y mantenimiento

- **No es el SSOT.** Si una regla de este README choca con el SSOT del cartucho (d1) o con `AGENTS.md`, mandan ellos.
- **No es el SOP.** Los comandos de activación/rollback y sus verificaciones están en d2/t38; aquí solo se resumen.
- **No es el índice de evidencia.** Los recibos completos y su caducidad están en d5/t40 (`25a826e`); aquí se citan IDs de d0.
- **No hay estado vivo sin recibo.** Las fechas importan: el corte es **2026-12-10**. Un recibo N4 caduca; se vuelve a medir.
- **El README del build 700 está desactualizado** (`devices/unified-700/README.md:3` dice «no instalado y no publicado»); manda el recibo de instalación [APK-07], no el texto (d0 **D-08**). Lo mismo con README/SSOT raíz congelados en 692 (d0 **D-01/G-07**).
- **No hay promesas.** Ni 13/13, ni 4/4, ni «0 errores» 365/24/7, ni calidad homologada sin A/B y fotograma.
- **Documentos hermanos commiteados, no fusionados.** Las cinco piezas están escritas en sus ramas (§6.2). Si un enlace `./SSOT.md`, `./SOP.md`, `./GLOSSARY.md` o `./EVIDENCE.md` no existe en tu checkout de `main`, consulta la rama/commit indicado, §5, [EVD-01] y el inventario d0; no lo rellenes con conjeturas.
- **Sin secretos.** Este documento no contiene credenciales, tokens, claves, IPs de proveedor ni URLs de proveedor; los placeholders `<host>` y `<token-lectura>` se sustituyen en el entorno autorizado.
- **Cómo se actualiza.** Se regenera desde el inventario d0 + registro A0 + el estado medido del corte; se añade fecha, fuente y nivel por fila; se mantiene la tabla de hermanos. Dueño de d3: evidence-auditor. No se actualiza «de memoria».

> **Cierre.** Si una afirmación no tiene `[ID]`, hash y nivel, no es evidencia: es una hipótesis. Si no hay fotograma ni recibo, es **N/D**. Y si alguien pide una lista, la respuesta es el camino de objetos/API ([DOC-01] §1).
