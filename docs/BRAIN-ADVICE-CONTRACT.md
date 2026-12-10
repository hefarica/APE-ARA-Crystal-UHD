# Contrato de directiva del cerebro — `GET /ape/ott/brain/advice`

Estado: **fase 1 implementada** (API de solo lectura, alcance por dispositivo, settings
app-level). La escritura VPP del cerebro **no está implementada** y queda documentada como
fase 2 con flag `APE_BRAIN_VPP_WRITE` por defecto `0`.

Este documento es el contrato que consume la APK 700 (motor determinista + consumidor de
directivas). No describe una intención: describe lo que el servicio ya devuelve.

---

## 1 · Por qué el cerebro no escribe en `policy_deltas` (medido, no inferido)

La allowlist del bus SSE es `ape_ff_settings_ns_map()` (`/var/www/html/prisma/lib/ape_mesh.php:518-541`,
VPS, verificado 2026-12-09). Contiene **21 claves y todas son de sistema Android/PQ**:

| Namespace | Claves |
|---|---|
| `global` (15) | `match_content_frame_rate`, `hdr_conversion_mode`, `pq_ai_sr_enable`, `ai_sr_level`, `aisr_enable`, `aipq_enable`, `pq_sharpness_enable`, `pq_ai_dnr_enable`, `pq_dnr_enable`, `pq_nr_enable`, `pq_ai_fbc_enable`, `pq_hdr_enable`, `pq_hdr_mode`, `ai_pq_mode`, `ai_pic_mode` |
| `system` (6, Amazon MT8696) | `com.amazon.tv.motion_smoothness`, `com.amazon.tv.picture_sharpness`, `com.amazon.tv.dynamic_contrast`, `com.amazon.tv.picture_mode`, `com.amazon.tv.noise_reduction`, `com.amazon.tv.color_temperature` |

El advice del cerebro (`profile_id`, `buffer_target_ms`, `guard_enabled`, `retry_*`, `zap_*`,
`osd_state`, `player_hint`) es **app-level**: ninguna de esas claves existe en el mapa.

Medido el 2026-12-09 (VPS, reloj `now=1796849666`):

- `policy_deltas` tiene **27.611 filas**: `classifier.state` 15.083, `ara.wake` 11.167,
  `device-setting` 1.361 (6 dispositivos distintos).
- Productores: `ara_classifier` 15.083, `vps_wake_watchdog` 11.166, **`pq-profile-sync` 1.360**
  (+ `mesh-pq-ct` 1, `manual_wake_verify` 1).
- El consumidor VPP lee **la última fila `device-setting` vigente del dispositivo**:
  `SELECT payload_json FROM policy_deltas WHERE delta_type='device-setting' AND (expires_at IS NULL OR expires_at >= :now)
  AND (target_device_id IS NULL OR '' OR '*' OR =:dev) ORDER BY id DESC LIMIT 1`
  (`ape_mesh.php:552-557`), y descarta toda clave fuera de la allowlist
  (`if (!isset($nsMap[$k])) continue;`, `ape_mesh.php:562`).
- El productor vivo `pq-profile-sync` inserta `device-setting` con `ttl_seconds=1800`,
  `priority=80`, idempotencia por fuente+device (`ape-quality-sync.php:117-151`).

**Consecuencia doble de un segundo productor:** una fila `device-setting` del cerebro sería la
más nueva (gana el `LIMIT 1`), pero **todas sus claves serían descartadas** por la allowlist →
el dispositivo recibiría *cero levers* en lugar de los de PQ, durante todo el TTL. No es una
mejora: es una regresión silenciosa. Por eso **fase 1 no escribe `policy_deltas`** y la
publicación declara `effect.policy_deltas = "NOT_WRITTEN"`.

Prueba de regresión en el repo: `tests/test-brain-advice.py` fija las 21 claves medidas y
falla si alguna entra en la allowlist del cerebro o si el módulo contiene un camino de
escritura (`INSERT`, `sqlite3`, `subprocess`, red).

---

## 2 · Artefacto publicado (lo escribe el servicio, no la API)

`ape-quality-brain.service` escribe **un fichero por dispositivo** en
`/var/lib/ape-ott-api/brain-advice/<device_id>.json` (`0750 root:ape-ott-api`, ficheros
`0640 root:ape-ott-api`, escritura atómica). No hay fichero agregado ni *broadcast*.

```json
{
  "schema": "ape.brain.advice.publication/1",
  "device_id": "16dcd7d0d9b046149c7c0391f467f40a",
  "decision": "RAISE_BUFFER", "reason_code": "BUFFER_BELOW_FLOOR",
  "deterministic": true, "token_cost": 0,
  "facts_digest": "…", "advice_digest": "…", "digest": "…",
  "settings": {"buffer_target_ms": 10667},
  "at_unix": 1796849603, "issued_at_unix": 1796849603,
  "expires_at_unix": 1796849633, "ttl_s": 30,
  "dedupe": {"key": "…", "first_seen_unix": 1796849603, "seen": 1, "repeat": false},
  "effect": {"surface": "ott_navigator_app", "device_scope": true, "system_settings": false,
              "policy_deltas": "NOT_WRITTEN", "vpp_phase": 1,
              "flag": "APE_BRAIN_VPP_WRITE", "flag_default": 0}
}
```

Reglas del publicador:

- TTL por defecto **30 s** (rango 5–300; `--advice-ttl`). Tick del servicio: 10 s.
- `digest` = `sha256(canonical({device_id, advice_digest, decision, reason_code, facts_digest, settings}))`.
  La API **lo recalcula al leer**: un fichero alterado no se sirve (503).
- `dedupe.key` = primeros 32 hex de `sha256(canonical({device_id, decision, reason_code, settings}))`.
  Es la **identidad de la directiva**: si cambian los hechos pero no la decisión ni los settings,
  la clave se mantiene, `seen` incrementa y `digest` cambia. El dispositivo no reaplica.
- Si un setting no es app-level (o cae en `pq_*`, `ai_*`, `aipq_*`, `aisr_*`, `com.amazon.tv.*`,
  `match_content_frame_rate`, `hdr_conversion_mode`), **no se publica nada** (fail-closed).

---

## 3 · Contrato HTTP

```
GET /ape/ott/brain/advice
Authorization: Bearer <credencial de instalación AURE>
X-APE-Device-ID: <device_id de esa credencial>
```

Autorización: solo **credencial de instalación** (digest→device en
`/var/lib/ape-ott-api/aure-installations.json` o `/etc/ape-ott-aure-keys.json`) y el header
debe coincidir **exactamente** con su scope. El token de operador (`APE_AURE_TOKEN`), el de
lectura `R`, el de escritura `W` y el de agente `A` reciben `404` — el operador tiene su
vista propia en `GET /ape/ott/brain/state` (header `Authorization: Bearer <R>`).

| Situación | Código | Cuerpo |
|---|---|---|
| Credencial ausente/incorrecta, scope `owner`, header ausente o distinto, query string, método ≠ GET | `404` | `Not found` (texto) |
| Dispositivo válido, sin publicación | `404` | `ape.brain.advice.nodata/1`, `reason=NO_PUBLICATION` |
| Dispositivo válido, publicación caducada | `404` | `ape.brain.advice.nodata/1`, `reason=STALE` |
| Fichero ilegible, corrupto, alterado o de otro dispositivo | `503` | `Advice unavailable` |
| Directiva fresca | `200` | `ape.brain.advice.receipt/1` |

Respuesta `200` (proyección **cerrada**: cualquier campo nuevo del fichero NO se expone):

| Campo | Significado |
|---|---|
| `schema` | `ape.brain.advice.receipt/1` |
| `state` | `FRESH` |
| `device_id` | dispositivo al que pertenece la directiva (nunca otro) |
| `decision` / `reason_code` | decisión determinista y su código medido |
| `deterministic` / `token_cost` | `true` / `0` en régimen determinista |
| `facts_digest` / `advice_digest` / `digest` | procedencia, advice y digest ligado al dispositivo |
| `at_unix` / `issued_at_unix` | instante de la decisión / de la publicación |
| `expires_at_unix` / `ttl_s` / `ttl_total_s` | caducidad absoluta, restante y total |
| `dedupe` | `{key, repeat, seen, first_seen_unix}` |
| `settings_scope` / `settings_namespace` | `app_level` / `ape.brain.app` |
| `allowed_settings` | las 9 claves app-level admitidas |
| `settings` | solo lo que la decisión emite (puede ser `{}`) |
| `effect` | `surface=ott_navigator_app`, `system_settings=false`, `policy_deltas=NOT_WRITTEN`, `vpp_phase=1`, `flag`, `flag_default` |

No se devuelven hechos, cuentas, canales, URLs ni credenciales; `Cache-Control: no-store, private`
y `X-Content-Type-Options: nosniff` en toda respuesta.

Cuerpo N/D:

```json
{"schema":"ape.brain.advice.nodata/1","state":"N/D","reason":"STALE","device_id":null,
 "ttl_s":0,"digest":null,"settings_scope":"app_level","settings":{},
 "effect":{"policy_deltas":"NOT_WRITTEN","system_settings":false,"vpp_phase":1,
           "flag":"APE_BRAIN_VPP_WRITE","flag_default":0}}
```

---

## 4 · Reglas del consumidor (APK 700)

1. Consultar como máximo cada `ttl_s` y como mínimo cada `ttl_total_s` (30 s); si `ttl_s` ≤ 5,
   renovar ya. El polling actual de 1–2 s no es necesario para este contrato.
2. Aplicar **solo** si `200`, `state=="FRESH"` y `device_id` == el propio. Cualquier otra cosa
   = N/D.
3. Aplicar **solo** las claves de `settings` y **solo** como configuración de la app
   (perfil, búfer, guardián, reintentos, zapeo, OSD, pista de player). Ninguna clave app-level
   puede traducirse a `settings put global|system|secure`.
4. El `digest` device-bound cubre el objeto `settings` **completo** y la app lo recalcula con
   su catálogo cerrado (`devices/unified-700/source/app/src/main/java/com/ape/crystalagent/quality/AdviceValidator.kt`).
   Una clave que la app no conoce **nunca** se mapea a un ajuste del sistema, y hay dos casos:
   - si el recibo valida el digest con las claves conocidas (el emisor no incluyó la clave en
     el digest), la clave desconocida **se ignora y se declara** (`ignoredKeys`); el resto se
     aplica;
   - si la clave desconocida entró en el digest (caso real de un servidor con un catálogo más
     nuevo, que es lo que hace `device_advice_digest`), el digest **no se puede reproducir** y
     el recibo **se rechaza entero** (fail-closed): se conserva la última configuración app
     válida y se declara `REFUSED_digest`. **No hay aplicación parcial.**
   El caso de la clave ignorada lo fija el test del consumidor (`AdviceValidatorTest`); el
   caso fail-closed queda especificado aquí y su premisa (el digest del emisor se calcula
   sobre el objeto `settings` completo, no sobre un subconjunto) la fija
   `tests/test-brain-advice.py`. El test Kotlin del segundo caso se añadirá al reconstruir
   el 701, que genera un recibo de fuentes nuevo.
5. `dedupe.key` igual al último aplicado y estado local sin cambios ⇒ no reaplicar (sí renovar
   la frescura con la nueva respuesta).
6. `404` (texto o N/D) ⇒ conservar la última configuración app válida, **no** resetear a
   defaults, **no** zapear, y declarar `advice_state="N/D"` con el `reason`.
7. `503` ⇒ tratar como N/D (no disponible), conservar configuración y declararlo.
8. Para TTL usar solo `expires_at_unix`/`ttl_s` del servidor. El servidor rechaza publicaciones
   con `issued_at_unix` más de 5 s en el futuro.

---

## 5 · Fase 2 — escritura VPP del cerebro (documentada, NO implementada)

Flag `APE_BRAIN_VPP_WRITE`, **por defecto `0`**. Con cualquier otro valor el servicio
`ape-quality-brain` **se niega a arrancar** (`assert_vpp_disabled`), para que activarlo sea un
error ruidoso y no una escritura silenciosa. `VPP_WRITE_IMPLEMENTED = False`.

Contrato de merge exigido antes de implementar (aprobación explícita del operador + revisión):

1. **Tipo de delta propio**: `delta_type = "brain.app-setting"`, nunca `device-setting`. El
   lector VPP (`ORDER BY id DESC LIMIT 1`) hace que reutilizar `device-setting` **pise** PQ y
   además descarte las claves app-level.
2. **Consumidor separado**: el cerebro no se cuelga de `ape_ff_device_settings_from_delta()`;
   necesita su propio lector/consumidor (bus SSE o consumidor app-level) que no comparta
   semántica *último-gana* con PQ.
3. **Namespaces disjuntos**: ninguna clave de `ape_ff_settings_ns_map()` puede aparecer en una
   fila del cerebro; se verifica en el productor (hoy ya se rechaza) y en el test.
4. **TTL y caducidad obligatorios**: `expires_at = created_at + ttl` con `ttl ≤ 300 s`;
   sin filas eternas.
5. **Idempotencia**: `source='quality-brain'`, dedupe por `(target_device_id, digest)`; una
   segunda escritura de la misma directiva no crea fila nueva.
6. **Precedencia explícita**: para claves VPP manda PQ; el cerebro nunca reescribe ni borra
   filas con `source != 'quality-brain'` y nunca "desactiva" un lever de PQ.
7. **Reversión**: `DELETE`/expiración por `source='quality-brain'` + flag a `0` devuelve el
   sistema a fase 1 sin tocar PQ.
8. **Trazabilidad**: `applied_count`, primera/última aplicación y el digest de la directiva
   aplicada, sin credenciales ni URLs.
9. **Autorización**: fase 2 no se activa en producción sin autorización explícita del operador
   y veredicto de revisión; el flag no es un interruptor de conveniencia.

---

## 6 · Verificación

```bash
python tests/test-brain-advice.py          # unitario: scope, TTL, dedupe, app-level, sin VPP
python tests/test-brain-advice-http.py     # HTTP real en loopback: auth, scoping, TTL, dedupe, fugas
python tests/test-quality-brain.py         # el tick publica; el cerebro sigue determinista
python tools/audit/verify-all.py           # auditoría completa del repositorio
```

En el VPS (solo lectura salvo el despliegue del propio servicio):

```bash
systemctl is-active ape-ott-api ape-quality-brain
ls -l /var/lib/ape-ott-api/brain-advice/            # un fichero por device, 0640 root:ape-ott-api
curl -s -o /dev/null -w '%{http_code}\n' https://iptv-ape.duckdns.org/ape/ott/brain/advice   # 404
```

El `200` de producción exige la credencial de instalación, que vive **solo** en el dispositivo
(Keystore). En el VPS se valida con una instancia de loopback aislada (mismas fuentes
desplegadas, store y credenciales sintéticas) y con el test HTTP del repositorio; el endpoint de
producción se valida cerrado (404 sin credencial) y con la publicación real del cerebro.
