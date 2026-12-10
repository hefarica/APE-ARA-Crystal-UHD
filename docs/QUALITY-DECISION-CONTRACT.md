# Contrato de decisión determinista VPS/API (`ape.quality.decision/1`)

**Carril:** s8 (policy-engineer) · **Base:** política/contrato de s5
(`Quality-Directive-Policy.v1.json` v1.0.0, digest `296a7b56…`; contrato
`153f60e2…`) · **Consumidor previsto:** ruta read-only `GET
/ape/ott/aure-http-config` (s6) y el cliente AURE de s7.

Este documento fija **qué decide** el núcleo `server/quality_decision.py`, con
qué entradas y qué se puede afirmar. No sirve HTTP, no escribe ajustes, no toca
el device y no contacta al proveedor.

## 1 · Por qué existe

s5 tipó la matriz REA y prohibió las rutas muertas, pero no decidía si una
directiva concreta puede entregarse. s8 añade la decisión determinista que valida
la política versionada, el perfil/variante contra el contrato, las capacidades
del receptor, la frescura, las condiciones de seguridad y la prueba de entrega a
AURE. La decisión es pura: mismas entradas ⇒ mismos bytes y mismo digest.

## 2 · Entrada (`ape.quality.decision-input/1`)

Esquema: `config/Quality-Decision-Input.v1.schema.json`.

| Bloque | Contenido |
|---|---|
| `policy` | `version` y `digest` esperados de s5. |
| `contract` | `digest` (sha256 del contrato de s5). |
| `request` | opcional: `profile`/`variant` que el llamador fija; si vienen deben coincidir con la directiva (el cliente no puede imponer un perfil). |
| `directive` | directiva construida por el servidor: `schema`, `profile`, `variant`, `ua_api`, `ua_content`, `settings` app-level, `config_revision`, `lab_rev`, `issued_at_unix`, `expires_at_unix` y `digest` canónico. |
| `facts.now_unix` | reloj del servidor. |
| `facts.auth` | credencial de instalación, scope device, `device_id` y cabecera (32 hex). |
| `facts.transport` | método/scheme/query observados. |
| `facts.capabilities` | `max_width`, `max_height`, `max_fps`, `hdr`, `codecs` del receptor. |
| `facts.effects` | `vpp_write`, `policy_deltas_write`, `system_settings_write` (deben ser `false`). |
| `facts.limits` | `max_skew_s` (0–60) y `max_ttl_s` (1–900). |
| `facts.aure_delivery` | prueba medida: `status`, `schema`, `headers`, `claimed_verified`. |

## 3 · Validaciones y códigos

| Grupo | Reglas | Códigos |
|---|---|---|
| Versión | política y contrato deben ser exactamente los cargados | `POLICY_VERSION_MISMATCH`, `POLICY_DIGEST_MISMATCH`, `CONTRACT_DIGEST_MISMATCH` |
| Directiva | schema/digest, perfil de los 12, variante presente en `perfil_def` + `etapa` + `HTTP_12P`, pin del request | `DIRECTIVE_SCHEMA`, `DIRECTIVE_DIGEST_MISMATCH`, `DIRECTIVE_PROFILE_UNKNOWN`, `DIRECTIVE_VARIANT_UNKNOWN`, `REQUEST_DIRECTIVE_MISMATCH` |
| Capacidades | track/perfil ≤ caps, fps ≤ caps, HDR soportado, codecs conocidos; **sin downgrade silencioso** | `CAPABILITY_HEIGHT_EXCEEDED`, `CAPABILITY_FPS_EXCEEDED`, `CAPABILITY_HDR_UNSUPPORTED`, `CAPABILITY_CODECS_UNKNOWN`, `CAPABILITIES_INVALID` |
| Frescura | `expires > issued`, TTL ≤ límite, `now ≤ expires`, `issued ≤ now+skew` | `FRESHNESS_STALE`, `FRESHNESS_FUTURE`, `FRESHNESS_TTL_EXCEEDED`, `FRESHNESS_EXPIRES_BEFORE_ISSUED`, `FRESHNESS_INVALID` |
| Seguridad | instalación/device, GET/https/sin query, efectos `false`, settings allowlist app-level, sin claves de sistema/PQ | `AUTH_REJECTED`, `AUTH_DEVICE_MISMATCH`, `TRANSPORT_REJECTED`, `EFFECTS_FORBIDDEN`, `SETTINGS_INVALID`, `SETTINGS_FORBIDDEN_KEY`, `SETTINGS_PROFILE_MISMATCH` |
| UA | UA API y UA Content separados, regex s7, ≤128, distintos | `UA_MISSING_API`, `UA_MISSING_CONTENT`, `UA_INVALID_API`, `UA_INVALID_CONTENT`, `UA_TOO_LONG_API`, `UA_TOO_LONG_CONTENT`, `UA_API_EQUALS_UA_CONTENT` |
| Revisiones | `config_revision` y `lab_rev` con `[A-Za-z0-9][A-Za-z0-9._-]{0,31}` | `REVISION_INVALID`, `LAB_REV_INVALID` |
| Entrega AURE | 204, `ape.ott.http-config/1`, cinco cabeceras una vez con valor exacto; una prueba inconsistente con `claimed_verified=true` se rechaza | `AURE_DELIVERY_STATUS`, `AURE_DELIVERY_SCHEMA`, `AURE_DELIVERY_HEADER_MISSING`, `AURE_DELIVERY_HEADER_DUPLICATE`, `AURE_DELIVERY_HEADER_MISMATCH`, `AURE_DELIVERY_INCONSISTENT` |

Cualquier `block` ⇒ `decision = DENY`, `http.status = 404` si el bloqueo es de
autenticación/transporte y `409` en el resto; sin cabeceras ni schema.

## 4 · Claims cerrados: recibir no es aplicar

| Claim | Valores | Significado |
|---|---|---|
| `config_delivery_to_aure` | `VERIFIED` / `NOT_VERIFIED` / `REFUSED` | solo `VERIFIED` si la prueba 204+esquema+5 cabeceras se re-verifica en el servidor. |
| `ott_application` | `NOT_CLAIMED` (siempre) | OTT no ha aplicado nada; G5a/A7 siguen pendientes. |
| `ott_application_verified` | `false` (siempre) | ninguna decisión puede ponerlo a `true`. |
| `player_application`, `filter_application` | `NOT_CLAIMED` | no hay puerta óptica ni recibo de reproductor. |
| `policy_deltas`, `system_settings` | `NOT_WRITTEN` | fase 1 no escribe el bus ni ajustes de sistema. |

La respuesta HTTP simulada usa las cinco cabeceras del contrato s7:
`X-APE-Config-Revision`, `X-APE-Profile`, `X-APE-User-Agent-API`,
`X-APE-User-Agent-Content`, `X-APE-Lab-Rev`, con UA API y UA Content separados.

## 5 · Determinismo

- `digest = sha256(canonical(decisión sin digest))`; el mismo input produce los
  mismos bytes.
- Las razones se ordenan por `(severity, code, detail)` y `reason_codes` es la
  lista ordenada única.
- No hay relojes ocultos, red, aleatoriedad ni escritura: `now_unix` viene en
  `facts` y todo lo demás se lee de s5.

## 6 · Integración prevista (sin cambios no aditivos)

`server.py` no se modifica en s8. Una ruta read-only futura (s6) haría:

```python
engine = quality_decision.load_engine()
decision = engine.decide(decision_input)     # input tipado y validado
if decision["decision"] == "ALLOW":
    return decision["http"]["status"], decision["http"]["headers"]
return decision["http"]["status"], b""
```

El cliente AURE de s7 ya exige 204, `ape.ott.http-config/1`, las cinco cabeceras
una vez y UA API ≠ UA Content; el motor reproduce y verifica ese mismo contrato.
No existe diff de s6 disponible en este workspace (worktree `wt-server` limpio,
sin evidencia s6): s8 define el núcleo de decisión que esa ruta podrá invocar.

## 7 · Reproducir

```powershell
cd work/visual-policy/wt-policy
python tests/test-quality-decision.py
python tools/policy/decide-quality-directive.py --input <request.json> --out <decision.json>
python tools/audit/verify-all.py
```
