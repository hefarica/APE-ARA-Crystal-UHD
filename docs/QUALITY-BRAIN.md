# APE Quality Brain — cerebro determinista y LLM gobernado

Estado: **implementado y operativo** (servicio VPS `ape-quality-brain` + API de solo lectura). El cerebro observa y decide; **no modifica, repara ni reescribe módulos**: su única salida son settings de una allowlist.

## 1. Frontera

- Lee (solo lectura): estado OTT (`/var/lib/ape-ott-api/ott-session-state.json`), LAB integrado, maestro APE, inventario AURE, salud de `ape-pulse`/`ape-jit`/`resolve.php` cuando se conecte.
- Escribe: `brain-state.json` (su decisión) y su ledger de tokens. Nada más.
- El APK no ejecuta PHP/Lua: esos módulos viven en el VPS y el cerebro los opera en solo lectura. Los filtros solo se aplican en la ruta propia OMEGA; sobre OTT no se filtran píxeles.

## 2. Contratos

- `BrainFacts` `ape.brain.facts/1`: `playback`, `publication{buffer_ms, measurement_fresh, age_ms}`, `session{package,state,error}`, `probe{manifest_status,segment_status,ts_status}`, `player{path,freeze}`, `profile{id}`, `buffer_floor_ms`, `attempt`.
- `Advice` `ape.brain.advice/1`: `decision`, `reason_code`, `evidence[]`, `settings{}`, `deterministic`, `token_cost`, `facts_digest`, `digest`.
- Decisiones: `HOLD`, `OBSERVE`, `RAISE_BUFFER`, `RETRY_BACKOFF`, `FAILOVER_TS`, `FAILOVER_SOURCE`, `DOWNGRADE_PROFILE`, `RECOVER_ZAP`, `HOLD_AUDIO_ROUTE`, `HOLD_NATIVE`, `SURFACE_ERROR`, `TRIAGE`.
- Allowlist de settings: `profile_id`, `buffer_target_ms`, `guard_enabled`, `retry_attempts`, `retry_backoff_ms`, `zap_max_attempts`, `zap_window_s`, `osd_state`, `player_hint`. Cualquier otra clave se rechaza.

## 3. Reglas deterministas

| Hecho | Decisión |
|---|---|
| PLAYING + publicación fresca + búfer ≥ suelo | `HOLD` (0 tokens) |
| PLAYING + búfer < suelo del perfil | `RAISE_BUFFER` con `buffer_target_ms = suelo` |
| INACTIVE + error de ruta de audio | `HOLD_AUDIO_ROUTE` (sin zap) |
| INACTIVE + segmento 4xx + TS 2xx | `FAILOVER_TS` |
| INACTIVE + 4xx persistente | `RETRY_BACKOFF` (1 s, 2 s) → `FAILOVER_SOURCE` |
| Congelamiento | `RECOVER_ZAP` (máx. 2 intentos, ventana 30 s) |
| Sin medición fresca | `OBSERVE` (N/D, sin acción) |
| Error no clasificado | `TRIAGE` (solo LLM con presupuesto) |

Mismos hechos → mismo `facts_digest` → misma decisión. El búfer y los umbrales salen del maestro integrado; no se inventan.

## 4. LLM gobernado

- Solo se consulta en `TRIAGE`, nunca en régimen estable.
- Modelo `deepseek-chat` (endpoint y modelo configurables), clave leída de archivo 0600 (`/opt/ape-jit/llm-key.json` por defecto). Nunca se registra ni se devuelve.
- Presupuesto: 60 llamadas/día y 40.000 tokens/día (configurable), cooldown 300 s, digest deduplicado, prompt saneado sin URLs ni credenciales, respuesta JSON validada contra la allowlist.
- Si no hay presupuesto, falla o propone algo inválido: la decisión determinista sigue (nunca el modelo solo).

## 5. Servicio y API

- `ape-quality-brain.service`: root, `ProtectSystem=strict`, `ReadWritePaths=/var/lib/ape-ott-api /var/lib/ape-quality-brain`, `Restart=always`, tick 10 s.
- Instalación: `vps/quality-brain/install.sh`; retirada: `rollback.sh` (conserva estado).
- API:
  - `GET /ape/ott/brain/state` — hechos, advice, LLM y presupuesto (token de lectura).
  - `GET /ape/ott/brain/budget` — ledger del día (token de lectura).
  - `GET /ape/ott/brain/advice` — directiva app-level **por dispositivo**: credencial de
    instalación AURE + `X-APE-Device-ID` propio; `200` si hay publicación fresca, `404`/N-D si
    no hay publicación fresca o el device no coincide, `503` si la publicación es ilegible o
    está alterada. Contrato completo: `docs/BRAIN-ADVICE-CONTRACT.md`.
- Fase 1 publica `brain-advice/<device_id>.json` (TTL 30 s, dedupe por identidad de directiva)
  y **no escribe `policy_deltas`** ni settings de sistema: la allowlist del SSE
  (`ape_ff_settings_ns_map`) solo contiene claves Android/PQ y el lector VPP es *último-gana*
  por device, así que un segundo productor pisaría PQ sin aplicar nada. La escritura VPP es
  fase 2, flag `APE_BRAIN_VPP_WRITE` por defecto `0`, no implementada.

## 6. SLO y límites

- Régimen estable: 0 llamadas LLM; presupuesto nunca excedido.
- Congelamiento: recuperación iniciada ≤ 3 s o estado visible; nunca silencio.
- 4xx/5xx: 100% clasificados; máx. 2 reintentos + 1 failover.
- Búfer ≥ suelo del perfil en ≥99% de muestras frescas (N/D si no hay medición).
- No se garantiza eliminar 4xx/5xx del proveedor ni congelamientos internos de OTT (terceros); se detectan, se recuperan y se declaran.

## 7. Siguiente

- APK 700: asset `quality-master.json` + motor determinista + consumidor de directivas + guardián; build desde el árbol 699 y firma con el keystore debug (certificado `1935b440…`).
