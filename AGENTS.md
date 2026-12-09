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
- **Entrega medida**: si el primer segmento de la cadena HLS responde 4xx y el endpoint TS del mismo canal responde 200 MPEG-TS, la entrega es `provider_ts` (altura `N/D`, sin veto por variante, fragmento sin `video-track`). Si tampoco hay TS → `ASSEMBLED_FAIL`. El TS se pide al proveedor desde la IP del reproductor; el bridge no proxya medios.
- **Fail-closed**: sin manifiesto ni TS = `ASSEMBLED_FAIL`; sin variante real = `ASSEMBLED_FAIL`; sin medición = `N/D`. Prohibido el fallback silencioso.
- **Sin credenciales** en respuestas, logs o tokens; solo el fragmento interno del reproductor lleva la URL del proveedor.

## 3. API

- `GET /ape/ott/master/state` — cuentas, canales, perfiles y LAB.
- `GET /ape/ott/master/channels?offset&limit` — objetos canal (sin URL).
- `GET /ape/ott/master/channel/<id>?p=P3` — receta + probe, sin host del proveedor.
- `GET /ape/ott/master/matrix?ids=&profiles=` — matriz canal×perfil.
- `GET /ape/ott/master/token/<id>?p=P3` — URL interna mono-canal.
- Todas con `Authorization: Bearer <token de lectura>`; `404` sin auth; `503` si el bridge está caído.

## 4. Verificación obligatoria

- `python tests/test-no-lists.py` — falla si aparece un emisor multi-canal fuera del catálogo interno o si el fragmento deja de ser mono-canal.
- `python tests/test-channel-master.py tests/test-channel-bridge.py` — maestra y bridge, incluida la entrega `provider_ts` y el fail-closed cuando HLS y TS fallan.
- `python tools/audit/verify-all.py` — auditoría completa.
- `bash -n vps/channel-bridge/install.sh vps/channel-bridge/rollback.sh`.
- Un HTTP 200, un ACK `observed`, un HUD verde o una salida 4K **no** prueban presentación ni filtros aplicados.
