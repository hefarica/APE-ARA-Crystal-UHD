# Catálogo Xtream → JIT (idempotente y multi-cuenta)

Estado: **implementado en `server/xtream_catalog.py` con 6 pruebas**; no desplegado.
Cierra la causa del incidente del 9-dic: la lista servida cayó a 3 canales y
`ape-jit-reconcile` abortó por suelo (fail-closed correcto, pero sin catálogo).

## 1. Idea

La lista servida deja de depender de un fichero manual o de un panel que puede
quedar a medias. Se construye **desde las cuentas Xtream** que el operador tenga
asociadas, en cada pasada:

```
registro de cuentas (JSON)  ->  server/xtream_catalog.py  ->  /var/www/lists/APE_LISTA_<ts>_XTREAM.m3u8
                                                                        |
                                                              ape-pulse-sync (envuelve con /pulse)
                                                                        |
                                                              /var/www/lists/pulse/APE_LISTA_*.m3u8
                                                                        |
                                                              ape-jit-reconcile (espejo atómico)
```

`ape-jit-reconcile` no se toca: sigue leyendo la lista servida, aplicando sus
guardas (95 % en misma lista, `FLOOR_DURO 100`, guarda de reescritura de origen) y
publicando la release con un único `rename()` del symlink `current`.

## 2. Registro de cuentas

Ruta prevista en VPS: `/var/lib/ape-ott-api/xtream-accounts.json` (0600,
`root:ape-ott-api`). **Nunca se versiona en Git.**

```json
{
  "schema": "ape.xtream.accounts/1",
  "accounts": [
    {
      "id": "principal",
      "label": "Proveedor principal",
      "base_url": "http://host:puerto",
      "username": "USUARIO",
      "password": "CLAVE",
      "enabled": true,
      "output": "m3u8"
    }
  ]
}
```

- **Alta**: se añade un objeto y la siguiente pasada incorpora sus canales.
- **Baja**: se borra el objeto (o `enabled:false`) y sus canales desaparecen; el
  reconciliador deja traza nominal en `channels_dropped.txt`.
- `output`: `m3u8` (por defecto) o `ts`.
- El registro admite N cuentas; la salida es la misma forma con 1 o con N
  (isomorfismo).

## 3. Propiedades

| Propiedad | Cómo se cumple |
|---|---|
| **Idempotente** | mismo registro → mismo contenido; con `--skip-unchanged` no reescribe si el sha256 no cambió. |
| **Polimórfico** | acepta cualquier proveedor Xtream: categorías opcionales, campos ausentes, `stream_id` numérico, iconos vacíos. |
| **Anamórfico** | conserva nombre, grupo, logo y `tvg-id` tal como llegan; no inventa geometría ni perfil (eso lo decide el planificador/resolver). |
| **Isomorfo** | orden determinista por `(cuenta, stream_id)`; la lista tiene siempre el mismo encabezado y la misma estructura. |
| **Fail-closed** | si el total queda por debajo de `--floor` (100), no publica y sale con código 3. |
| **Atómico** | escribe temporal + `os.replace`; nombre único por milisegundo. |
| **Sin fugas** | no imprime credenciales; solo cuentas OK/error y conteos. |

## 4. Invocación

```bash
python3 /opt/ape-ott-api/xtream_catalog.py \
  --registry /var/lib/ape-ott-api/xtream-accounts.json \
  --out /var/www/lists --floor 100 --skip-unchanged
```

Códigos: `0` publicado o sin cambios · `2` registro ausente/inválido · `3` suelo.

## 5. Integración propuesta en el VPS (una sola vez)

1. `ape-xtream-catalog.timer` cada 5 min → `ape-xtream-catalog.service` ejecuta el
   comando anterior.
2. `ape-pulse-sync.timer` (ya existe) envuelve la lista nueva en
   `/var/www/lists/pulse/`.
3. `ape-list-phantom-repair.timer` y `ape-jit-reconcile.timer` (ya existen)
   consumen el resultado. El orden natural de timers basta; si se quiere
   determinista, el servicio del catálogo puede terminar con
   `systemctl start ape-pulse-sync.service` y `systemctl start ape-jit-reconcile.service`.

Unidades (contenido a instalar, no instaladas en esta revisión):

```ini
# /etc/systemd/system/ape-xtream-catalog.service
[Unit]
Description=APE - catalogo Xtream multi-cuenta -> lista servida
After=network-online.target
[Service]
Type=oneshot
User=root
ExecStart=/usr/bin/python3 /opt/ape-ott-api/xtream_catalog.py --registry /var/lib/ape-ott-api/xtream-accounts.json --out /var/www/lists --floor 100 --skip-unchanged
Nice=19
```

```ini
# /etc/systemd/system/ape-xtream-catalog.timer
[Unit]
Description=APE - catalogo Xtream cada 5 min
[Timer]
OnBootSec=60s
OnUnitActiveSec=300s
AccuracySec=15s
[Install]
WantedBy=timers.target
```

## 6. Despliegue por la vía sancionada

- El fichero vive en `server/` (ámbito gestionado), por lo que entra en el
  manifiesto AURE y `reconcile-aure <SHA40>` lo copia a `/opt/ape-ott-api/`.
- El registro de cuentas y las unidades systemd son **estado privado del VPS**:
  se crean una vez con autorización del operador y no pasan por Git.
- Rollback del catálogo: borrar la última `APE_LISTA_*_XTREAM.m3u8`; el
  reconciliador vuelve a la lista anterior. Rollback de código: SHA anterior en
  `reconcile-aure`.

## 7. Límites declarados

- No sustituye el `ape-pulse-sync`: la lista sin envolver no la consume el JIT.
- El catálogo es tan bueno como las credenciales: una cuenta caída se reporta
  como error, no inventa canales.
- No decide perfiles ni geometría (lo hace el planificador 9.5.1 con observación
  real); no aplica efectos.
- No se ha probado contra producción todavía: 6/6 pruebas con proveedores mock.
