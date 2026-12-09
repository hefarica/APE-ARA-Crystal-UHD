# APE Channel Master — puente VPS↔API y URLs internas por canal

Estado: **implementado y desplegado** (AURE CONVERGED). OTT no se toca; el proveedor Xtream ya cargado es la única fuente; no hay listas en la entrega.

## 1. Componentes

| Pieza | Archivo | Papel |
|---|---|---|
| Ensamblador puro | `server/channel_master.py` | objetos `Channel/Variant/Profile/Recipe/Gate`; parseo de manifiestos; selección real; veto; token HMAC; fragmento mono-canal |
| Referencia LAB | `server/LAB-Maestro-v9.4.2.json` | 12 perfiles, 84 variantes de etapa (L1–L7), 60 celdas de raster, 13 normas 9.5.1 |
| Bridge root | `server/channel_bridge.py` | lee el registro 0600, sincroniza `player_api`, ensambla, sondea, acuña tokens; 127.0.0.1:8792 |
| API pública | `server/server.py` | rutas `/ape/ott/master/*` (token de lectura), proxy loopback, sin URLs de proveedor |
| Servicio/nginx | `vps/channel-bridge/` | unit systemd, snippet `location ^~ /ape/ch/`, `install.sh`, `rollback.sh` |
| Doctrina | `AGENTS.md`, `SOP.md` | prohibición absoluta de listas; verificación en CI |

## 2. Contratos (objetos/arrays)

```
Channel {id, account, stream_id, name, group, logo, tvg_id}
Variant {idx, width, height, codec, bandwidth, fps, hdr}
Profile {id, name, class, track, fps, threshold, stages, canvas}
Recipe  {channel, profile, delivery{source: master|source_single|provider_ts|none,
         variant, track, bl_video_track, delivery_height, player_cap,
         filters:"not_applied"}, headers, buffer, internal_url, gates[], status}
Probe   {at_unix, manifest_status, ttfb_ms, variants, media_only, segments,
         segment_status, variant_manifest_status, ts_status, error}
```

## 3. La maestra

1. Canal como objeto desde el array del bridge.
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
- `GET /ape/ott/master/channels?offset&limit` — objetos canal sin URL.
- `GET /ape/ott/master/channel/<id>?p=P3` — receta + probe (`segment_status`, `ts_status`); sin host del proveedor.
- `GET /ape/ott/master/matrix?ids=&profiles=` — un probe por canal (manifiesto + segmento + TS), matriz de celdas con `source`.
- `GET /ape/ott/master/token/<id>?p=P3` — URL interna mono-canal.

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
- **Cadena HLS del proveedor no reproducible (medido)**: el `.m3u8` responde 200 (media playlist, 6 segmentos) pero el primer segmento responde **403 (CDN PROXY SERVICE)** con cualquier UA/Referer, desde el VPS **y desde la IP residencial del operador**. El endpoint TS del mismo canal responde **200 `video/mp2t` con sync `0x47`** desde ambos.
- Matriz **5 canales del operador × 12 perfiles = 60/60 `ASSEMBLED`**, todos `source: provider_ts`, `segment_status: 403`, `ts_status: 200` (**4,03 s** con probe concurrente). Evidencia en `work/channel-master/verify-ts-20261209.json`.
- Fragmento público de la entrega TS: 200, 240 B, 1 `#EXTINF`, 1 `#EXTM3U`, sin `video-track`/`bl-video-track`, con `#EXTHTTP` y URL `.ts`.
- **Extremo a extremo desde la IP residencial**: fragmento 200 → TS 200 `video/mp2t`, 131.072 B, 50/50 paquetes con sync.
- **Reproducción decodificada (no solo HTTP 200)**: sobre el TS entregado, `ffprobe` identifica **H.264 1920×1080 @ 29,97 fps + AAC** y `ffmpeg` decodifica **146 fotogramas en 5,00 s** (exit 0). Canal `principal-1090736`.
- Canal `principal-2427` (TELE MEDELLÍN): `.ts` 200; `principal-2425`: `.ts` 407 → `ASSEMBLED_FAIL` (fail-closed, sin inventar).
- Canal con manifiesto inaccesible: `ASSEMBLED_FAIL` con probe `HTTPError` (fail-closed).
- API: receta sin host del proveedor ni `/live/`.
- Auditoría completa: 37 módulos, 328 pruebas, 0 fallos.
- AURE `CONVERGED` en `0abecad`, 54 ficheros de servidor sin drift; bridge reiniciado y activo.
- CI GitHub en `f6068ea`: `api-release`, `reconcile` y `regression audit` en verde.

## 9. No-objetivos

Listas para OTT; cambiar la cuenta o el proveedor; proxy de segmentos; recodificar; filtros/shader sobre OTT; ADB. Que OTT consuma las URLs internas exige apuntar su cuenta al bridge: fase posterior con autorización aparte.
