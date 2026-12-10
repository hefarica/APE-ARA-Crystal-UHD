# APE — Reglas de agente (médula espinal)

Este archivo se lee al inicio de cualquier sesión sobre APE. No es una recomendación: es una prohibición con verificación en CI.

## 1. Prohibición absoluta de listas

- **Ningún agente puede pedir, crear, importar o entregar listas de canales o proveedores al operador.** Ni una lista, ni una "entrada aislada" que el operador deba añadir a mano, ni un "prueba esto en OTT".
- El canal se consume **como objeto** por la maestra: `server/channel_master.py` (ensamblador) y `server/channel_bridge.py` (servicio).
- La URL interna por canal es `/ape/ch/<token>`: **mono-canal**, HMAC-SHA256, TTL 300 s, servida por el bridge. Nunca un multi-canal.
- La lista interna `APE_LISTA_*_XTREAM.m3u8` es un **subproducto** del catálogo/JIT para el sistema. No es una entrega, no se le pide al operador y no se versiona con credenciales.
- Si una tarea parece requerir que el operador añada o toque una lista, el agente **se detiene y propone el camino de objetos/API**. Saltarse esto es un fallo de doctrina.

## 2. Contrato de la maestra

- **12 perfiles** P0…P5.5 con pista, FPS y clase (HDR / SDR+RIGOR) del LAB v9.4.2.
- **84 variantes de etapa** (12×7, L1–L7) y **60 celdas de raster** (12×5, 8K/6K/4K/1440p/1080p) + **13 normas 9.5.1**, versionadas en `server/LAB-Maestro-v9.4.2.json`.
- **Entrega nativa en OTT**: los stages LAB son referencia y **nunca** se declaran aplicados (`delivery.filters = not_applied`).
- **Máxima calidad real**: mejor variante del manifiesto ≤ `min(track del perfil, cap del reproductor 2160)`; codec H265>AV1>H264; nunca upscale.
- **Slot por canal**: cada canal sintonizado resuelve su propio perfil con la escalera real del envoltorio (8K/4K/FHD/HD/SD sobre `<nombre> <grupo>` con `\b`), un escalón arriba si casa token premium (DAZN/ESPN/SKY/HBO/UFC/NBA/F1/DISNEY/NETFLIX), y la **altura medida del manifiesto manda sobre el nombre**. Los `.5` son elección explícita. `master/slots` mapea los 26.525 canales con digest idempotente; `master/profiles` expone los 12 settings con sus 84 variantes y 60 celdas.
- **Cerebro de calidad**: `server/quality_brain.py` decide solo con hechos medidos y emite settings de allowlist; `quality_llm.py` solo triaja eventos no clasificados dentro de presupuesto (60 llamadas/40k tokens día), con validación estricta. El cerebro **no modifica, repara ni reescribe módulos**; si no hay presupuesto o falla, la decisión determinista sigue.
- **Médula espinal de la calidad**: el libro `APE - Maestro integrado de calidad sintética` (sha256 `4892103a…`) es la SSOT. Cualquier cambio de perfiles, etapas, normas, cascada de códecs o niveles premium se hace en el libro → se regenera `server/LAB-Maestro-v9.4.2.json` → pasan las pruebas de integridad → se despliega. `master/align` debe devolver `document_aligned: true` y 12/12 perfiles cubiertos por la cascada.
- **Fuentes, filtros y evidencia (SSOT)**: `docs/QUALITY-DIRECTIVE.md` es la fuente única de dominios de repos, qué extraer/ignorar, agentes A1–A8, límites, licencias y puertas. Se lee antes de portar o medir filtros, códecs, manifiestos o VPP; nada se clona dentro del repo de producción; sin licencia identificada y sin recibo medido no hay afirmación.
- **Entrega medida**: si el primer segmento de la cadena HLS responde 4xx y el endpoint TS del mismo canal responde 200 MPEG-TS, la entrega es `provider_ts` (altura `N/D`, sin veto por variante, fragmento sin `video-track`). Si tampoco hay TS → `ASSEMBLED_FAIL`. El TS se pide al proveedor desde la IP del reproductor; el bridge no proxya medios.
- **Fail-closed**: sin manifiesto ni TS = `ASSEMBLED_FAIL`; sin variante real = `ASSEMBLED_FAIL`; sin medición = `N/D`. Prohibido el fallback silencioso.
- **Sin credenciales** en respuestas, logs o tokens; solo el fragmento interno del reproductor lleva la URL del proveedor.

## 3. API

- `GET /ape/ott/master/state` — cuentas, canales, perfiles y LAB.
- `GET /ape/ott/master/slots` — los 26.525 canales con su slot, conteo por perfil y digest idempotente (sin red).
- `GET /ape/ott/master/profiles` — los 12 settings con 84 variantes de etapa, 60 celdas, escalera y tokens premium.
- `GET /ape/ott/master/channels?offset&limit` — objetos canal (sin URL).
- `GET /ape/ott/master/channel/<id>` — receta + probe + `selection` (slot automático); `?p=` fija perfil. Sin host del proveedor.
- `GET /ape/ott/master/matrix?ids=&profiles=` — por defecto 10 canales repartidos, un slot por canal.
- `GET /ape/ott/master/token/<id>` — URL interna mono-canal con el slot; `?p=` fija perfil.
- `GET /ape/ott/master/align` — recibo de alineación: LAB version/procedencia/conteos, digests, slots y capacidad de códec por perfil.
- `GET /ape/ott/brain/state` — hechos, advice determinista, estado del LLM y presupuesto.
- `GET /ape/ott/brain/budget` — ledger de tokens del día.
- `GET /ape/ott/brain/advice` — directiva app-level **por dispositivo**: credencial de instalación AURE + `X-APE-Device-ID` propio; `200` solo con publicación fresca, `404`/N-D sin ella o si el device no coincide, `503` si la publicación es ilegible. No escribe `policy_deltas` ni settings de sistema.
- Todas con `Authorization: Bearer <token de lectura>`; `404` sin auth; `503` si el bridge está caído.

## 4. Verificación obligatoria

- `python tests/test-no-lists.py` — falla si aparece un emisor multi-canal fuera del catálogo interno o si el fragmento deja de ser mono-canal.
- `python tests/test-channel-master.py tests/test-channel-bridge.py` — maestra y bridge, incluida la entrega `provider_ts` y el fail-closed cuando HLS y TS fallan.
- `python tests/test-quality-brain.py tests/test-quality-llm.py tests/test-brain-advice.py tests/test-brain-advice-http.py` — cerebro determinista, allowlist, directiva por dispositivo (auth, scoping, TTL, dedupe, sin fugas, sin VPP) y LLM gobernado (sin red).
- `python tests/test-platform-facts.py` — hechos de plataforma en solo lectura (`ape.brain.platform/1`): hashes de `resolve.php`/JIT/pulse, devstate tipado N/D, último `device-setting` con allowlist espejo y flag del productor; `facts` sin reloj para que el digest sea estable.
- `python tests/test-projection-gate.py` — gate [11] de la proyección: 1 tag/canal, 0 APE en el cuerpo y las 4 cabeceras de gobierno (GOVERNANCE, ENGINE, LAB-METADATA, PROFILE-TEMPLATE) antes del primer `#EXTINF`, más `.stamp` y frescura (r2).
- `python tests/test-projection-served.py` — post-paso con el **inyector real** contra un JIT de fixture: `--check` no escribe, apply añade gov/eng/lab, `tpl` es N/D en LIGHT y obligatorio en PLACEHOLDER, `streamlink` se resuelve a su destino y `APE_SERVED_URL` mapea al fichero servido (t31).
- `python tests/test-projector-verified.py` — proyector de plantillas: espejo y parche 0004 (una línea, `exthttp <= extinf`), JS válido tras el parche y dictamen medido (canónico verificado; la LIGHT de pipeline 1 no es verificable contra su origen → 4/4 por PLACEHOLDER) (t32).
- `python tests/test-activate-fixture.py` — F3/F4/F5 del envoltorio en un árbol de fixture (`APE_SANDBOX=1`): instala, es idempotente, prueba la URL pública por evidencia (head de 64 KiB idéntico) y falla si la URL sirve otra copia; el sandbox se niega a usar rutas productivas (t35).
- `python tools/audit/verify-all.py` — auditoría completa.
- **APK 700** (`devices/unified-700/`) — `python devices/unified-700/make-quality-master.py --check devices/unified-700/quality-master.json` y `python devices/unified-700/make-brain-vectors.py --check devices/unified-700/brain-vectors.json`: el asset de la médula y los vectores dorados no derivan de la SSOT ni del cerebro. El artefacto se mide con `verify-700.py` (sha256, `versionCode 700`, firma `1935b440…`, asset dentro del APK, superficie de permisos y componentes igual al 699) y **no se instala ni se publica** sin autorización explícita del operador.
- `master/align` — `document_aligned: true`, `codec_capacity.fits: 12` y cero `gaps`; si falta, el libro y el despliegue no están alineados.
- `brain/state` — servicio activo, advice fresco, presupuesto con remanente; `llm.used` solo en TRIAGE.
- `bash -n vps/channel-bridge/install.sh vps/channel-bridge/rollback.sh vps/quality-brain/install.sh vps/quality-brain/rollback.sh vps/projection/install.sh vps/projection/rollback.sh vps/projection/ape-light-post.sh vps/projection/activate-r2.sh`.
- **VPS por envoltorio (A0)**: `vps/projection` solo se activa con `vps/projection/activate-*.sh` (7 fases, recibos, rollback automático). `install.sh` directo y la edición manual del VPS quedan prohibidos. La excepción manual está en `docs/EXCEPCION-A0-2026-12-09.md` y caduca cuando CI/CD despliegue `vps/projection`.
- Un HTTP 200, un ACK `observed`, un HUD verde o una salida 4K **no** prueban presentación ni filtros aplicados.

## 5. Agentes de dominio y no-bloqueo

La directiva `docs/QUALITY-DIRECTIVE.md` (§3, §16) nombra A1–A8 y sus límites. Reglas operativas:

- **Presupuesto de recursión**: 3 nodos por agente, 1 nivel; dedupe por huella `sha1(dominio|hipotesis|params)`; poda a los 2 hijos sin ganancia.
- **Sonda válida** solo si declara las cinco condiciones de §16.4 (reproducible, falsable, ≤15 min, medible, cierra en imagen). Sin declaración no se ejecuta.
- **A7 certifica la puerta óptica** (§16.5): fotograma congelado, misma fuente/perfil, tres ROIs y par nativo/candidato en la misma sesión. A7 puede rechazar una captura no admisible; sin ella el resultado es **N/D** aunque el log esté limpio.
- **A1 y A5 arrancan en paralelo** a los carriles t1/t2: A1 solo semántica de `video-filter` en VLC/FFmpeg; A5 solo parser de opciones de OTT y manejo de excepciones. No se bloquean entre sí.
- **Registro** en `work/ott-rea/tree/<dominio>.jsonl` (fuera del repo); deuda con sonda de retorno obligatoria (§16.7).
