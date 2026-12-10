# SOP operativo — cartucho/maestra (runbook)

| Campo | Valor |
|---|---|
| Documento | `docs/cartucho/SOP.md` (d2) |
| Versión | 1.0.0 · 2026-12-10 |
| Alcance | operación end-to-end del cartucho/maestra en el VPS: Xtream → catálogo → JIT → maestra → cartucho mono-canal → proyección → gate/inyector → envoltorio A0 → device |
| Base | `main` = `3458e93`; envoltorio y post en rama `t35/unified-projection` = `4ecfb3a` (G-02) |
| Fuentes | inventario d0 (`work/docs-wing/d0/INVENTORY.md`, `sources.json`, 101 fuentes, ids `DOC-nn`/`CODE-nn`) |
| Estado | **operativo con lagunas declaradas** (§0.3). Nada de este SOP se ejecuta en producción sin A0. |

> **Regla de oro:** una afirmación sin medición es **N/D**, no un éxito. Cada paso
> de este runbook termina con una **verificación** que produce un valor medible
> (código de salida, sha256, conteo, recibo). Si la verificación no se ejecuta, el
> paso **no está hecho**.

---

## 0. Cómo leer este SOP

### 0.1 Niveles de evidencia (heredados de d0)

| Nivel | Qué es | Vale como prueba de |
|---|---|---|
| **N0** doctrina | `AGENTS.md`, `docs/QUALITY-DIRECTIVE.md`, este SOP | lo que se **debe** hacer |
| **N1** contrato | `docs/CHANNEL-MASTER.md`, `docs/BRAIN-ADVICE-CONTRACT.md`, `docs/XTREAM-CATALOG.md`, `docs/QUALITY-BRAIN.md`, `docs/RESOLVE-APE.md` | la **forma** del contrato |
| **N2** estático | código versionado (`server/`, `tools/`, `vps/`, `tests/`) | lo que el código **haría** |
| **N3** laboratorio | `work/` (auditorías, pruebas, fixtures) | lo medido **fuera** de producción |
| **N4** producción | recibos y mediciones en el VPS con el comando + hora | lo que **es** ahora |

Una fila N2 nunca se cita como si fuera N4. Un recibo N4 caduca: se vuelve a medir.

### 0.2 Notación

- `$` = shell en el VPS como `root` **solo por la vía sancionada** (§0.4).
- `repo/` = checkout del repositorio; `rama:` = rama donde vive el fichero.
- `[DOC-nn]` = fuente del inventario d0; `[CODE]` = ruta de código citada.
- **N/D** = no medido / no aplica / pendiente declarado. **Nunca** se sustituye por
  un valor plausible.
- **cartucho** = el **objeto mono-canal** resuelto (receta + probe + `selection`)
  que el bridge sirve en `/ape/ch/<token>.m3u8`. **«Cartucho/maestra»** nombra el
  **conjunto documental** (SSOT + GLOSARIO + README + SOP + EVIDENCIA), no un
  segundo objeto. **Maestra** = el catálogo/slots (`master/*`). **Proyección** =
  la lista `.m3u8` servida. No se usan como sinónimos.

### 0.3 Lagunas declaradas (no las tapes con una afirmación)

| Id | Laguna | Consecuencia operativa |
|---|---|---|
| G-01 | `docs/cartucho/` no existía; el ala ya está **commiteada en ramas**: SSOT `docs/d1-ssot` = `0e3a79a`, SOP `docs/d2-sop` = `a704402`, README `docs/d3-readme` = `44e2fd6`, GLOSARIO `docs/d4-glossary` = `8b1eccd`, EVIDENCIA `docs/d5-evidence` = `c3a152c`. **Ninguna en `main`** | se citan con `rama:` + commit; no se presentan como pendientes |
| G-02 | `vps/projection/*` **no está en `main`**: vive en `t35/unified-projection` (y en `work/`) | el envoltorio A0 solo se usa tras desplegar esa rama; en `main` **no existe** |
| G-03 | contrato s5, política 1.0.0 y motor s8 están en `policy/s3-emission-guard` (`1807ada`), no en `main` | no se citan como si estuvieran en `main`; se marcan `rama:` |
| G-04 | APK 701 construida en `fix/t5-b1-agent-service-701` (`bd001ee`), **no instalada/publicada**; el device está en 700 con **T5-B1 abierto** | no se declara 701 operativa; no se instala sin autorización (§13) |
| G-06 | la activación r2 **vigente es la baseline `ab8a744`**, desplegada el 2026-12-10T02:46:25Z: F5 **PASS 3/3**, gate PASS, latencia 100 ms, **F6 N/D** (sin captura) y **sin rollback**; recibo `work/a0/vps-activation-2026-12-10T0246Z.json` (sha256 `81325bcc…`), REGISTER **R7**. El **ROLLED_BACK (F3)** es el **intento histórico R2/t26**, no el estado vigente | §9 lee el recibo vigente; no se declara PASS óptico (F6 N/D) y cada corrida nueva vuelve a medir |
| G-07 | `README.md`/`SSOT.md` congelados en 692; no reflejan 700/701 | no se citan como estado actual |
| G-05 | el GLOSARIO canónico existe: `docs/cartucho/GLOSSARY.md` (`rama: docs/d4-glossary`, `8b1eccd`), no en `main` | se cita por rama; término sin entrada = **N/D** |
| G-08 | el índice EVIDENCIA existe: `docs/cartucho/EVIDENCE.md` (`rama: docs/d5-evidence`, `c3a152c`), no en `main` | la evidencia se cita por **EV-id** + ruta/hora; sin EV-id no es afirmación |

Lagunas de contrato que **este SOP no puede cerrar** y declara como **N/D**:

- **SLOs del cerebro** (`docs/QUALITY-BRAIN.md` §6): los publicados **no se
  cumplen** (t5-B2: no hay rama 5xx, `retry_*` es `wired:declared`, la
  “recuperación ≤3 s” no existe: `freezeMs=4000` y `PlaybackGuardRunner` no
  recupera). Aquí: **SLO = N/D** hasta que la reparación (t29) los sustituya por
  lo medido.
- **Alcanzabilidad de las 12 decisiones** (t5-B3/F-2): desde el productor vivo,
  **7 de 12** quedan inertes (`probe:{}` y `player:{path:ott}`). Las decisiones
  que dependen de esos hechos se marcan **N/D**, no se finge que deciden.
- **Frescura OTT** (t5-B4): el cerebro lee estado crudo y no envejece
  `measurement_fresh` → frescura = **N/D**.
- **Privacidad LLM** (t5-B6): con `APE_BRAIN_LLM=1`, el prompt de TRIAGE puede
  llevar `device_id`/rutas/IP a un servicio externo → **no se activa en
  producción** hasta que exista redacción probada (t29). Aquí: `APE_BRAIN_LLM`=N/D.

### 0.4 Vía sancionada y prohibiciones

- **Prohibido** editar ficheros del VPS a mano (`/opt/ape-pulse`, `/etc/systemd`,
  `/var/www`), ejecutar `install.sh` directo, `systemctl start/stop/restart/reload`
  a mano, `nginx -s reload`, o `git push` a `main`.
- La **única** vía de activación de la proyección es el envoltorio A0
  `vps/projection/activate-*.sh` (§9). La excepción manual está en
  `docs/EXCEPCION-A0-2026-12-09.md` (**`rama: r2/activation`**, no en `main`) y
  caduca cuando haya CI/CD.
- El despliegue de **código de servidor** es por AURE (`reconcile-aure <sha>`),
  no por copia manual. El despliegue de **proyección** es por A0 (§9).
- **Sin credenciales** en documentos, logs ni recibos: los secretos viven en
  `/etc/ape-channel-bridge.key` (0600 root) y
  `/etc/ape-channel-bridge.local.token` (0640 root:ape-ott-api) y **nunca se
  imprimen**. Las URLs de proveedor no se pegan en el SOP; el fragmento
  mono-canal es lo único que el reproductor ve.
- **Prohibido pedir/crear/entregar listas** al operador (AGENTS §1). El catálogo
  se hereda del Xtream activo (§3); el canal se consume como **objeto**.

---

## 1. Flujo completo en una página

```
Xtream activo (registry)          §3
   └─ ape-xtream-catalog.timer → xtream_catalog.py → /var/www/lists  (catálogo)
        └─ ape-pulse-sync.timer  → /var/www/lists/pulse/             (envoltorio)
             └─ ape-jit-reconcile.timer → /opt/ape-jit/current        (JIT)   §4
                  └─ API /ape/ott/master/*  (maestra y slots)         §4-5
                       └─ cartucho mono-canal /ape/ch/<token>.m3u8    §5
                            └─ build LIGHT / PLACEHOLDER              §6
                                 └─ gate [11] + inyector + post       §7-8
                                      └─ envoltorio A0 F1–F7          §9
                                           └─ puerta óptica / OSD     §10-11
```

Cada flecha es un **timer o paso verificable**, no una promesa. Los pasos 3→4→6
son automáticos por timers; 7→9 son la vía de activación; 10→11 exigen evidencia
externa (fotograma).

---

## 2. Precondiciones

```bash
# en el VPS, solo lectura
$ systemctl is-active ape-ott-api.service ape-jit.service ape-channel-bridge.service ape-quality-brain.service
$ systemctl list-timers 'ape-*' --no-pager | grep -E 'xtream-catalog|pulse-sync|jit-reconcile|list-light'
$ df -Pk /var /opt | tail -2
```

**Verificación:** los cuatro servicios `active`; los timers listados con
`NEXT`/`LAST` recientes; disco con margen (la proyección ocupa ~21 MB y el gate
recorre el fichero). Si un servicio está caído: **no** se arranca a mano; se
detiene el procedimiento y se escala a A0.

**Prohibido** en este paso: `systemctl restart`, `nginx -s reload`, editar nada.

---

## 3. Alta/baja de Xtream activo → herencia automática

**Sin pedir listas al operador.** El alta es un registro de cuenta; el catálogo y
la maestra se heredan solos por los timers.

### 3.1 Registro de cuentas

- Registro: `/var/lib/ape-ott-api/xtream-accounts.json` (propiedad del servicio
  de la API; **no se imprime**: contiene credenciales de proveedor).
- El alta/baja se hace por la vía de la API/gestor (no por edición manual del
  JSON en el VPS). El fichero solo se **verifica**:

```bash
$ python3 - <<'PY'
import json, os
p = "/var/lib/ape-ott-api/xtream-accounts.json"
d = json.load(open(p, encoding="utf-8"))
accs = d.get("accounts") or d if isinstance(d, dict) else d
names = [a.get("name") or a.get("id") for a in accs]
print("cuentas:", len(accs), "| activas:", sum(1 for a in accs if a.get("enabled", True)))
PY
```

**Verificación:** el número de cuentas activas coincide con lo esperado por el
operador. **No** se imprime ningún campo de credencial (ni `username`, ni
`password`, ni `url`).

### 3.2 Catálogo (heredado, idempotente, fail-closed)

```bash
# SOLO lectura: no se arranca ni se reinicia nada a mano (regla A0, §0.4).
$ systemctl list-timers ape-xtream-catalog.timer --no-pager
$ systemctl show -p ActiveState -p SubState -p ExecMainStatus -p ActiveEnterTimestamp \
      ape-xtream-catalog.service
$ journalctl -u ape-xtream-catalog.service -n 20 --no-pager
$ ls -l --time-style=+%FT%T%z /var/www/lists | grep -E 'APE_LISTA_|pulse' | tail -5
```

El catálogo se refresca **por su timer** (cada 5 min). Si hace falta un ciclo
inmediato **no se lanza a mano**: se pide a **A0**, que es el único que puede
disparar el servicio por la vía sancionada (excepción A0,
`docs/EXCEPCION-A0-2026-12-09.md`, `rama: r2/activation`). Ese disparo es seguro
porque `xtream_catalog.py` es **idempotente** (`--skip-unchanged`), **atómico**
(temp + `os.replace`) y **fail-closed** (`--floor 100`: por debajo del suelo no
publica); y se revierte solo con el siguiente ciclo del timer, **sin reiniciar
ningún otro servicio**.

Equivalente documentado (si el servicio no existiera): `python3
/opt/ape-ott-api/xtream_catalog.py --registry
/var/lib/ape-ott-api/xtream-accounts.json --out /var/www/lists --floor 100
--skip-unchanged` → códigos `0` publicado/sin cambios · `2` registro
ausente/inválido · `3` **suelo** (no publica). El servicio debe ser el mismo
comando (verificar con `systemctl cat ape-xtream-catalog.service`).

**Verificación:** exit `0` (o `3` si el catálogo bajó del suelo, que es
**fail-closed correcto**: no se publica una lista recortada) y una lista nueva o
sin cambios con `mtime` coherente. Si exit `2`: registro inválido → **parar**.

### 3.3 Herencia al catálogo y a la maestra (sin acción manual)

```bash
$ curl -s -H "Authorization: Bearer $APE_READ_TOKEN" https://<host>/ape/ott/master/state | python3 -c 'import json,sys;d=json.load(sys.stdin);print("canales:",len(d.get("channels",[])),"| cuentas:",len(d.get("accounts",[])))'
$ curl -s -H "Authorization: Bearer $APE_READ_TOKEN" https://<host>/ape/ott/master/channels?offset=0\&limit=5 | python3 -c 'import json,sys;d=json.load(sys.stdin);print("n=",len(d.get("channels",[])))'
```

**Verificación:** `master/state` cuenta los canales del catálogo vigente y las
cuentas activas; `master/channels` devuelve objetos **sin URL de proveedor**.
La herencia es la del timer: no se “refresca” nada a mano.

### 3.4 Baja de una cuenta

1. Dar de baja la cuenta por la vía de la API/gestor (igual que el alta).
2. Esperar el ciclo del timer (§3.2); si urge, pedirlo a **A0** (no se arranca a mano).
3. Re-medir §3.3.

**Verificación:** el total de canales baja en la proporción esperada **sin** caer
por debajo de `--floor` (100). Si cae por debajo, el catálogo **no** se publica
(exit 3) y eso es correcto: se escala, no se fuerza.

---

## 4. Refresh JIT y `master/slots`

### 4.1 JIT

- Servicio: `ape-jit.service` (activo); estado vivo en `/opt/ape-jit/current` →
  `releases/<fecha>-<rev>` (symlink) y en `http://127.0.0.1:3099`.
- Endpoints internos (solo desde el propio VPS):

```bash
$ systemctl is-active ape-jit.service
$ readlink -f /opt/ape-jit/current
$ curl -s -o /dev/null -w 'lineup   %{http_code} %{size_download} B\n' -m 20 http://127.0.0.1:3099/image/lineup
$ curl -s -o /dev/null -w 'emit-all %{http_code} %{size_download} B\n' -m 20 http://127.0.0.1:3099/image/prisma/emit-all
```

**Verificación:** `active`, `current` apunta a una release, y **ambos** endpoints
`200` con tamaño > 0 (los tamaños cambian con el catálogo; el contrato es `200`
y > 0 y se mide en cada corrida — por eso el runbook da el `curl` que lo mide).
Estos dos endpoints son la fuente del inyector (§8) y del plan Prisma; si uno
falla, el post **no** inyecta y el gate **no** debe declararse PASS.

### 4.2 Maestra y slots (sin red, digest idempotente)

```bash
$ curl -s -H "Authorization: Bearer $APE_READ_TOKEN" https://<host>/ape/ott/master/slots > /tmp/slots-1.json
$ sleep 2
$ curl -s -H "Authorization: Bearer $APE_READ_TOKEN" https://<host>/ape/ott/master/slots > /tmp/slots-2.json
$ python3 - <<'PY'
import json
a = json.load(open("/tmp/slots-1.json")); b = json.load(open("/tmp/slots-2.json"))
print("digest igual:", a.get("digest") == b.get("digest"))
print("canales:", a.get("channels") or len(a.get("slots", [])), "| digest:", (a.get("digest") or "")[:12])
print("por perfil:", a.get("by_profile") or a.get("counts_by_profile"))
PY
```

**Verificación:** dos llamadas consecutivas dan el **mismo digest** (idempotencia
del catálogo; baseline documentado `65e66e23a6da…` con 26.525 canales: P0 584 ·
P1 964 · P2 1.447 · P3 14.934 · P4 8.458 · P5 138 y 2.642 premium — `[DOC]`
CHANNEL-MASTER §8). Un digest distinto entre dos llamadas = catálogo cambiando
durante la medición: repetir, no “promediar”.

`master/slots` **no usa red**: si tarda o falla, el problema es del proceso de la
API, no del proveedor.

---

## 5. Resolución del cartucho (objeto mono-canal)

### 5.1 De canal a objeto

```bash
# canal concreto (receta + probe + selection; sin host del proveedor)
$ curl -s -H "Authorization: Bearer $APE_READ_TOKEN" \
    "https://<host>/ape/ott/master/channel/<id>" | python3 -m json.tool | head -40
# forzar perfil
$ curl -s -H "Authorization: Bearer $APE_READ_TOKEN" \
    "https://<host>/ape/ott/master/channel/<id>?p=P3" | python3 -c 'import json,sys;d=json.load(sys.stdin);print("perfil:",(d.get("selection") or {}).get("profile"))'
# URL interna mono-canal (HMAC, TTL 300 s)
$ curl -s -H "Authorization: Bearer $APE_READ_TOKEN" \
    "https://<host>/ape/ott/master/token/<id>" | python3 -c 'import json,sys;d=json.load(sys.stdin);print("token_len:",len(d.get("token","")),"| url:",(d.get("url") or "")[:40]+"…")'
```

**Contrato (N1, `docs/CHANNEL-MASTER.md` §4–§6):**

- `master/channel/<id>` devuelve receta + probe + `selection` (slot automático);
  **nunca** el host del proveedor.
- `master/token/<id>` devuelve la URL interna **`/ape/ch/<token>.m3u8`** (ruta
servida por el bridge, `server/channel_bridge.py:482,662-664`): **mono-canal**,
  HMAC-SHA256, TTL 300 s.
- La entrega es **HLS** (URL de variante + `video-track` + `bl-video-track` +
  `#EXTHTTP`) **o `provider_ts`** (URL del TS, sin `video-track`, con `#EXTHTTP`);
  el reproductor pide el TS al proveedor desde su IP; **el bridge no proxya
  medios**.
- Sin manifiesto ni TS = **`ASSEMBLED_FAIL`**; altura no medida = **N/D**
  (fail-closed, prohibido el fallback silencioso).

### 5.2 Verificación del fragmento

```bash
$ curl -s -o /tmp/frag.m3u8 -w 'frag %{http_code} %{size_download} B\n' https://<host>/ape/ch/<token>.m3u8
$ python3 - <<'PY'
t = open("/tmp/frag.m3u8", encoding="utf-8", errors="replace").read().splitlines()
print("EXTM3U:", sum(1 for l in t if l.strip() == "#EXTM3U"))
print("EXTINF:", sum(1 for l in t if l.startswith("#EXTINF")))
print("EXTHTTP:", sum(1 for l in t if l.startswith("#EXTHTTP")))
print("video-track:", any("video-track" in l for l in t))
print("ts:", any(l.rstrip().endswith(".ts") for l in t if not l.startswith("#")))
PY
```

**Verificación:** HTTP 200, **1** `#EXTM3U`, **1** `#EXTINF`, `#EXTHTTP` presente,
y `video-track` **ausente** cuando la entrega es `provider_ts`. Un fragmento con
más de un `#EXTINF` es un fallo de doctrina (multi-canal): **no se sirve**.

**Lo que esto NO prueba:** que el player pinte. La presentación exige §10–§11.

---

## 6. Build de proyección: LIGHT y PLACEHOLDER

Hay **dos artefactos** y **no son intercambiables**:

| Artefacto | Productor | Nombre servido | Contrato |
|---|---|---|---|
| **LIGHT** | `/opt/ape-pulse/ape-list-light.sh` (unidad `ape-list-light.service`) | `/var/www/lists/ape_jit_latest_CABLEADA_LIGHT.m3u8` | tags 1:1 + 0 APE en cuerpo + **gov/eng/lab**; `tpl = N/D` declarado |
| **PLACEHOLDER** | `ape-list-project.sh` + `ape-profile-project.js light --origin … --gz` (pipeline de `list-publish.php`) | `*_PLACEHOLDER.m3u8` + enlace `streamlink.m3u8` | lo anterior **+ tpl ≥ 1 + índice == 1** (4/4) |

### 6.1 LIGHT (ruta servida estable, sin epoch)

```bash
$ systemctl cat ape-list-light.service | sed -n '/ExecStart/p'
# ExecStart=/bin/bash /opt/ape-pulse/ape-list-light.sh
$ ls -l --time-style=+%FT%T%z /var/www/lists/ape_jit_latest_CABLEADA_LIGHT.m3u8*
```

**Verificación:** el fichero existe con `.stamp` y `mtime` reciente, y el
`ExecStartPost` de la unidad **solo** invoca el post (§8):

```bash
$ systemctl show -p ExecStartPost --value ape-list-light.service
# esperado: /bin/bash /opt/ape-pulse/ape-light-post.sh
```

Si aparece un nombre con epoch (`APE_LISTA_1794100720046_…`), la unidad está en el
estado del fallo F3 de A0 (G-06): **no** se edita a mano; se aplica el carril r2
por el envoltorio A0 (§9).

### 6.2 PLACEHOLDER (solo si se necesita 4/4 verificado)

```bash
# 1) proyección OTT desde la fuente (escribe junto a la fuente)
$ bash /opt/ape-pulse/ape-list-project.sh /var/www/lists/<fuente>_CABLEADA.m3u8
# 2) plantillas + índice (verificado: requiere el parche 0004, t32)
$ node /opt/ape-pulse/ape-profile-project.js light \
      /var/www/lists/<fuente>_CABLEADA_LIGHT.m3u8 \
      /tmp/<fuente>_PLACEHOLDER.m3u8 \
      --origin /var/www/lists/<fuente>_CABLEADA.m3u8 --gz
```

**Verificación:** el JSON del proyector debe salir con `"ok": true`,
`"verificado": true`, `lineas_distintas: 0`, `tpl: 1`, `idx: 1`. **Si sale
`verificacion_fallida` o `reconstruccion_no_coincide` (exit 5): NO se publica**;
el artefacto no está verificado (la LIGHT de pipeline 1 **no** es verificable
contra su origen: `lineas_distintas = 26.525`, exactamente 1 línea/canal — t32).

La publicación atómica (instalar + verificar contrato + enlace
`streamlink.m3u8`) es de `list-publish.php` (POST, 6 pasos, fail-closed): no se
improvisa a mano. Si no se invoca, el PLACEHOLDER **no existe** y el 4/4 es N/D.

### 6.3 Cuál se sirve

- La URL pública por defecto sirve la **LIGHT** → **3/3 + tpl N/D**.
- El **4/4** exige servir el **PLACEHOLDER** (`streamlink.m3u8`) y que el
  proyector haya verificado (§6.2). Sin eso, `tpl` es **N/D**, no “1”.

---

## 7. Gate [11] y cabeceras gov/eng/lab/tpl

**Semántica por tipo** (una sola fuente: `tools/projection/gate_projection.py` — `rama: t35/unified-projection` —,
instalado en `/opt/ape-pulse/gate_projection.py`):

| Comprobación | LIGHT | PLACEHOLDER |
|---|---|---|
| `canales > 0` | obligatorio | obligatorio |
| `#EXTSHIMOTT == canales` (1 tag/canal) | obligatorio | obligatorio |
| APE en cuerpo `== 0` (tras el primer `#EXTINF`) | obligatorio | obligatorio |
| `GOVERNANCE == 1` | obligatorio | obligatorio |
| `ENGINE == 1` | obligatorio | obligatorio |
| `LAB-METADATA >= 1` | obligatorio | obligatorio |
| `PROFILE-TEMPLATE >= 1` | **N/D declarado (SKIP)** | obligatorio |
| `PROFILE-INDEX == 1` | N/D | obligatorio |
| `.stamp` presente y frescura | obligatorio | obligatorio |

```bash
$ python3 /opt/ape-pulse/gate_projection.py --file <ruta> --json | python3 -m json.tool
$ echo "exit=$?"
```

**Verificación:** `status: PASS` y `exit=0`. Estados: `PASS` 0 · `FAIL` 1 ·
`N/D` 2 (sin artefacto). El JSON incluye `kind`, `headers`, `channels`,
`shimott`, `ape_body`, `age_s`, `checks[]` (con `SKIP` declarado para
`profile-template` en LIGHT).

**Lo que el gate NO prueba:** presentación, decodificación, cadena del proveedor
ni frescura del hecho. Es un gate **estático** del artefacto.

---

## 8. Inyector y `ape-light-post`

- Inyector legacy: `/opt/ape-pulse/ape-light-sync-image-module.sh <fichero>`.
  Lee JIT (`/image/lineup`), pinta `GOVERNANCE`/`ENGINE`, añade el plan Prisma
  (`#EXT-X-APE-LAB-METADATA`), **conserva** el cuerpo y las plantillas que ya
  hubiera, verifica conteos antes/después y escribe backup + `.gz`.
- Post: `/opt/ape-pulse/ape-light-post.sh` resuelve el **fichero servido**
  (`$1` → `APE_SERVED_FILE`/`APE_LIGHT_FILE` → `APE_SERVED_URL` → `streamlink.m3u8`
  → LIGHT estable → la más reciente), inyecta si faltan gov/eng/lab, verifica con
  el gate (por tipo) y deja recibo atómico.

```bash
$ /opt/ape-pulse/ape-light-post.sh --check      # read-only: resuelve y verifica
$ /opt/ape-pulse/ape-light-post.sh              # apply: inyecta si falta + recibo
$ cat /var/lib/ape/projection-post.json | python3 -m json.tool
```

**Verificación:** `--check` no escribe (mismo sha del fichero y sin recibo
nuevo); `apply` termina con `PASS` y recibo `{"schema":
"ape.projection.post/1", "kind": …, "gate_exit": 0, "sync_exit": 0}`.
**Si `kind=LIGHT` y `tpl=0`: es correcto** (N/D declarado); no se “arregla”
fabricando plantillas.

El post se ejecuta **por la unidad** (`ExecStartPost`), no a mano en producción.
El `--check` es la única ejecución manual permitida (no escribe).

---

## 9. Envoltorio A0 `activate-*.sh` (F1–F7), recibos y rollback

> Vive en `vps/projection/` de la rama **`t35/unified-projection` = `4ecfb3a`**
> (G-02). Sobre `main` **no existe**: no se puede ejecutar “desde main”.

**Estado vigente (medido, REGISTER R7).** La baseline **desplegada** es `ab8a744`
(r2/activation), activada el **2026-12-10T02:46:25Z** bajo la excepción A0:
`gate_before/after = PASS`, `headers 3/3`, `latency_ms 100`, `optical N/D` (sin
captura) y `rolled_back: null` (exit 3 por F6). Recibo:
`work/a0/vps-activation-2026-12-10T0246Z.json` (sha256 `81325bcc…`). La candidata
`4ecfb3a` **no está desplegada**. El `ROLLED_BACK` (F3) que cita la historia es el
**intento R2/t26**, no el estado vigente.

```bash
# en el repo, desde la rama desplegada; A0 es quien lo ejecuta
$ bash vps/projection/activate-r2.sh --activate \
      --url https://<host>/lists/ape_jit_latest_CABLEADA_LIGHT.m3u8 \
      [--file <playlist>] [--optical <recibo>] [--receipt <path>] [--log <path>]
```

| Fase | Qué hace | Falla si |
|---|---|---|
| **F1** prechequeo | root/bash/systemd/disco/ficheros/unidad | falta un fichero o la unidad no existe |
| **F2** recibo previo | sha256 de los ficheros del carril, manifiesto, playlist viva, gate, backup | el manifiesto no coincide (edición no versionada) o la URL no corresponde al fichero (mapeo) |
| **F3** instalación | `install.sh --activate` a log | el instalador falla |
| **F4** idempotencia | segunda pasada; hashes instalados idénticos | los hashes cambian entre pasadas |
| **F5** verificación | gate [11] PASS + **prueba de la URL pública** (64 KiB comparados byte a byte + líneas del contrato en lo servido) | el artefacto no cumple, o la URL sirve **otra copia**, o la red no responde tras 6 intentos |
| **F6** puerta óptica | recibo externo (zap + fotograma) | sin recibo → **N/D** (exit 3) |
| **F7** cierre | recibo o **rollback automático** (F3/F5/F6) | el rollback no devuelve el gate a PASS (requiere atención manual) |

**Códigos de salida:** `0` PASS · `3` N/D (sin óptica) · `4` ROLLED_BACK ·
`2` prechequeo/instalación.

**Verificación:** leer el recibo y el log, no el texto de la consola:

```bash
$ python3 -m json.tool /var/lib/ape/projection-activation.json
$ tail -40 /var/log/ape-projection-activate.log
```

El recibo (`schema: ape.projection.activation/1`) debe traer `gate_before`,
`gate_after`, `headers` (`3/3` o `4/4`), `latency_ms`, `optical.status` y
`rolled_back`. **Un PASS sin F5 medido sobre la URL no es PASS.**

**Ensayar sin producción:** el mismo envoltorio corre en sandbox
(`APE_SANDBOX=1`, `APE_PULSE_DIR/APE_SYSTEMD_DIR/APE_BACKUPS_DIR/APE_LISTS_DIR` a
un árbol temporal; rechaza rutas `/opt`, `/etc`, `/var`) y sirve la proyección
por HTTP local. Lo prueba `tests/test-activate-fixture.py` (3 casos; `rama: t35/unified-projection`).

**Rollback:** `vps/projection/rollback.sh` retira drop-in/herramientas, restaura
gate y proyector desde el backup del instalador y deja la proyección servida como
está (el contenido inyectado es válido). Idempotente; solo `daemon-reload`.

---

## 10. Puerta óptica (F6): sin fotograma = N/D

- **PASS**: existe un recibo de captura con fotograma **congelado**, misma
  fuente/perfil, **tres ROIs** y par nativo/candidato en la **misma sesión**
  (A7 certifica; `docs/QUALITY-DIRECTIVE.md` §16.5).
- **N/D**: no hay captura, o la captura no es admisible (A7 puede rechazarla).
  N/D **no** es un fallo del artefacto; es ausencia de medición.
- **FAIL**: el recibo existe y demuestra defecto (panel duplicado, ausente,
  croma alterado).

El envoltorio A0 con F6 N/D sale **3** y deja la activación en N/D: el gate verde
**no basta**.

---

## 11. Estados OSD y evidencia exigida

Ownership (N1, `docs/UNIFIED_OSD_OWNER.md`): si el listener legacy está
instalado/activo, **retiene** el panel y la copia integrada se suprime desde la
primera entrada; si no está, la integrada es elegible; **propiedad desconocida =
fail-closed**. El panel se re-verifica al zap, al estado asíncrono, y en
creación/actualización/render; un fallo de retirada bloquea un segundo montaje.

| Estado | Significado | Evidencia mínima |
|---|---|---|
| `OWNER_LEGACY` | el legacy pinta | listener legacy instalado + activo + configurado; integrada suprimida |
| `OWNER_INTEGRADA` | pinta la integrada | ausencia/desregistro del legacy + re-chequeo en zap |
| `OWNER_UNKNOWN` | no se puede decidir | **fail-closed**: no se pinta; se escala |
| `PANEL_OK` | un solo panel, correcto | fotograma con ROIs (A7) — N/D si no hay captura |
| `PANEL_DUPLICADO` | dos paneles | captura con ambos paneles en el mismo instante |
| `PANEL_AUSENTE` | ninguno | captura con la zona de panel vacía |

**Regla:** un estado `PANEL_*` sin captura es **N/D**, no “OK”. Un log limpio no
certifica la presentación.

---

## 12. Triage 4xx/5xx/451: proveedor, red o módulo

Primero se mide **desde dónde** se hace la petición y **qué** responde:

```bash
$ curl -sS -o /dev/null -w '%{http_code} %{size_download} %{time_total}s\n' -m 15 <url>
$ curl -sS -m 15 <url> | head -c 300
$ bash /opt/ape-pulse/ape-module-watchdog.sh --dry-run --json | python3 -m json.tool
```

| Señal | Quién | Lectura correcta | Acción |
|---|---|---|---|
| **404** en endpoint del sistema (p. ej. `/prisma/api/canary-resolve.php`) | módulo/probe | endpoint **retirado** (histórico: 1.319 de 1.580 404 en la ventana medida del
2026-12-09 — fuente: `work/stability-console/audit.md` §B1) | no es fallo del proveedor; el probe útil es `/resolve.php` (**400** = vivo) y `/prisma/api/ape-gate-status.php` (**200**) |
| **400** en `/resolve.php` | módulo | vivo (pide parámetros) | información, no fallo |
| **451** (`{"ok":false,"error":"upstream_not_playlist","kind":"noplaylist",…}`) | **proveedor** | el upstream no entrega playlist | **`sin-muestra`**, no fallo del módulo; no se reintenta en bucle ni se “arregla” la lista |
| **403** con `CDN PROXY SERVICE` en el primer segmento | **proveedor/CDN** | la cadena HLS del proveedor no es reproducible con ningún UA/Referer (medido desde VPS y desde IP residencial); el **TS del mismo canal sí responde 200** | entrega `provider_ts` (§5); no se persigue el segmento |
| **407** | **proveedor** | auth/credenciales del canal | `ASSEMBLED_FAIL` (fail-closed) |
| **5xx** del propio servicio (`/ape/ott/*`, `/resolve.php`) | **módulo** | bug/estado interno | es fallo nuestro: se escala a A0 con hora y ruta |
| **timeout / connection refused** | **red** | no hay respuesta | reintento acotado; si persiste, red del VPS/proveedor, **no** se toca nginx a mano |
| **200 con 0 bytes / sin `#EXTINF`** | módulo | artefacto inválido | es fallo nuestro |

**Regla de atribución:** un 4xx del **proveedor** (451/403/407) no se arregla
cambiando el módulo; un 5xx **propio** no se arregla cambiando el proveedor. El
`ape-module-watchdog.sh --dry-run --json` da el veredicto por módulo
(`ok`/`fail`/`sin-muestra`) sin reiniciar nada.

---

## 13. Rollback/actualización del APK: roll-forward firmado, nunca downgrade

- Una APK **no se degrada**. Si la versión instalada es más nueva que el pin
  deseado, el resultado es **`BLOCKED_NEWER`**: no se instala la vieja.
- El “rollback” de una APK es un **roll-forward firmado**: se construye una
  versión **posterior** con el arreglo y se firma con la **misma identidad**
  (`1935b440…`, la de los 69x).
- **Instalar/publicar exige autorización explícita del operador**. Este SOP no
  instala nada en el device.

```bash
# en el repo (no en el device)
$ python devices/unified-700/make-quality-master.py --check devices/unified-700/quality-master.json
$ python devices/unified-700/make-brain-vectors.py --check devices/unified-700/brain-vectors.json
$ python devices/unified-700/verify-700.py --apk <apk> --out <ruta>   # mide sha256/versión/firma/asset
$ python tests/test-no-lists.py                      # doctrina anti-listas
```

**Verificación:** los `--check` en 0; `verify-700.py` reporta `versionCode 700`,
firma `1935b440…` y el asset dentro del APK. **Nota (G-04/t5):**
`verify-700.py` escribe `build-evidence.json` por defecto — para medir sin
escribir usar **`--no-write`**; para escribir en otro sitio, **`--out <ruta>`**.
No se muta `devices/unified-700/build-evidence.json` sin querer.

**Estado del device:** N/D en este documento. El único recibo válido es una
medición ADB con hora (paquete/versión/sha256), y la instalación exige
autorización. La discrepancia “README dice no instalado / medición dice 700”
(d0, t5) se resuelve **midiendo**, no citando el README.

---

## 14. Evidencia continua

Cada corrida deja **tres** piezas, y sin las tres no hay afirmación:

1. **Comando** exacto (ruta + versión del fichero) y **hora**.
2. **Valor medido** (exit code, sha256, conteo, `status`).
3. **Artefacto** (recibo JSON o log) en una ruta estable.

Rutas de recibo del carril de proyección:

| Recibo | Ruta | Esquema |
|---|---|---|
| post | `/var/lib/ape/projection-post.json` | `ape.projection.post/1` |
| activación | `/var/lib/ape/projection-activation.json` | `ape.projection.activation/1` |
| gate (JSON) | stdout de `gate_projection.py --json` | `ape.projection.gate/1` |
| dictamen proyector | `vps/projection/legacy/t32-dictum.json` (`rama: t35`) | `ape.projection.projector.dictum/1` |

**Índice único de evidencia:** `docs/cartucho/EVIDENCE.md` (`rama: docs/d5-evidence`,
`c3a152c`) — EV-01…; mientras no esté en `main`, cada afirmación se cita igualmente
por su **EV-id**, `ruta:línea` y sha/hora, y no se consolida “de memoria”.

---

## 15. Anexo: rutas exactas

| Qué | Ruta |
|---|---|
| API | `/opt/ape-ott-api/` · servicio `ape-ott-api.service` |
| catálogo Xtream | `/opt/ape-ott-api/xtream_catalog.py` · registry `/var/lib/ape-ott-api/xtream-accounts.json` |
| JIT | `/opt/ape-jit/current` · `http://127.0.0.1:3099/image/{lineup,prisma/emit-all}` |
| listas servidas | `/var/www/lists/` (`/var/www/html/lists` → symlink) |
| proyección LIGHT | `/var/www/lists/ape_jit_latest_CABLEADA_LIGHT.m3u8` (con `.stamp` y `.gz` al lado) |
| wrapper post | `/opt/ape-pulse/ape-light-post.sh` |
| inyector | `/opt/ape-pulse/ape-light-sync-image-module.sh` |
| gate | `/opt/ape-pulse/gate_projection.py` · legacy `/opt/ape-pulse/gate_ape_crystal_flow.sh` |
| proyector plantillas | `/opt/ape-pulse/ape-profile-project.js` (parche 0004) |
| publicador atómico | `/var/www/html/prisma/api/list-publish.php` |
| watchdog | `/opt/ape-pulse/ape-module-watchdog.sh` · timer `ape-module-watchdog.timer` |
| envoltorio A0 | `vps/projection/activate-r2.sh` (**rama `t35/unified-projection`**) |
| unidad LIGHT | `/etc/systemd/system/ape-list-light.service` + drop-in `ape-list-light.service.d/10-projection-post.conf` |
| secretos bridge | `/etc/ape-channel-bridge.key` (0600) · `/etc/ape-channel-bridge.local.token` (0640 root:ape-ott-api) |
| recibo cerebro | `/var/lib/ape-ott-api/brain-advice/<device_id>.json` |

## 16. Cierre

Este SOP es **operativo para lo medido** y **N/D para lo no medido**. No
sustituye al SSOT (d1) ni al README (d3); los complementa con el “cómo se
ejecuta y cómo se verifica”. Cualquier paso sin verificación se considera **no
realizado**, y cualquier afirmación sin fuente + valor medido se considera
**N/D**.
