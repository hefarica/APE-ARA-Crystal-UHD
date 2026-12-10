# Contrato tipado y política versionada de la directiva de calidad

**Carril:** s5 (policy-engineer) · **Fuente:** matriz REA v1.2 de s2
(`work/visual-policy/matrix/matrix.json`, sha256 `ee350354…`) ·
**Doctrina:** `docs/QUALITY-DIRECTIVE.md` v1.3 §16.2 D2.

Este documento describe los artefactos que convierten la matriz en un contrato
verificable. No declara ejecución, aplicación ni medición: solo tipa, clasifica y
valida lo que la API/resolver **puede** emitir.

## 1 · Artefactos

| Artefacto | Ruta | Papel |
|---|---|---|
| Esquema del contrato | `config/Quality-Directive-Contract.v1.schema.json` | JSON Schema (draft 2020-12): forma cerrada de entradas, campos, operadores y composites. |
| Política versionada | `config/Quality-Directive-Policy.v1.json` | Versión `1.0.0`: enums, semántica de estados, binding a la matriz, registro de operadores, destinos, reglas de campo, referencias de dialecto y puertas. |
| Contrato tipado | `config/Quality-Directive-Contract.v1.json` | 290 entradas (`directiva|perfil|variante|etapa`), 887 campos clasificados, 12 composites. |
| Validador + parser | `server/quality_directive.py` | Carga, tipa y valida; rechaza cadenas libres, opciones arbitrarias, sustituciones silenciosas y deriva de la matriz. |
| Constructor | `tools/policy/build-quality-directive-contract.py` | Reconstruye el contrato desde la matriz; `--check` falla si el artefacto no es el rebuild canónico. |
| Tests | `tests/test-quality-directive.py` | 63 pruebas positivas y negativas (esquema, política, contrato, cadenas, composites, builder). |

## 2 · Identidad y alcance

`key = directiva|perfil|variante|etapa`, exactamente como la matriz de s2. Cada
entrada conserva directiva, perfil, variante, etapa y orden; el contrato agrupa
**12 perfiles, 84 etapas, 60 combinaciones y 13 normas** (290 filas y 17 tipos).

## 3 · Clases de campo (cerradas)

| Clase | Significado | Ejemplos |
|---|---|---|
| `http_header` | Cabecera/atributo de transporte hacia el reproductor. | `UA_API`, `UA_Content`, `atributo`, `M3U` (`#EXTHTTP`). |
| `catalog_attribute` | Metadato de catálogo/perfil expuesto por la API o por `#EXTINF`. | `nombre`, `clase`, `etapa`, `rol`, cadenas `hvc1`/`hev1`. |
| `actuator_parameter` | Parámetro que exigiría un actuador (filtro, color, raster, MEMC). | `filtro`, `DNR`, `MEMC`, `color`, `lienzo`, `objetivo_px`. |
| `diagnostic` | Evidencia, procedencia, prueba, nota o discrepancia; nunca se emite. | `hoja`, `celdas`, `evidencia`, `razon_bloqueo`, `nota`. |

## 4 · Estados de traducción (cerrados)

| Estado | Semántica | Regla del validador |
|---|---|---|
| `exact` | Traducción 1:1 a un destino declarado, sin pérdida ni sustitución. | `substitution = none`; `target` declarado; no puede ejecutarse si el destino no es ejecutable. |
| `approximation_pending_ab` | La equivalencia semántica no está probada: hay sustitución **declarada** y puerta A/B (A7) obligatoria. | `substitution = declared`, `ab_gate` no vacío, `executable = false`, `reason`. |
| `unsupported` | No existe destino receptor; el campo queda como metadato. | `target = null`, `reason` obligatorio, nunca se ejecuta ni se descarta en silencio. |
| `blocked` | Ruta medida como muerta (`#EXTVLCOPT:video-filter` ignorado, `#KODIPROP` cerrado, sin actuador de filtros). | `target = null`, `reason` obligatorio, emisión prohibida. |

Distribución del contrato v1: 605 `exact`, 74 `approximation_pending_ab`, 87
`unsupported`, 121 `blocked` (887 campos). Las cuatro clases y los cuatro estados
están ejercitados; los tests fallan si alguno queda vacío.

## 5 · Homologación ≠ ejecución

- `homologation = homologated` solo cuando la traducción es exacta y declarada
  (605 campos: diagnósticos y metadatos/HTTP exactos).
- `not_homologated` para aproximaciones, no soportados, bloqueados y composites.
- **Ningún campo del contrato v1 es ejecutable** (`executable = false`): la
  ejecución exige destino ejecutable *y* `application_status = measured` en el
  receptor. `emitted_contract` documenta por separado lo que el resolver ya emite
  hoy (`video-track`, `bl-video-track`, `#EXTHTTP`, `#EXTVLCOPT` http-*), siempre
  con `not_verified` hasta que G5a lo mida. Recibir no es aplicar.

## 6 · Sin cadenas libres ni opciones arbitrarias

- El registro de operadores (`operator_registry`) enumera **10 operadores**
  (`nlmeans`, `gradfun`, `hqdn3d`, `atadenoise`, `deblock`, `bwdif`, `unsharp`,
  `cas`, `minterpolate`, `zscale`) con parámetros tipados, rangos y enums; `unsharp`
  y `hqdn3d` admiten parámetros posicionales FFmpeg declarados en orden.
- Una cadena se tipa operador a operador. Operador o parámetro desconocido,
  valor fuera de rango o cadena desbalanceada **no se tipan**: el constructor
  falla cerrado (`strict`) y el validador rechaza el artefacto.
- `target` es un identificador simbólico declarado en `targets`; nunca una cadena
  `filtro=opt=val` ni una opción arbitraria. Los únicos `#EXTVLCOPT` admitidos son
  las 4 claves medidas del parser de OTT (`http-origin`, `http-referrer`,
  `http-user-agent`, `sub-file`); `#KODIPROP` está cerrado.

## 7 · `vlcopt.video-filter` queda como referencia de dialecto

La política contiene la referencia `vlcopt.video-filter` (`grammar = libavfilter`,
`translation_state = blocked`, `executable = false`) con la evidencia A1/t8 y
A5/t7. El contrato no contiene ninguna emisión `#EXTVLCOPT:video-filter`; los
tests y `emitted_contract.forbidden` fallan si reaparece como destino.

## 8 · Operadores compuestos: no homologados

Cada perfil tiene un composite `stage_chain.PN` con las 7 etapas en orden
L1→L7 y sus dependencias declaradas (clase, track, canvas, fps, altura, output
scale). Todos quedan **`not_homologated`** porque L4 (`output_scale`) es una
referencia en prosa en la matriz y las dependencias cruzadas no se codifican como
una lista plana de operadores. Un composite solo podría homologarse si todas las
etapas fueran cadenas tipadas y el orden/dependencias se conservaran; el validador
rechaza marcarlo homologado con una etapa sin tipar o con orden alterado.

## 9 · Sin sustituciones silenciosas

Toda traducción declara `substitution` (`none` o `declared`). `exact` no puede
sustituir; una aproximación exige sustitución declarada y puerta A/B; ninguna
divergencia se corrige en silencio. Las discrepancias de la matriz (p. ej. T-01,
croma coaccionado a fracción de día) se conservan como diagnóstico y el campo
`croma` queda `unsupported` con su razón: no se adivina la intención.

## 10 · Reproducir y verificar

```powershell
cd work/visual-policy/wt-policy
python tests/test-quality-directive.py
python tools/policy/build-quality-directive-contract.py \
    --matrix ../matrix/matrix.json --check
python tools/audit/verify-all.py
```

`--check` compara el rebuild canónico con el contrato versionado y falla si
difieren bytes o si la política/esquema no validan. Sin la matriz de s2 (fuera del
repo) los tests del builder se declaran `skip`; el contrato committed sigue
validándose contra política y esquema.
