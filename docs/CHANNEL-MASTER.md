# APE Channel Master — puente VPS↔API y URLs internas por canal

Estado: **implementado y desplegado** (AURE CONVERGED). OTT no se toca; el proveedor Xtream ya cargado es la única fuente; no hay listas en la entrega.

## 1. Componentes

| Pieza | Archivo | Papel |
|---|---|---|
| Ensamblador puro | `server/channel_master.py` | objetos `Channel/Variant/Profile/Recipe/Gate`; parseo de manifiestos; selección real; veto; token HMAC; fragmento mono-canal |
| Referencia LAB | `server/LAB-Maestro-v9.4.2.json` | ingerido del libro **APE - Maestro integrado de calidad sintética** (43 hojas, sha256 `4892103a…`): 12 perfiles, 84 variantes de etapa (L1–L7) con cadena completa, 60 celdas de raster (NOT_VERIFIED), 13 normas 9.5.1, cascada de códecs (13 tiers), niveles premium (9), decisiones (7) y puertas (7) |
| Bridge root | `server/channel_bridge.py` | lee el registro 0600, sincroniza `player_api`, ensambla, sondea, acuña tokens; 127.0.0.1:8792 |
| API pública | `server/server.py` | rutas `/ape/ott/master/*` (token de lectura), proxy loopback, sin URLs de proveedor |
| Servicio/nginx | `vps/channel-bridge/` | unit systemd, snippet `location ^~ /ape/ch/`, `install.sh`, `rollback.sh` |
| Doctrina | `AGENTS.md`, `SOP.md` | prohibición absoluta de listas; verificación en CI |

## 2. Contratos (objetos/arrays)

```
Channel {id, account, stream_id, name, group, logo, tvg_id}
Variant {idx, width, height, codec, bandwidth, fps, hdr,
         codec_tier {tier, level, capacity}}
Profile {id, name, class, track, fps, threshold, stages, canvas}
Recipe  {channel, profile, delivery{source: master|source_single|provider_ts|none,
         variant, track, bl_video_track, delivery_height, player_cap,
         filters:"not_applied"}, headers, buffer, internal_url, gates[], status}
Probe   {at_unix, manifest_status, ttfb_ms, variants, media_only, segments,
         segment_status, variant_manifest_status, ts_status, error}
Selection {profile, auto, base, class, rule, premium, escalated, measured_height, default}
```

## 3. La maestra

1. **Slot del canal sintonizado** (sin red): escalera real del envoltorio (`ape-pulse-wrap.js:72-87`) sobre `<nombre> <grupo>` con `\b`, en orden 8K→4K→FHD→HD→SD, defecto P3; un token premium (DAZN/ESPN/SKY/HBO/UFC/NBA/F1/DISNEY/NETFLIX) sube un escalón. Si el manifiesto declara variantes reales, **la altura medida manda sobre el nombre**. Los perfiles `.5` (6K emulados) son elección explícita, nunca automáticos.
2. Manifiesto real del proveedor (UA OTT, timeout 2 s).
3. Variantes reales del master o `source_single` si es media playlist.
4. Filtro `height ≤ min(track del perfil, cap del reproductor 2160)`; orden altura desc → codec H265>AV1>H264 → bitrate desc; nunca upscale.
5. Receta: `video-track`, `bl-video-track` (todas las resoluciones estrictamente superiores), cabeceras, búfer del perfil y threshold.
6. Probe: manifiesto, TTFB, variante, primer segmento y endpoint TS del canal.
7. **Cadena HLS no reproducible** (primer segmento 4xx) **con TS 200 MPEG-TS** → entrega `provider_ts`: el fragmento apunta al TS, la altura queda `N/D` y no se declara veto por variante (la geometría del TS no se midió). Si tampoco hay TS → `ASSEMBLED_FAIL`.
8. Gates; sin manifiesto ni TS, o sin variante real → `ASSEMBLED_FAIL`; sin medición → `N/D`. Sin fallback silencioso.

Los stages LAB (84) y las celdas de raster (60) son **referencia**: la entrega es nativa y se declara `filters: not_applied`. No se declara 8K cuando el cap es 2160.

## 4. API (token de lectura, `Bearer`)

- `GET /ape/ott/master/state` — cuentas, 26.525 canales, 12 perfiles, LAB 12/84/60/13.
- `GET /ape/ott/master/slots` — **los 26.525 canales mapeados a su setting** sin red: conteo por perfil, canales premium, digest idempotente (mismo catálogo → mismo digest) y muestra.
- `GET /ape/ott/master/profiles` — los **12 settings** con sus 84 variantes de etapa (cadena completa por etapa) y 60 celdas, la escalera, los tokens premium, la versión y procedencia del LAB y las secciones integradas (cascada de códecs, niveles premium, decisiones, puertas).
- `GET /ape/ott/master/channels?offset&limit` — objetos canal sin URL.
- `GET /ape/ott/master/channel/<id>` — receta + probe + `selection` (slot automático); `?p=P3` fija un perfil. Sin host del proveedor.
- `GET /ape/ott/master/matrix?ids=&profiles=` — por defecto **10 canales repartidos por el catálogo, un slot por canal**; con `profiles=` explícitos compara esos perfiles. Un probe por canal (manifiesto + segmento + TS).
- `GET /ape/ott/master/align` — recibo de alineación en runtime: versión y procedencia del LAB, conteos, digest de settings, mapa de slots y comprobación de capacidad del códec por perfil (`codec_capacity`).
- `GET /ape/ott/master/token/<id>` — URL interna mono-canal con el slot del canal; `?p=` fija el perfil.

404 sin auth; 503 si el bridge está caído.

## 5. URL interna

`https://iptv-ape.duckdns.org/ape/ch/<token>.m3u8` → nginx → bridge.
Token: `base64url({v,a,s,p,e}) + "." + HMAC-SHA256`; clave `/etc/ape-channel-bridge.key` (0600 root); TTL 300 s; un token = un canal; fragmento con **1** `#EXTINF` (nunca multi-canal).
- Entrega HLS: URL de la variante, `video-track`, `bl-video-track` y `#EXTHTTP`.
- Entrega `provider_ts`: URL del TS del canal, sin `video-track`/`bl-video-track` (geometría no medida), con `#EXTHTTP`.
El reproductor pide el TS al proveedor desde su propia IP; el bridge no proxya medios.

## 6. Operación

- Despliegue del código: `reconcile-aure <sha>` (AURE).
- Instalación del servicio: `vps/channel-bridge/install.sh` (idempotente; backup en `/root/ape-channel-bridge-backup-*`; `nginx -t`; health de canales, API, token y fragmento).
- Rollback: `vps/channel-bridge/rollback.sh` (retira unit y `/ape/ch/`; conserva las claves).
- Secretos: `/etc/ape-channel-bridge.key` (0600 root) y `/etc/ape-channel-bridge.local.token` (0640 root:ape-ott-api). Nunca se imprimen.

## 7. Anti-listas

- `AGENTS.md`: prohibición absoluta de pedir/crear/entregar listas al operador.
- `SOP.md`: doctrina y contrato.
- `python tests/test-no-lists.py`: solo el catálogo interno y el fragmento pueden contener `#EXTINF`; el fragmento debe ser mono-canal; una fixture multi-canal se rechaza; la API no renderiza listas.

## 8. Evidencia de aceptación (2026-12-09)

- `master/state`: 26.525 canales, cuenta `principal`, 12 perfiles, LAB 12/84/60/13, sin error.
- **Los 26.525 canales tienen slot** (`master/slots`, sin red): P0 584 · P1 964 · P2 1.447 · P3 14.934 · P4 8.458 · P5 138; **2.642 canales premium**; digest `65e66e23a6da…` idéntico en dos llamadas consecutivas (idempotencia del catálogo).
- **12 settings con sus variantes**: `/profiles` devuelve 12 perfiles, **84 variantes de etapa (12×7)** con cadena completa por etapa, **60 celdas de raster (12×5)** todas `NOT_VERIFIED`, **13 normas 9.5.1**, la escalera, los 9 tokens premium y las secciones integradas (13 tiers de cascada de códecs HEVC Main 10 hasta L6.2/8K@120, 9 niveles premium, 7 decisiones, 7 puertas). Digest `c2bf977d…`, estable y sin cambio respecto a la maestra anterior: la ingesta añade referencia y procedencia, no altera la selección.
- **Maestro integrado ingerido**: `APE - Maestro integrado de calidad sintética.xlsx`, **43 hojas**, sha256 `4892103a2cbd…`; `master/profiles` publica `version: 9.4.2-integrated`, esa procedencia y el digest.
- Matriz por defecto: **10 canales repartidos por todo el catálogo, un slot por canal**, **10/10 `ASSEMBLED` `provider_ts`** (5,87 s y 8,15 s en dos corridas; P4/P3/P2 según cada canal). No es una muestra fija ni canales replicados. Un canal muerto (`100nltv.nl-392229`, 8K+) da `ASSEMBLED_FAIL`: fail-closed.
- Canales reales resueltos: `100nltv.nl` HD→P4; `espn3.nl-1084610` ESPN HD→**P3** (base P4, escalado por premium); `principal-1090736` FHD→P3; `principal-859395` →P2.
- **Cadena HLS del proveedor no reproducible (medido)**: el `.m3u8` responde 200 (media playlist, 6 segmentos) pero el primer segmento responde **403 (CDN PROXY SERVICE)** con cualquier UA/Referer, desde el VPS **y desde la IP residencial del operador**. El endpoint TS del mismo canal responde **200 `video/mp2t` con sync `0x47`** desde ambos.
- Fragmento público de la entrega TS: 200, 240 B, 1 `#EXTINF`, 1 `#EXTM3U`, sin `video-track`/`bl-video-track`, con `#EXTHTTP` y URL `.ts`.
- **Extremo a extremo desde la IP residencial**: fragmento 200 → TS 200 `video/mp2t`, 131.072 B, 50/50 paquetes con sync.
- **Reproducción decodificada (no solo HTTP 200)**: sobre el TS entregado, `ffprobe` identifica **H.264 1920×1080 @ 29,97 fps + AAC** y `ffmpeg` decodifica **146 fotogramas en 5,00 s** (exit 0). Canal `principal-1090736`.
- Canal `principal-2427` (TELE MEDELLÍN): `.ts` 200; `principal-2425`: `.ts` 407 → `ASSEMBLED_FAIL` (fail-closed, sin inventar).
- Canal con manifiesto inaccesible: `ASSEMBLED_FAIL` con probe `HTTPError` (fail-closed).
- API pública: `slots` 200 (0,30 s, 24.652 B), `profiles` 200 (0,03 s, 18.861 B), `channel` auto 200 (1,71 s), `matrix` 200 (6,56 s). Sin host del proveedor ni `/live/`.
- Auditoría completa: 37 módulos, 346 pruebas, 0 fallos.
- AURE `CONVERGED` en `eac3ec4`, 54 ficheros de servidor sin drift; bridge reiniciado y activo. Evidencia del slot en `work/channel-master/slots-20261209.json`.
- **Device (ADB, 2026-12-09 14:18 -05)**: MiTV-AFMU1, Android 14/API 34, 3840×2160@50 Hz. UNIFIED **699** (`4.0.7-unified-699-media-session-bridge`, sha256 `cd2d3159…`, firmante `1935b440…`), OTT 1.7.6.1 (26110708), LiveOSD 8 (2.6), AURE 2 (1.1), RendererLab 5 (2.3). AURE desea el pin **689** → `BLOCKED_NEWER`: el device va por delante del pin. No se promovió, instaló ni cambió nada en el device. OTT está en `PlayerActivity` con MediaSession `active=false`, `ERROR(7) "Audio por Bluetooth desconectado"` y sin metadatos.

## 9. La médula espinal de la calidad

El libro **APE - Maestro integrado de calidad sintética** (43 hojas, sha256 `4892103a…`) es la fuente única de la capa de calidad. `server/LAB-Maestro-v9.4.2.json` es su proyección versionada y `master/profiles`/`master/align` la publican. Cambiar calidad = cambiar el libro → regenerar el JSON → pasar las pruebas de integridad (12 perfiles, 84 variantes con filtro y cadena, 60 celdas `NOT_VERIFIED`, 13 normas, 13 tiers de códec, 9 niveles premium, 7 decisiones, 7 puertas, sha256 del libro) → desplegar. Ningún otro artefacto puede declarar perfiles, etapas o normas por su cuenta.

`master/align` devuelve en runtime la versión y procedencia del LAB, los conteos, el digest de settings, el mapa de slots del catálogo y la capacidad de códec de cada perfil contra la cascada del libro. Hoy: **documento alineado (12/84/60/13) y 12/12 perfiles cubiertos** por un tier de la cascada.

## 10. No-objetivos

Listas para OTT; cambiar la cuenta o el proveedor; proxy de segmentos; recodificar; filtros/shader sobre OTT; ADB. Que OTT consuma las URLs internas exige apuntar su cuenta al bridge: fase posterior con autorización aparte.
