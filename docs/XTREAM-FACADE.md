# Xtream Facade — herencia multi-cuenta + canal de laboratorio

Estado: **implementado y probado (4/4); no desplegado.** Cierra la vía que pediste:
nada de listas; el sistema hereda los Xtream Codes activos y añade el canal de
prueba dentro del mismo catálogo Xtream.

## Qué hace

`server/xtream_facade.py` habla el protocolo Xtream (`player_api.php`, `get.php`,
`/live/…`) y por dentro:

1. **Hereda N cuentas Xtream** desde el registro privado
   (`/var/lib/ape-ott-api/xtream-accounts.json`, mismo esquema que usa el
   catálogo). Se pueden añadir o quitar cuentas sin tocar código; la siguiente
   pasada del índice las incorpora o las retira.
2. Fusiona categorías y canales de todas las cuentas en un único catálogo.
3. **Inyecta canales de laboratorio** declarados en `lab_channels`, servidos
   directamente por el façade (no dependen de ningún proveedor).
4. Aplica los techos de perfil del LAB al servir el HLS y oculta las URLs del
   proveedor con tokens opacos.

Configuración mínima:

```json
{
  "bind": "127.0.0.1", "port": 8791,
  "public_base": "https://iptv-ape.duckdns.org",
  "facade": {"username": "ape", "password": "…"},
  "registry_path": "/var/lib/ape-ott-api/xtream-accounts.json",
  "lab_channels": [
    {"id": 900001, "name": "APE LAB", "group": "APE LAB",
     "url": "https://iptv-ape.duckdns.org/pulse-lists/ape-lab-20261209-g1a/clip/index.m3u8"}
  ]
}
```

## Pruebas (locales, sin VPS)

`tests/test-xtream-facade.py`: **4/4**

- `get_live_streams` incluye el canal del proveedor (101) **y** el de laboratorio (900001);
- el canal de laboratorio se sirve por `/live/.../900001.m3u8` con segmentos
  reescritos a tokens;
- el segmento de laboratorio se proxya (bytes reales);
- el canal del proveedor sigue funcionando.

## Despliegue propuesto (requiere autorización)

1. Unidad `ape-xtream-facade.service` (usuario `ape-ott-api`, `ProtectSystem=strict`,
   `MemoryMax=192M`, `ExecStart=/usr/bin/python3 /opt/ape-ott-api/xtream_facade.py --config /etc/ape-xtream-facade.json`).
2. `location ^~ /xtream/` en nginx → `127.0.0.1:8791`, bloqueado a `X-APE-…`/token
   o al menos solo HTTPS. Sin tocar `/lists`, `/pulse` ni el proveedor activo.
3. En OTT: **una cuenta Xtream** apuntando al façade (host/clave), no una lista.
   Es el único modo técnico de que el canal de laboratorio entre al catálogo sin
   listas; el operador puede revertir a su proveedor original cuando quiera.

## Límites

- No se ha probado con OTT ni en el VPS; solo pruebas locales con proveedores mock.
- Requiere las credenciales de las cuentas Xtream a heredar. Hoy el registro solo
  tiene `line.mytvtvone.com`; faltan las otras dos.
- El proxy de segmentos no reescribe contenido; aplica techos de variante, no
  filtros de imagen.

## Pruebas negativas añadidas (7/7)
- proveedor caído no rompe el catálogo (el canal lab sigue);
- contraseña de fachada incorrecta → auth 0;
- canal inexistente → 404;
- canal real y canal lab conviven.
