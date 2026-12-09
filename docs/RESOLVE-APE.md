# Resolver APE 2.0 — reinvención alineada al LAB/SSOT

Estado: **implementado, probado (70/70) y desplegado**. `/var/www/html/resolve.php`
mide 8.728 B y sha256 `3369874f…`, idéntico a `vps/production_mirror/resolve.php`;
el cerebro lo observa como hecho de plataforma (`ape.brain.platform/1`). Sustituye
funcionalmente al resolver anterior (sha `31e13a03…`, 42.620 B, hoy solo copia de
rollback) conservando el contrato del llamador
(`resolve_quality_unified.php` hace `require` para la rama M3U).

## 1. Por qué se reinventa y no se parchea

Medido en la revisión del 9-dic sobre el resolver anterior (hoy copia de rollback):

- el fichero desplegado decodifica `channels_map.json` (28,3 MB) en cada
  petición y el shim CMAF lo vuelve a decodificar: TTFB ~466 ms, p50 537 ms;
- `normalizeProfile()` solo conoce `p0..p5`, así que los seis `.5` caían a AUTO;
- `autoProfile()` mapea 8K→P1 y 4K→P2 (el LAB dice P0=8K y P1=4K);
- `bl-video-track="1920x1080,1280x720,854x480"` es un literal fijo: P3/P4/P5
  vetaban su propia pista;
- `codec='hard,system,soft_vlc'` es vocabulario de Ajustes, no atributo de canal
  verificado en la APK;
- el cuerpo pesa 8.616 B por 99 cabeceras `X-*` que OTT no consume.

## 2. Contrato

`GET /resolve.php?ch=<id>&p=<perfil>&url=<url>&mode=<opcional>&name=<opcional>`

- **M3U (por defecto)**: fragmento para OTT, **sin `#EXTM3U`** (evita el 512).
- **JSON (`mode=json`)**: decisión sin tocar el vídeo.

El perfil se resuelve así: `p` válido (12 perfiles, `p0…p5.5`) → `request`;
`AUTO`/vacío → heurística por nombre (`8K→P0`, `4K/UHD→P1`, `FHD→P3`, `HD→P4`,
`SD→P5`, resto `P3`) → `auto`; valor inválido → `P3` con
`X-APE-Profile-Source: fallback` (degradación visible, no silenciosa).

## 3. Perfiles (LAB/SSOT)

| Perfil | Pista real | FPS | Perfil | Pista real | FPS |
|---|---|---|---:|---|---:|
| P0 | 7680x4320 | 30 | P3 | 1920x1080 | 60 |
| P0.5 | 7680x4320 | 60 | P3.5 | 1920x1080 | 60 |
| P1 | 3840x2160 | 60 | P4 | 1280x720 | 30 |
| P1.5 | 3840x2160 | 60 | P4.5 | 1280x720 | 60 |
| P2 | 3840x2160 | 30 | P5 | 854x480 | 30 |
| P2.5 | 3840x2160 | 60 | P5.5 | 854x480 | 60 |

`bl-video-track` es una **veto-list**: se listan las resoluciones de la escalera
canónica **estrictamente superiores** a la pista del perfil (las 4 inmediatas),
nunca la propia ni las inferiores. Así OTT no sube por encima del techo y P3/P4/P5
dejan de vetarse a sí mismos: 0 autoconflictos en los 12 perfiles (probado).

## 4. Respuesta

```
#EXTINF:-1 video-track="3840x2160" bl-video-track="854x480,1280x720,1920x1080,2560x1440",<nombre>
#EXTHTTP:{"User-Agent":"…","Referer":"…","Origin":"…"}
#EXTVLCOPT:http-user-agent=…
#EXTVLCOPT:http-referrer=…
#EXTVLCOPT:http-origin=…
<url del proveedor>
```

Sin atributo `codec`: OTT usa su ajuste global; el vocabulario de ajustes no está
verificado como atributo por canal. Sin `#EXTM3U`. Cabeceras de respuesta:
`X-APE-Profile`, `X-APE-Profile-Source`, `X-APE-Track`, `X-APE-Cache`,
`X-APE-Bytes`. Cuerpo típico **< 700 B** frente a 8.616 B.

## 5. Rendimiento y memoria

- Si la petición trae `url` (el generador la envía), la respuesta es **O(1)**:
  no se lee el mapa de 28 MB. Eso elimina por sí solo el peaje de ~466 ms.
- Si falta `url`, se intenta el mapa (`APE_CHANNEL_MAP`, APCu 30 min) y se
  responde 400 JSON si no hay URL válida: nunca un fragmento roto.
- APCu cachea el fragmento 30 s (`X-APE-Cache: HIT/MISS/BYPASS`). Sin APCu
  funciona igual.

## 6. Pruebas

`tests/test-resolve-ape.php` con PHP 8.3: **70/70** comprobaciones —
normalización de los 12 perfiles, heurística AUTO, tabla de pistas, `bl` sin
autoconflicto y estrictamente inferior, fragmento sin `#EXTM3U`/`codec`, tamaño,
determinismo, validación de URL, rama JSON y error 400 sin fragmento.

```
C:\...\work\ott-rea\tools\php\php.exe -l vps\production_mirror\resolve.php
C:\...\work\ott-rea\tools\php\php.exe tests\test-resolve-ape.php
```

## 7. Despliegue (medido)

El web root no está en el ámbito gestionado por AURE (`server/` y `grain-x/`), así
que este cambio **no** viaja por `reconcile-aure`. El despliegue no se recuerda:
el cerebro lo relee en cada tick y lo expone como hecho de plataforma.

Estado medido (2026-12-09):

- `/var/www/html/resolve.php` = 8.728 B, sha256 `3369874f…`, mtime 12:03:21 UTC;
- idéntico byte a byte a `vps/production_mirror/resolve.php` (8.728 B, mismo sha256);
- copia de rollback: `/var/www/html/resolve.php.bak-20261209T120142` (42.620 B,
  el resolver anterior `31e13a03…`); rollback = `install` de esa copia, sin
  reiniciar servicios.

Alternativa de alcance futuro: incluir `/var/www/html/resolve.php` en el
manifiesto AURE para que también viaje por CI/CD. No se hace en este cambio.

## 8. Límites

- No elige codec del reproductor ni aplica efectos: solo declara pista/perfil.
- La heurística AUTO es por nombre de canal; un nombre engañoso puede asignar un
  perfil mayor o menor, visible en `X-APE-Profile-Source`.
- No sustituye al planificador 9.5.1: el perfil es una etiqueta de pista, no una
  autorización de escalado.
- No probado contra el proveedor real ni con OTT; probado con PHP 8.3 y fixtures.

