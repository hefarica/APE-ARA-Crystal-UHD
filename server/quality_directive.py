#!/usr/bin/env python3
"""APE Quality Directive — typed contract, versioned policy and validator.

This module is the machine-checkable bridge between the REA v1.2 matrix (s2) and
the directive surfaces the API/resolver may emit. It does three things:

  1. `build_contract(matrix, policy)` turns every matrix row
     (`directiva|perfil|variante|etapa`) into a typed entry whose fields are
     classified as `http_header`, `catalog_attribute`, `actuator_parameter` or
     `diagnostic`, with one translation state: `exact`,
     `approximation_pending_ab`, `unsupported` or `blocked`.
  2. `validate_policy(policy)` / `validate_contract(contract, policy)` fail closed
     on unknown operators or options, free-form filter chains used as targets,
     silent substitutions, contradictory statuses and matrix drift.
  3. `parse_operator_chain()` only accepts the enumerated operators of the
     versioned registry with typed, ranged parameters. It never executes
     anything: it types a spec.

Doctrine (docs/QUALITY-DIRECTIVE.md v1.3 §16.2 D2): OTT 1.7.6.1 ignores
`#EXTVLCOPT:video-filter` (4-key allowlist) and `#KODIPROP` is closed. The
`vlcopt.video-filter` chain is kept as a **dialect reference**, never as an
emission. Free chains are forbidden as targets; a composite that cannot be
translated preserving order and dependencies is marked `not_homologated`.

Nothing here deploys, writes a device setting or talks to a provider.
"""

from __future__ import annotations

import hashlib
import json
import pathlib
import re
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config"
POLICY_PATH = CONFIG / "Quality-Directive-Policy.v1.json"
CONTRACT_PATH = CONFIG / "Quality-Directive-Contract.v1.json"
SCHEMA_PATH = CONFIG / "Quality-Directive-Contract.v1.schema.json"

POLICY_SCHEMA = "ape.quality.directive-policy/1"
CONTRACT_SCHEMA = "ape.quality.directive-contract/1"
MATRIX_SCHEMA = "ape.rea-matrix/1"
OPERATOR_SCHEMA = "ape.quality.operator-registry/1"
EMITTED_SCHEMA = "ape.quality.emitted-contract/1"

FIELD_CLASSES = ("http_header", "catalog_attribute", "actuator_parameter", "diagnostic")
TRANSLATION_STATES = ("exact", "approximation_pending_ab", "unsupported", "blocked")
APPLICATION_STATUSES = ("measured", "not_verified", "not_applicable")
HOMOLOGATIONS = ("homologated", "not_homologated")
SUBSTITUTIONS = ("none", "declared")

# The measured OTT 1.7.6.1 parser allowlist (A5/t7). Anything else is dead mail.
OTT_EXTVLCOPT_ALLOWLIST = ("http-origin", "http-referrer", "http-user-agent", "sub-file")
OTT_CLOSED_TAGS = ("#KODIPROP",)
FORBIDDEN_TARGET_PATTERNS = ("video-filter", "video_filter", "KODIPROP", "kodiprop")

PROFILES = ("P0", "P0.5", "P1", "P1.5", "P2", "P2.5",
            "P3", "P3.5", "P4", "P4.5", "P5", "P5.5")
STAGES = ("L1_dnr", "L2_deband", "L3_deinterlace", "L4_scale_to_canvas",
          "L5_sharpen", "L6_hdr_colorspace_dither", "L7_memc")
CORE_COUNTS = {"profiles": 12, "stages": 84, "combinations": 60, "norms": 13}
STRUCTURED_KINDS = ("perfil_def", "etapa", "http_perfil", "g5a", "codec",
                    "premium", "jit_receta", "rea_control", "apk_literal")
IDENTITY_COLUMNS = ("key", "kind", "directiva", "perfil", "variante", "etapa", "orden")
ROW_DIAGNOSTICS = ("hoja", "celdas", "valor_original", "unidades", "estado",
                   "condiciones_entrada", "color_pts", "ruta_candidata", "prueba",
                   "evidencia", "razon_bloqueo", "procedencia")
MATRIX_METADATA = ("title", "class", "base_dnr", "engine", "quality_threshold",
                   "profile_sheet", "full_chain", "comparador", "raster_recibo",
                   "fallback", "criterio_12p", "evidencia_9_5_1", "objetivo_px",
                   "estado_lab", "base", "campo", "valor", "ambito", "criterio_g5a",
                   "referencia", "configuracion", "id", "proveniencia", "superficie",
                   "tema", "aporte", "aplicacion", "trazabilidad", "decision",
                   "aprobacion", "control", "si_no", "contenedor", "miembro", "tipo",
                   "simbolo", "linea", "receta", "lienzo", "detalle", "geometria",
                   "salida", "alcance", "lectura", "conversion", "limite", "binario",
                   "sha256", "entradas_zip", "dex", "coincidencias", "ubicacion",
                   "ua_api", "ua_content", "atributo_proveedor", "m3u_por_canal",
                   "significado", "estado_http", "hvc1", "hev1", "profile", "level",
                   "capacity", "role", "nivel", "nombre", "entrada", "hdr", "dv_hdr",
                   "bits", "croma", "chroma_excel", "chroma_lab", "color",
                   "resultado_visual")
POLICY_KEYS = {
    "schema", "policy_id", "policy_version", "issued_utc", "status", "doctrine",
    "enums", "state_semantics", "matrix_binding", "identity", "receivers",
    "targets", "emitted_contract", "operator_registry", "field_rules",
    "kind_fields", "row_diagnostics", "composite_operators", "dialect_references",
    "forbidden", "gates",
}
CONTRACT_KEYS = {
    "schema", "policy", "source_matrix", "generated_by", "counts", "matrix_shape",
    "entries", "composites",
}
ENTRY_KEYS = {
    "key", "kind", "directive", "profile", "variant", "stage", "order", "subject",
    "homologation", "fields",
}
FIELD_KEYS = {
    "name", "value", "class", "translation_state", "target", "substitution",
    "application_status", "executable", "homologation", "rule", "reason",
    "ab_gate", "operators",
}
OPERATOR_KEYS = {"op", "params"}
COMPOSITE_KEYS = {
    "id", "profile", "stage_order", "stages", "depends_on", "homologation", "reason",
}
COMPOSITE_STAGE_KEYS = {"stage", "field", "operators", "typed", "order_preserved",
                        "state", "reason"}


# --------------------------------------------------------------------------
# JSON / digests
# --------------------------------------------------------------------------
def canonical(obj: Any) -> bytes:
    """Deterministic canonical bytes used for digests and `--check`."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(obj: Any) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


def sha256_file(path: str | pathlib.Path) -> str:
    return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()


def load_json(path: str | pathlib.Path) -> dict:
    raw = pathlib.Path(path).read_bytes()
    try:
        doc = json.loads(raw.decode("utf-8"),
                         parse_constant=lambda value: (_ for _ in ()).throw(
                             ValueError(f"non-finite JSON constant {value}")))
    except (UnicodeDecodeError, ValueError) as exc:
        raise DirectiveError([f"{path}: invalid JSON ({exc})"]) from exc
    if not isinstance(doc, dict):
        raise DirectiveError([f"{path}: root must be an object"])
    return doc


def _policy_without_digest(policy: dict) -> dict:
    return {key: value for key, value in policy.items() if key != "policy_digest"}


def policy_digest(policy: dict) -> str:
    return digest(_policy_without_digest(policy))


def load_policy(path: str | pathlib.Path = POLICY_PATH) -> dict:
    return validate_policy(load_json(path))


def load_contract(path: str | pathlib.Path = CONTRACT_PATH,
                  policy: dict | None = None) -> dict:
    doc = load_json(path)
    return validate_contract(doc, policy or load_policy())


def load_schema(path: str | pathlib.Path = SCHEMA_PATH) -> dict:
    return load_json(path)


# --------------------------------------------------------------------------
# Errors
# --------------------------------------------------------------------------
class DirectiveError(ValueError):
    """One or more contract/policy violations; never a partial pass."""

    def __init__(self, errors: list[str]):
        self.errors = list(errors)
        super().__init__("; ".join(self.errors[:6]) +
                         (f" (+{len(self.errors) - 6} more)" if len(self.errors) > 6 else ""))


class ChainError(ValueError):
    """A value that cannot be typed by the operator registry."""

    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def _require(condition: bool, errors: list[str], message: str) -> None:
    if not condition:
        errors.append(message)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# --------------------------------------------------------------------------
# Minimal JSON-Schema subset (draft 2020-12 keywords used by the schema file)
# --------------------------------------------------------------------------
def check_schema(instance: Any, schema: dict, root: dict | None = None,
                 path: str = "$") -> list[str]:
    """Validate a JSON-Schema subset; returns every violation, never raises."""
    root = root or schema
    errors: list[str] = []
    if not isinstance(schema, dict):
        return [f"{path}: schema node must be an object"]

    if "$ref" in schema:
        ref = schema["$ref"]
        if not isinstance(ref, str) or not ref.startswith("#/$defs/"):
            return [f"{path}: unsupported $ref {ref!r}"]
        target = root.get("$defs", {}).get(ref.split("/")[-1])
        if not isinstance(target, dict):
            return [f"{path}: unresolved $ref {ref!r}"]
        return check_schema(instance, target, root, path)

    expected = schema.get("type")
    if expected is not None:
        names = expected if isinstance(expected, list) else [expected]
        mapping = {"object": dict, "array": list, "string": str, "integer": int,
                   "number": (int, float), "boolean": bool, "null": type(None)}
        valid = False
        for name in names:
            if name == "integer":
                valid = valid or _is_int(instance)
            elif name == "number":
                valid = valid or (isinstance(instance, (int, float))
                                  and not isinstance(instance, bool))
            elif name in mapping:
                valid = valid or isinstance(instance, mapping[name])
            else:
                errors.append(f"{path}: unknown schema type {name!r}")
        if not valid:
            errors.append(f"{path}: expected {expected}, got {type(instance).__name__}")
            return errors

    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}")
    enum = schema.get("enum")
    if enum is not None and instance not in enum:
        errors.append(f"{path}: {instance!r} not in enum {enum}")

    if isinstance(instance, str):
        if "pattern" in schema:
            try:
                if re.search(schema["pattern"], instance) is None:
                    errors.append(f"{path}: does not match {schema['pattern']!r}")
            except re.error as exc:
                errors.append(f"{path}: invalid schema pattern ({exc})")
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: shorter than {schema['minLength']}")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            errors.append(f"{path}: longer than {schema['maxLength']}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: below minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            errors.append(f"{path}: above maximum {schema['maximum']}")

    if isinstance(instance, dict):
        required = schema.get("required", [])
        for name in required:
            if name not in instance:
                errors.append(f"{path}: missing required {name!r}")
        properties = schema.get("properties", {})
        for name, value in instance.items():
            if name in properties:
                errors.extend(check_schema(value, properties[name], root,
                                           f"{path}.{name}"))
            else:
                extra = schema.get("additionalProperties", True)
                if extra is False:
                    errors.append(f"{path}: unexpected property {name!r}")
                elif isinstance(extra, dict):
                    errors.extend(check_schema(value, extra, root, f"{path}.{name}"))

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: fewer than {schema['minItems']} items")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            errors.append(f"{path}: more than {schema['maxItems']} items")
        if schema.get("uniqueItems"):
            seen = set()
            for index, item in enumerate(instance):
                marker = json.dumps(item, sort_keys=True, ensure_ascii=False)
                if marker in seen:
                    errors.append(f"{path}[{index}]: duplicate item")
                seen.add(marker)
        items = schema.get("items")
        if isinstance(items, dict):
            for index, item in enumerate(instance):
                errors.extend(check_schema(item, items, root, f"{path}[{index}]"))
    return errors


# --------------------------------------------------------------------------
# Operator registry and chain typing
# --------------------------------------------------------------------------
def _split_top_level(text: str, separator: str) -> list[str]:
    """Split on a separator outside quotes and parentheses."""
    parts: list[str] = []
    start = 0
    depth = 0
    quote: str | None = None
    escaped = False
    for index, char in enumerate(text):
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if quote is not None:
            if char == quote:
                quote = None
            continue
        if char in ("'", '"'):
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth < 0:
                raise ChainError("unbalanced_parenthesis")
        elif char == separator and depth == 0:
            parts.append(text[start:index].strip())
            start = index + 1
    if quote is not None:
        raise ChainError("unbalanced_quote")
    if depth != 0:
        raise ChainError("unbalanced_parenthesis")
    parts.append(text[start:].strip())
    return [part for part in parts if part]


def _strip_prose_wrapper(text: str) -> str:
    """Drop a trailing parenthetical comment such as 'bwdif (heredado ...)'."""
    cleaned = text.strip()
    while cleaned.endswith(")") and "(" in cleaned:
        head = cleaned.rsplit("(", 1)[0].strip()
        tail = cleaned[len(head):]
        if tail.count("(") != tail.count(")"):
            break
        cleaned = head.rstrip(" ,;")
    return cleaned


def _cast_param(value: str, spec: dict) -> Any:
    kind = spec.get("type")
    if kind == "int":
        if not re.fullmatch(r"[+-]?\d+", value):
            raise ChainError("param_not_int")
        number: Any = int(value)
    elif kind == "number":
        if not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)", value):
            raise ChainError("param_not_number")
        number = float(value)
    elif kind == "bool":
        if value not in ("0", "1", "true", "false"):
            raise ChainError("param_not_bool")
        number = value in ("1", "true")
    elif kind == "enum":
        if value not in spec.get("values", []):
            raise ChainError("param_not_in_enum")
        number = value
    elif kind == "string":
        number = value
    else:
        raise ChainError("param_type_unknown")
    if kind in ("int", "number"):
        if "min" in spec and number < spec["min"]:
            raise ChainError("param_below_min")
        if "max" in spec and number > spec["max"]:
            raise ChainError("param_above_max")
    return number


def parse_operator_chain(text: str, registry: dict) -> list[dict]:
    """Type an operator chain. Raises ChainError instead of executing anything."""
    if not isinstance(text, str) or not text.strip():
        raise ChainError("empty_chain")
    operators = registry.get("operators") or {}
    if not isinstance(operators, dict) or not operators:
        raise ChainError("empty_registry")
    cleaned = _strip_prose_wrapper(text)
    if cleaned.lower().startswith("ref:"):
        raise ChainError("prose_reference")
    typed: list[dict] = []
    for part in _split_top_level(cleaned, ","):
        if not part:
            raise ChainError("empty_operator")
        if "=" in part:
            name, raw_params = part.split("=", 1)
            name = name.strip()
            if name not in operators:
                raise ChainError(f"unknown_operator:{name[:48]}")
            spec = operators[name]
            raw_parts = _split_top_level(raw_params, ":")
            positional = spec.get("positional") or []
            keyed = [part for part in raw_parts if "=" in part]
            if keyed and len(keyed) != len(raw_parts):
                raise ChainError(f"mixed_positional_params:{name}")
            params: dict = {}
            if not keyed:
                if not positional:
                    raise ChainError(f"unexpected_positional_params:{name}")
                if len(raw_parts) > len(positional):
                    raise ChainError(f"too_many_positional_params:{name}")
                for key, raw in zip(positional, raw_parts):
                    value = raw.strip().strip("'\"")
                    params[key] = _cast_param(value, spec["params"][key])
            else:
                for raw in raw_parts:
                    key, value = raw.split("=", 1)
                    key = key.strip()
                    value = value.strip().strip("'\"")
                    allowed = spec.get("params") or {}
                    if key not in allowed:
                        raise ChainError(f"unknown_param:{name}.{key}")
                    if key in params:
                        raise ChainError(f"duplicate_param:{name}.{key}")
                    params[key] = _cast_param(value, allowed[key])
            required = spec.get("required") or []
            for key in required:
                if key not in params:
                    raise ChainError(f"missing_param:{name}.{key}")
            typed.append({"op": name, "params": params})
        else:
            name = part.split()[0] if part.split() else ""
            if name not in operators:
                raise ChainError(f"unknown_operator:{part[:48]}")
            spec = operators[name]
            if spec.get("required"):
                raise ChainError(f"missing_params:{name}")
            typed.append({"op": name, "params": {}})
    if not typed:
        raise ChainError("empty_chain")
    return typed


def derive_chain_translation(text: str, registry: dict) -> dict:
    """Return the typed operators plus the declared translation status."""
    operators = registry.get("operators") or {}
    try:
        typed = parse_operator_chain(text, registry)
    except ChainError as exc:
        reason = exc.reason
        kind = "reference" if reason == "prose_reference" else "unparseable"
        return {"kind": kind, "operators": [], "translation_state": "blocked",
                "homologation": "not_homologated", "target": None,
                "substitution": "none", "ab_gate": None,
                "reason": f"{reason}: {text[:120]}"}
    if len(typed) > 1:
        return {"kind": "composite", "operators": typed,
                "translation_state": "blocked", "homologation": "not_homologated",
                "target": None, "substitution": "none", "ab_gate": None,
                "reason": "composite_order_dependencies_not_homologated"}
    spec = operators[typed[0]["op"]]
    state = spec.get("single_op_state")
    if state not in TRANSLATION_STATES:
        raise DirectiveError([f"operator {typed[0]['op']}: invalid single_op_state"])
    return {
        "kind": "operator", "operators": typed,
        "translation_state": state,
        "homologation": "homologated" if state == "exact" else "not_homologated",
        "target": spec.get("target") if state == "approximation_pending_ab" else None,
        "substitution": "declared" if state == "approximation_pending_ab" else "none",
        "ab_gate": spec.get("ab_gate") if state == "approximation_pending_ab" else None,
        "reason": spec.get("reason") if state != "exact" else None,
    }


# --------------------------------------------------------------------------
# Policy validation
# --------------------------------------------------------------------------
def _validate_targets(policy: dict, errors: list[str]) -> dict[str, dict]:
    targets = {}
    rows = policy.get("targets")
    if not isinstance(rows, list) or not rows:
        errors.append("policy.targets: non-empty list required")
        return targets
    for index, row in enumerate(rows):
        where = f"policy.targets[{index}]"
        if not isinstance(row, dict):
            errors.append(f"{where}: object required")
            continue
        unknown = set(row) - {"id", "field_class", "receiver", "executable", "status"}
        if unknown:
            errors.append(f"{where}: unknown keys {sorted(unknown)}")
        target_id = row.get("id")
        if not isinstance(target_id, str) or not target_id:
            errors.append(f"{where}.id: non-empty string required")
            continue
        if target_id in targets:
            errors.append(f"{where}.id: duplicate {target_id!r}")
        if row.get("field_class") not in FIELD_CLASSES:
            errors.append(f"{where}.field_class: invalid")
        if not isinstance(row.get("receiver"), str) or not row.get("receiver"):
            errors.append(f"{where}.receiver: non-empty string required")
        if not isinstance(row.get("executable"), bool):
            errors.append(f"{where}.executable: boolean required")
        if row.get("status") not in ("implemented", "candidate", "not_built", "forbidden"):
            errors.append(f"{where}.status: invalid")
        for token in FORBIDDEN_TARGET_PATTERNS:
            if token.lower() in target_id.lower():
                errors.append(f"{where}.id: forbidden target {target_id!r}")
        if target_id.startswith("#EXTVLCOPT") and ":" in target_id:
            key = target_id.split(":", 1)[1]
            if key not in OTT_EXTVLCOPT_ALLOWLIST:
                errors.append(f"{where}.id: EXTVLCOPT key outside OTT allowlist: {key}")
        targets[target_id] = row
    return targets


def _validate_operators(policy: dict, targets: dict[str, dict],
                        errors: list[str]) -> dict[str, dict]:
    registry = policy.get("operator_registry")
    if not isinstance(registry, dict):
        errors.append("policy.operator_registry: object required")
        return {}
    unknown = set(registry) - {"schema", "grammar", "free_chains", "operators"}
    if unknown:
        errors.append(f"policy.operator_registry: unknown keys {sorted(unknown)}")
    if registry.get("schema") != OPERATOR_SCHEMA:
        errors.append(f"policy.operator_registry.schema: must be {OPERATOR_SCHEMA}")
    if registry.get("free_chains") != "forbidden":
        errors.append("policy.operator_registry.free_chains: must be 'forbidden'")
    rows = registry.get("operators")
    if not isinstance(rows, dict) or not rows:
        errors.append("policy.operator_registry.operators: non-empty object required")
        return {}
    valid_types = {"int", "number", "bool", "enum", "string"}
    for name, spec in rows.items():
        where = f"policy.operator_registry.operators.{name}"
        if not isinstance(spec, dict):
            errors.append(f"{where}: object required")
            continue
        unknown = set(spec) - {"params", "required", "positional", "single_op_state",
                               "target", "reason", "ab_gate"}
        if unknown:
            errors.append(f"{where}: unknown keys {sorted(unknown)}")
        params = spec.get("params", {})
        if not isinstance(params, dict):
            errors.append(f"{where}.params: object required")
            continue
        positional = spec.get("positional", [])
        if not isinstance(positional, list) or \
                any(not isinstance(name, str) or name not in params
                    for name in positional):
            errors.append(f"{where}.positional: names must be declared params")
        elif len(set(positional)) != len(positional):
            errors.append(f"{where}.positional: duplicate names")
        for pname, pspec in params.items():
            pw = f"{where}.params.{pname}"
            if not isinstance(pspec, dict):
                errors.append(f"{pw}: object required")
                continue
            if pspec.get("type") not in valid_types:
                errors.append(f"{pw}.type: invalid")
                continue
            if pspec["type"] in ("int", "number"):
                if "min" not in pspec or "max" not in pspec:
                    errors.append(f"{pw}: min and max required")
                elif pspec["min"] > pspec["max"]:
                    errors.append(f"{pw}: min > max")
            if pspec["type"] == "enum" and not isinstance(pspec.get("values"), list):
                errors.append(f"{pw}.values: list required")
        required = spec.get("required", [])
        for key in required:
            if key not in params:
                errors.append(f"{where}.required: {key!r} not declared in params")
        state = spec.get("single_op_state")
        if state not in TRANSLATION_STATES:
            errors.append(f"{where}.single_op_state: invalid")
        if state == "approximation_pending_ab":
            if spec.get("target") not in targets:
                errors.append(f"{where}.target: undeclared target")
            if not spec.get("ab_gate"):
                errors.append(f"{where}.ab_gate: required for an approximation")
        if state in ("blocked", "unsupported") and not spec.get("reason"):
            errors.append(f"{where}.reason: required for {state}")
        if spec.get("target") is not None and spec["target"] not in targets:
            errors.append(f"{where}.target: undeclared target")
    return rows


def validate_typed_operators(operators: list, registry: dict) -> list[str]:
    """Re-check typed operators against the versioned registry (types/ranges)."""
    errors: list[str] = []
    specs = registry.get("operators") or {}
    for index, operator in enumerate(operators):
        where = f"operators[{index}]"
        spec = specs.get(operator.get("op")) if isinstance(operator, dict) else None
        if spec is None:
            errors.append(f"{where}: unknown operator {operator!r}")
            continue
        params = operator.get("params")
        if not isinstance(params, dict):
            errors.append(f"{where}.params: object required")
            continue
        for key, value in params.items():
            pspec = (spec.get("params") or {}).get(key)
            if pspec is None:
                errors.append(f"{where}: unknown param {key!r}")
                continue
            kind = pspec.get("type")
            if kind == "int":
                ok = _is_int(value) and pspec["min"] <= value <= pspec["max"]
            elif kind == "number":
                ok = (isinstance(value, (int, float)) and not isinstance(value, bool)
                      and pspec["min"] <= value <= pspec["max"])
            elif kind == "bool":
                ok = isinstance(value, bool)
            elif kind == "enum":
                ok = value in pspec.get("values", [])
            elif kind == "string":
                ok = isinstance(value, str)
            else:
                ok = False
            if not ok:
                errors.append(f"{where}.{key}: value {value!r} out of registry bounds")
        for required in spec.get("required") or []:
            if required not in params:
                errors.append(f"{where}: missing required param {required!r}")
    return errors


def _match_field_rule(policy: dict, kind: str, field: str) -> dict | None:
    """Resolve the single rule for (kind, field); kind-specific beats generic."""
    field_key = field.strip().lower()
    matches = []
    for rule in policy.get("field_rules", []):
        match = rule.get("match") or {}
        if match.get("field", "").strip().lower() != field_key:
            continue
        kinds = match.get("kind")
        if kinds is None:
            matches.append((0, rule))
        elif kind in kinds:
            matches.append((1, rule))
    if not matches:
        return None
    matches.sort(key=lambda pair: pair[0], reverse=True)
    if len(matches) > 1 and matches[0][0] == matches[1][0]:
        return None
    return matches[0][1]


def validate_policy(policy: dict) -> dict:
    """Fail closed on an invalid or self-contradictory versioned policy."""
    if not isinstance(policy, dict):
        raise DirectiveError(["policy: object required"])
    errors: list[str] = []
    unknown = set(policy) - POLICY_KEYS
    if unknown:
        errors.append(f"policy: unknown top-level keys {sorted(unknown)}")
    for key in ("schema", "policy_id", "policy_version", "issued_utc", "status"):
        if not isinstance(policy.get(key), str) or not policy.get(key):
            errors.append(f"policy.{key}: non-empty string required")
    if policy.get("schema") != POLICY_SCHEMA:
        errors.append(f"policy.schema: must be {POLICY_SCHEMA}")
    version = policy.get("policy_version", "")
    if not re.fullmatch(r"\d+\.\d+\.\d+", str(version)):
        errors.append("policy.policy_version: semver X.Y.Z required")

    enums = policy.get("enums")
    if not isinstance(enums, dict):
        errors.append("policy.enums: object required")
    else:
        expected = {"field_class": list(FIELD_CLASSES),
                    "translation_state": list(TRANSLATION_STATES),
                    "application_status": list(APPLICATION_STATUSES),
                    "homologation": list(HOMOLOGATIONS),
                    "substitution": list(SUBSTITUTIONS)}
        for key, values in expected.items():
            if enums.get(key) != values:
                errors.append(f"policy.enums.{key}: must be exactly {values}")

    semantics = policy.get("state_semantics")
    if not isinstance(semantics, dict):
        errors.append("policy.state_semantics: object required")
    else:
        for state in TRANSLATION_STATES:
            text = semantics.get(state)
            if not isinstance(text, str) or len(text) < 20:
                errors.append(f"policy.state_semantics.{state}: rationale required")

    binding = policy.get("matrix_binding")
    if not isinstance(binding, dict):
        errors.append("policy.matrix_binding: object required")
    else:
        if binding.get("schema") != MATRIX_SCHEMA:
            errors.append(f"policy.matrix_binding.schema: must be {MATRIX_SCHEMA}")
        if binding.get("key_format") != "directiva|perfil|variante|etapa":
            errors.append("policy.matrix_binding.key_format: invalid")
        if not isinstance(binding.get("path"), str) or not binding.get("path"):
            errors.append("policy.matrix_binding.path: stable matrix path required")
        if not re.fullmatch(r"[a-f0-9]{64}", str(binding.get("sha256", ""))):
            errors.append("policy.matrix_binding.sha256: 64-hex required")
        counts = binding.get("counts")
        if counts != CORE_COUNTS:
            errors.append(f"policy.matrix_binding.counts: must be {CORE_COUNTS}")
        by_kind = binding.get("by_kind")
        if not isinstance(by_kind, dict) or not by_kind or \
                not all(_is_int(v) and v >= 0 for v in by_kind.values()):
            errors.append("policy.matrix_binding.by_kind: integer counts required")
        elif sum(by_kind.values()) != binding.get("rows"):
            errors.append("policy.matrix_binding.by_kind: does not sum to rows")
        structured = binding.get("structured_kinds")
        if not isinstance(structured, list) or not structured:
            errors.append("policy.matrix_binding.structured_kinds: list required")
        elif set(structured) - set(by_kind):
            errors.append("policy.matrix_binding.structured_kinds: unknown kind")

    identity = policy.get("identity")
    if not isinstance(identity, dict):
        errors.append("policy.identity: object required")
    else:
        if identity.get("profiles") != list(PROFILES):
            errors.append("policy.identity.profiles: the 12 REA profiles are fixed")
        if identity.get("stage_order") != list(STAGES):
            errors.append("policy.identity.stage_order: the 7 L1-L7 stages are fixed")
        if identity.get("global_subject") != "GLOBAL":
            errors.append("policy.identity.global_subject: must be 'GLOBAL'")

    targets = _validate_targets(policy, errors)
    operators = _validate_operators(policy, targets, errors)

    rules = policy.get("field_rules")
    rule_ids: set[str] = set()
    if not isinstance(rules, list) or not rules:
        errors.append("policy.field_rules: non-empty list required")
        rules = []
    signatures: set[tuple] = set()
    for index, rule in enumerate(rules):
        where = f"policy.field_rules[{index}]"
        if not isinstance(rule, dict):
            errors.append(f"{where}: object required")
            continue
        unknown = set(rule) - {"id", "match", "class", "translation_state",
                               "state_source", "target", "substitution",
                               "application_status", "executable", "reason",
                               "ab_gate"}
        if unknown:
            errors.append(f"{where}: unknown keys {sorted(unknown)}")
        rid = rule.get("id")
        if not isinstance(rid, str) or not rid:
            errors.append(f"{where}.id: non-empty string required")
        elif rid in rule_ids:
            errors.append(f"{where}.id: duplicate {rid!r}")
        else:
            rule_ids.add(rid)
        match = rule.get("match")
        if not isinstance(match, dict) or not isinstance(match.get("field"), str):
            errors.append(f"{where}.match.field: string required")
            continue
        kinds = match.get("kind")
        if kinds is not None:
            if not isinstance(kinds, list) or not kinds:
                errors.append(f"{where}.match.kind: non-empty list required")
            elif set(kinds) - set((policy.get("matrix_binding") or {}).get("by_kind", {})):
                errors.append(f"{where}.match.kind: unknown kind")
        signature = (tuple(sorted(kinds)) if kinds else None,
                     match["field"].strip().lower())
        if signature in signatures:
            errors.append(f"{where}: ambiguous duplicate match {signature}")
        signatures.add(signature)
        if rule.get("class") not in FIELD_CLASSES:
            errors.append(f"{where}.class: invalid")
        source = rule.get("state_source")
        if source == "operators":
            if rule.get("class") != "actuator_parameter":
                errors.append(f"{where}: operator chains must be actuator_parameter")
            if not operators:
                errors.append(f"{where}: operator registry required")
        else:
            if source is not None:
                errors.append(f"{where}.state_source: only 'operators' is supported")
            if rule.get("translation_state") not in TRANSLATION_STATES:
                errors.append(f"{where}.translation_state: invalid")
            if rule.get("substitution") not in SUBSTITUTIONS:
                errors.append(f"{where}.substitution: invalid")
            if rule.get("application_status") not in APPLICATION_STATUSES:
                errors.append(f"{where}.application_status: invalid")
            if not isinstance(rule.get("executable"), bool):
                errors.append(f"{where}.executable: boolean required")
            target = rule.get("target")
            if target is not None:
                if target not in targets:
                    errors.append(f"{where}.target: undeclared target {target!r}")
                elif targets[target]["field_class"] != rule.get("class"):
                    errors.append(f"{where}.target: field_class mismatch")
            if rule.get("translation_state") == "exact" and rule.get("substitution") != "none":
                errors.append(f"{where}: exact translation cannot substitute")
            if rule.get("translation_state") == "approximation_pending_ab":
                if rule.get("substitution") != "declared":
                    errors.append(f"{where}: approximation requires declared substitution")
                if not rule.get("ab_gate"):
                    errors.append(f"{where}.ab_gate: required for approximation")
            if rule.get("translation_state") in ("blocked", "unsupported") and \
                    not rule.get("reason"):
                errors.append(f"{where}.reason: required for {rule['translation_state']}")
            if rule.get("executable"):
                if rule.get("translation_state") != "exact":
                    errors.append(f"{where}.executable: only exact fields may execute")
                if target is None or not targets[target]["executable"]:
                    errors.append(f"{where}.executable: target is not executable")

    kind_fields = policy.get("kind_fields")
    if not isinstance(kind_fields, list):
        errors.append("policy.kind_fields: list required")
    else:
        seen = set()
        for index, row in enumerate(kind_fields):
            where = f"policy.kind_fields[{index}]"
            if not isinstance(row, dict):
                errors.append(f"{where}: object required")
                continue
            unknown = set(row) - {"kind", "column", "rule", "include_in_contract"}
            if unknown:
                errors.append(f"{where}: unknown keys {sorted(unknown)}")
            if row.get("kind") != "*" and \
                    row.get("kind") not in (policy.get("matrix_binding") or {}).get("by_kind", {}):
                errors.append(f"{where}.kind: unknown kind")
            if not isinstance(row.get("column"), str) or not row.get("column"):
                errors.append(f"{where}.column: non-empty string required")
            if row.get("rule") not in rule_ids:
                errors.append(f"{where}.rule: unknown rule")
            if not isinstance(row.get("include_in_contract"), bool):
                errors.append(f"{where}.include_in_contract: boolean required")
            marker = (row.get("kind"), str(row.get("column")).lower())
            if marker in seen:
                errors.append(f"{where}: duplicate coverage {marker}")
            seen.add(marker)
        for column in ROW_DIAGNOSTICS:
            if not any(row.get("kind") == "*" and row.get("column") == column
                       for row in kind_fields if isinstance(row, dict)):
                errors.append(f"policy.kind_fields: missing row diagnostic {column!r}")

    diagnostics = policy.get("row_diagnostics")
    if not isinstance(diagnostics, list) or set(diagnostics) != set(ROW_DIAGNOSTICS):
        errors.append("policy.row_diagnostics: every common column must be classified")

    emitted = policy.get("emitted_contract")
    if not isinstance(emitted, dict) or emitted.get("schema") != EMITTED_SCHEMA:
        errors.append(f"policy.emitted_contract.schema: must be {EMITTED_SCHEMA}")
    else:
        fields = emitted.get("fields")
        if not isinstance(fields, list) or not fields:
            errors.append("policy.emitted_contract.fields: non-empty list required")
        else:
            for index, field in enumerate(fields):
                where = f"policy.emitted_contract.fields[{index}]"
                if not isinstance(field, dict):
                    errors.append(f"{where}: object required")
                    continue
                if field.get("class") not in FIELD_CLASSES:
                    errors.append(f"{where}.class: invalid")
                if not isinstance(field.get("id"), str) or not field.get("id"):
                    errors.append(f"{where}.id: required")
                target_id = field.get("target")
                if target_id is None:
                    if field.get("translation_state") not in ("blocked", "unsupported",
                                                              "approximation_pending_ab"):
                        errors.append(f"{where}.target: required for exact emission")
                elif target_id not in targets:
                    errors.append(f"{where}.target: undeclared target")
                elif targets[target_id]["field_class"] != field.get("class"):
                    errors.append(f"{where}.target: field_class mismatch")
                if field.get("translation_state") not in TRANSLATION_STATES:
                    errors.append(f"{where}.translation_state: invalid")
                if not isinstance(field.get("executable"), bool):
                    errors.append(f"{where}.executable: boolean required")
                if field.get("executable") and field.get("translation_state") != "exact":
                    errors.append(f"{where}.executable: only exact fields may execute")
                for token in FORBIDDEN_TARGET_PATTERNS:
                    if token.lower() in json.dumps(field, ensure_ascii=False).lower() \
                            and field.get("translation_state") != "blocked":
                        errors.append(f"{where}: forbidden token {token!r}")
        forbidden = emitted.get("forbidden")
        required = emitted.get("required_forbidden")
        if not isinstance(forbidden, list) or not forbidden:
            errors.append("policy.emitted_contract.forbidden: non-empty list required")
        if not isinstance(required, list) or not required:
            errors.append("policy.emitted_contract.required_forbidden: non-empty list "
                          "required")
        elif isinstance(forbidden, list):
            missing = [tag for tag in required if tag not in forbidden]
            if missing:
                errors.append(f"policy.emitted_contract.forbidden: missing {missing}")

    composite = policy.get("composite_operators")
    if not isinstance(composite, dict):
        errors.append("policy.composite_operators: object required")
    else:
        if composite.get("stage_order") != list(STAGES):
            errors.append("policy.composite_operators.stage_order: must match identity")
        if not isinstance(composite.get("depends_on"), list) or not composite.get("depends_on"):
            errors.append("policy.composite_operators.depends_on: non-empty list required")
        if not composite.get("homologation_rule"):
            errors.append("policy.composite_operators.homologation_rule: required")

    dialect = policy.get("dialect_references")
    if not isinstance(dialect, list) or not dialect:
        errors.append("policy.dialect_references: non-empty list required")
    else:
        video_filter = [row for row in dialect if isinstance(row, dict)
                        and row.get("id") == "vlcopt.video-filter"]
        if len(video_filter) != 1:
            errors.append("policy.dialect_references: vlcopt.video-filter required once")
        else:
            row = video_filter[0]
            if row.get("translation_state") != "blocked":
                errors.append("vlcopt.video-filter: must stay blocked")
            if row.get("executable") is not False:
                errors.append("vlcopt.video-filter: must not be executable")
            if row.get("grammar") != "libavfilter":
                errors.append("vlcopt.video-filter: grammar must be libavfilter")
            if not row.get("evidence"):
                errors.append("vlcopt.video-filter: measured evidence required")

    forbidden = policy.get("forbidden")
    if not isinstance(forbidden, dict):
        errors.append("policy.forbidden: object required")
    else:
        patterns = forbidden.get("targets")
        required = forbidden.get("required")
        if not isinstance(patterns, list) or not patterns:
            errors.append("policy.forbidden.targets: non-empty list required")
        if not isinstance(required, list) or not required:
            errors.append("policy.forbidden.required: non-empty list required")
        elif isinstance(patterns, list):
            missing = [tag for tag in required if tag not in patterns]
            if missing:
                errors.append(f"policy.forbidden.targets: missing {missing}")
        if forbidden.get("silent_substitution") is not False:
            errors.append("policy.forbidden.silent_substitution: must be false")

    gates = policy.get("gates")
    if not isinstance(gates, dict):
        errors.append("policy.gates: object required")
    else:
        if not gates.get("approximation_requires"):
            errors.append("policy.gates.approximation_requires: required")
        if gates.get("no_silent_substitution") is not True:
            errors.append("policy.gates.no_silent_substitution: must be true")

    receivers = policy.get("receivers")
    if not isinstance(receivers, list) or not receivers:
        errors.append("policy.receivers: non-empty list required")

    if errors:
        raise DirectiveError(errors)
    return policy


# --------------------------------------------------------------------------
# Field derivation
# --------------------------------------------------------------------------
def _target_info(policy: dict, target_id: str | None) -> dict | None:
    if target_id is None:
        return None
    for row in policy.get("targets", []):
        if row.get("id") == target_id:
            return row
    return None


def _derive_field(policy: dict, kind: str, name: str, value: Any,
                  *, strict: bool = True) -> dict:
    rule = _match_field_rule(policy, kind, name)
    if rule is None:
        raise DirectiveError([f"{kind}: no field rule for {name!r}"])
    base = {"name": name, "value": str(value), "rule": rule["id"],
            "class": rule["class"]}
    if rule.get("state_source") == "operators":
        derived = derive_chain_translation(str(value), policy["operator_registry"])
        if strict and derived["kind"] == "unparseable":
            raise DirectiveError([f"{kind}.{name}: unparseable operator chain "
                                  f"({derived['reason']})"])
        base.update({
            "translation_state": derived["translation_state"],
            "target": derived["target"],
            "substitution": derived["substitution"],
            "application_status": "not_applicable",
            "executable": False,
            "homologation": derived["homologation"],
        })
        if derived.get("reason"):
            base["reason"] = derived["reason"]
        if derived.get("ab_gate"):
            base["ab_gate"] = derived["ab_gate"]
        if derived["operators"]:
            base["operators"] = derived["operators"]
        return base
    state = rule["translation_state"]
    base.update({
        "translation_state": state,
        "target": rule.get("target"),
        "substitution": rule["substitution"],
        "application_status": rule["application_status"],
        "executable": rule["executable"],
        "homologation": "homologated" if state == "exact" else "not_homologated",
    })
    if rule.get("reason"):
        base["reason"] = rule["reason"]
    if rule.get("ab_gate"):
        base["ab_gate"] = rule["ab_gate"]
    return base


FIELD_NAME = re.compile(r"^[A-Za-zÁÉÍÓÚÜÑ][\w ./\-]{0,48}$")


def _parse_named_fields(valor_original: str) -> list[dict]:
    """Split `name=value | name=value` into ordered typed field seeds.

    Free text inside a cell is never mistaken for a directive: a part whose
    prefix is not a short field name (or that carries a colon) becomes a
    `descripcion`/`nota` diagnostic field, preserving the raw text.
    """
    seeds = []
    for part in str(valor_original).split(" | "):
        part = part.strip()
        if not part:
            continue
        if "=" in part:
            name, value = part.split("=", 1)
            name = name.strip()
            if name and ":" not in name and FIELD_NAME.fullmatch(name):
                seeds.append({"name": name, "value": value.strip()})
                continue
            seeds.append({"name": "nota", "value": part})
        else:
            seeds.append({"name": "nota" if part.lower().startswith("nota:")
                          else "descripcion", "value": part})
    return seeds


def _identity(row: dict) -> dict:
    return {
        "key": row.get("key"),
        "kind": row.get("kind"),
        "directive": row.get("directiva"),
        "profile": row.get("perfil"),
        "variant": row.get("variante"),
        "stage": row.get("etapa"),
        "order": row.get("orden"),
    }


def _profile_stage_values(matrix: dict) -> dict[tuple[str, str], str]:
    values = {}
    for row in matrix.get("rows", []):
        if row.get("kind") == "etapa":
            values[(row.get("perfil"), row.get("etapa"))] = row.get("valor_original")
    return values


def _build_composites(policy: dict, matrix: dict, *, strict: bool = True) -> list[dict]:
    template = policy["composite_operators"]
    stage_order = list(template["stage_order"])
    values = _profile_stage_values(matrix)
    composites = []
    for profile in PROFILES:
        stages = []
        typed_count = 0
        for stage in stage_order:
            raw = values.get((profile, stage), "")
            filtro = None
            for part in str(raw).split(" | "):
                if part.startswith("filtro="):
                    filtro = part[len("filtro="):].strip()
            if filtro is None:
                stages.append({"stage": stage, "field": "filtro", "operators": [],
                               "typed": False, "order_preserved": False,
                               "state": "blocked", "reason": "stage_missing"})
                continue
            derived = derive_chain_translation(filtro, policy["operator_registry"])
            if strict and derived["kind"] == "unparseable":
                raise DirectiveError([f"stage_chain.{profile}.{stage}: unparseable "
                                      f"operator chain ({derived['reason']})"])
            stages.append({
                "stage": stage, "field": "filtro",
                "operators": derived["operators"],
                "typed": bool(derived["operators"]),
                "order_preserved": bool(derived["operators"]),
                "state": derived["translation_state"],
                "reason": derived.get("reason"),
            })
            if derived["operators"]:
                typed_count += 1
        untyped = [row["stage"] for row in stages if not row["typed"]]
        composite_ops = any(len(row["operators"]) > 1 for row in stages)
        homologated = (not untyped and not composite_ops and typed_count == len(stages))
        reasons = []
        if untyped:
            reasons.append("untyped_stages:" + ",".join(untyped))
        if composite_ops:
            reasons.append("composite_operator_order_dependencies")
        composites.append({
            "id": f"stage_chain.{profile}", "profile": profile,
            "stage_order": stage_order, "stages": stages,
            "depends_on": list(template["depends_on"]),
            "homologation": "homologated" if homologated else "not_homologated",
            "reason": ("all stages typed in declared order" if homologated
                       else "; ".join(reasons)),
        })
    return composites


def build_contract(matrix: dict, policy: dict, *, matrix_sha256: str | None = None,
                   source_matrix_path: str | None = None,
                   strict: bool = True) -> dict:
    """Build the typed contract from an s2-shaped REA matrix and a valid policy."""
    policy = validate_policy(policy)
    if matrix.get("schema") != MATRIX_SCHEMA:
        raise DirectiveError([f"matrix.schema: must be {MATRIX_SCHEMA}"])
    if matrix.get("key_format") != "directiva|perfil|variante|etapa":
        raise DirectiveError(["matrix.key_format: invalid"])
    rows = matrix.get("rows")
    if not isinstance(rows, list):
        raise DirectiveError(["matrix.rows: list required"])
    counts = matrix.get("counts") or {}
    binding = policy["matrix_binding"]
    if counts.get("total_rows") != len(rows):
        raise DirectiveError(["matrix.counts.total_rows: does not match rows"])
    for key, expected in CORE_COUNTS.items():
        if counts.get(key) != expected:
            raise DirectiveError([f"matrix.counts.{key}: must be {expected}"])
    if binding["counts"] != {key: counts[key] for key in CORE_COUNTS}:
        raise DirectiveError(["policy.matrix_binding.counts: matrix drift"])
    if binding["by_kind"] != counts.get("by_kind"):
        raise DirectiveError(["policy.matrix_binding.by_kind: matrix drift"])
    if matrix_sha256 is not None and matrix_sha256 != binding["sha256"]:
        raise DirectiveError(["matrix sha256: does not match the versioned binding"])

    structured = set(binding["structured_kinds"])
    entries = []
    for row in rows:
        identity = _identity(row)
        if identity["kind"] not in binding["by_kind"]:
            raise DirectiveError([f"{identity['key']}: unknown kind"])
        if identity["profile"] not in PROFILES and identity["profile"] != "GLOBAL":
            raise DirectiveError([f"{identity['key']}: unknown profile"])
        if identity["kind"] == "etapa" and identity["stage"] not in STAGES:
            raise DirectiveError([f"{identity['key']}: unknown stage"])
        seeds = (_parse_named_fields(row.get("valor_original", ""))
                 if identity["kind"] in structured
                 else [{"name": "descripcion",
                        "value": str(row.get("valor_original", ""))}])
        seen = set()
        fields = []
        for seed in seeds:
            name = seed["name"].strip()
            marker = name.lower()
            if marker in seen:
                raise DirectiveError([f"{identity['key']}: duplicate field {name!r}"])
            seen.add(marker)
            fields.append(_derive_field(policy, identity["kind"], name,
                                        seed["value"], strict=strict))
        if not fields:
            raise DirectiveError([f"{identity['key']}: no fields"])
        entries.append({
            **identity,
            "subject": "global" if identity["profile"] == "GLOBAL" else "profile",
            "homologation": ("homologated"
                             if all(field["homologation"] == "homologated"
                                    for field in fields) else "not_homologated"),
            "fields": fields,
        })
    entries.sort(key=lambda entry: entry["key"])

    composites = _build_composites(policy, matrix, strict=strict)
    shape = {
        "columns": sorted({column for row in rows for column in row}),
        "kind_columns": {
            kind: sorted({column for row in rows if row.get("kind") == kind
                          for column in row} - set(IDENTITY_COLUMNS))
            for kind in sorted(binding["by_kind"])
        },
    }
    field_count = sum(len(entry["fields"]) for entry in entries)
    by_class = {name: 0 for name in FIELD_CLASSES}
    by_state = {name: 0 for name in TRANSLATION_STATES}
    by_homologation = {name: 0 for name in HOMOLOGATIONS}
    for entry in entries:
        for field in entry["fields"]:
            by_class[field["class"]] += 1
            by_state[field["translation_state"]] += 1
            by_homologation[field["homologation"]] += 1
    contract = {
        "schema": CONTRACT_SCHEMA,
        "policy": {"schema": POLICY_SCHEMA,
                   "policy_id": policy["policy_id"],
                   "policy_version": policy["policy_version"],
                   "sha256": policy_digest(policy)},
        "source_matrix": {
            "schema": MATRIX_SCHEMA,
            "sha256": matrix_sha256 or binding["sha256"],
            "path": source_matrix_path or binding.get("path")
                    or "work/visual-policy/matrix/matrix.json",
            "rows": len(rows),
            "key_format": matrix["key_format"],
            "counts": {key: counts[key] for key in CORE_COUNTS},
            "by_kind": dict(sorted(binding["by_kind"].items())),
        },
        "generated_by": "tools/policy/build-quality-directive-contract.py",
        "counts": {
            "entries": len(entries),
            "fields": field_count,
            "by_kind": dict(sorted(binding["by_kind"].items())),
            "by_class": by_class,
            "by_state": by_state,
            "by_homologation": by_homologation,
            "composites": len(composites),
        },
        "matrix_shape": shape,
        "entries": entries,
        "composites": composites,
    }
    return validate_contract(contract, policy, schema=load_schema())


# --------------------------------------------------------------------------
# Contract validation
# --------------------------------------------------------------------------
def _validate_field(field: dict, policy: dict, kind: str, where: str,
                    targets: dict[str, dict], errors: list[str]) -> None:
    if not isinstance(field, dict):
        errors.append(f"{where}: object required")
        return
    unknown = set(field) - FIELD_KEYS
    if unknown:
        errors.append(f"{where}: unknown keys {sorted(unknown)}")
    name = field.get("name")
    if not isinstance(name, str) or not name:
        errors.append(f"{where}.name: non-empty string required")
        return
    if not isinstance(field.get("value"), str):
        errors.append(f"{where}.value: string required")
    rule = _match_field_rule(policy, kind, name)
    if rule is None:
        errors.append(f"{where}: no policy rule for field {name!r}")
        return
    if field.get("rule") != rule["id"]:
        errors.append(f"{where}.rule: expected {rule['id']!r}")
    if field.get("class") != rule["class"]:
        errors.append(f"{where}.class: does not match policy rule")
    if field.get("class") not in FIELD_CLASSES:
        errors.append(f"{where}.class: invalid")
    state = field.get("translation_state")
    if state not in TRANSLATION_STATES:
        errors.append(f"{where}.translation_state: invalid")
    if field.get("substitution") not in SUBSTITUTIONS:
        errors.append(f"{where}.substitution: invalid")
    if field.get("application_status") not in APPLICATION_STATUSES:
        errors.append(f"{where}.application_status: invalid")
    if not isinstance(field.get("executable"), bool):
        errors.append(f"{where}.executable: boolean required")
    if field.get("homologation") not in HOMOLOGATIONS:
        errors.append(f"{where}.homologation: invalid")

    operators = field.get("operators", [])
    if not isinstance(operators, list):
        errors.append(f"{where}.operators: list required")
        operators = []
    for index, operator in enumerate(operators):
        ow = f"{where}.operators[{index}]"
        if not isinstance(operator, dict) or set(operator) != OPERATOR_KEYS:
            errors.append(f"{ow}: object with op/params required")
            continue
        if operator.get("op") not in (policy["operator_registry"].get("operators") or {}):
            errors.append(f"{ow}.op: unknown operator")
        if not isinstance(operator.get("params"), dict):
            errors.append(f"{ow}.params: object required")
    for detail in validate_typed_operators(operators, policy["operator_registry"]):
        errors.append(f"{where}.{detail}")

    if rule.get("state_source") == "operators":
        derived = derive_chain_translation(field.get("value", ""),
                                           policy["operator_registry"])
        if operators != derived["operators"]:
            errors.append(f"{where}.operators: do not match the typed chain")
        if state != derived["translation_state"]:
            errors.append(f"{where}.translation_state: does not match the chain")
        if field.get("target") != derived["target"]:
            errors.append(f"{where}.target: does not match the chain")
        if field.get("homologation") != derived["homologation"]:
            errors.append(f"{where}.homologation: does not match the chain")
        if field.get("ab_gate") != derived["ab_gate"]:
            errors.append(f"{where}.ab_gate: does not match the chain")
    else:
        if operators:
            errors.append(f"{where}.operators: only operator-chain rules may carry them")
        if state != rule["translation_state"]:
            errors.append(f"{where}.translation_state: does not match policy rule")
        if field.get("target") != rule.get("target"):
            errors.append(f"{where}.target: does not match policy rule")
        if field.get("homologation") != (
                "homologated" if state == "exact" else "not_homologated"):
            errors.append(f"{where}.homologation: inconsistent with state")

    target = field.get("target")
    if target is not None:
        if target not in targets:
            errors.append(f"{where}.target: undeclared target {target!r}")
        elif targets[target]["field_class"] != field.get("class"):
            errors.append(f"{where}.target: field_class mismatch")
    elif field.get("class") != "diagnostic" and state in ("exact", "blocked",
                                                           "unsupported", "approximation_pending_ab"):
        if state == "exact" and field.get("class") != "diagnostic":
            errors.append(f"{where}.target: exact non-diagnostic field needs a target")

    if state == "approximation_pending_ab":
        if field.get("substitution") != "declared":
            errors.append(f"{where}: approximation requires declared substitution")
        if not field.get("ab_gate"):
            errors.append(f"{where}.ab_gate: required for approximation")
    if state == "exact" and field.get("substitution") != "none":
        errors.append(f"{where}: exact translations cannot substitute")
    if state in ("blocked", "unsupported") and not field.get("reason"):
        errors.append(f"{where}.reason: required for {state}")
    if field.get("executable") and state != "exact":
        errors.append(f"{where}.executable: only exact fields may execute")
    if field.get("executable"):
        errors.append(f"{where}.executable: matrix fields are not emitted in v1")
    if field.get("class") == "diagnostic":
        if target is not None:
            errors.append(f"{where}: diagnostics cannot target an emission")
        if field.get("executable"):
            errors.append(f"{where}: diagnostics are not executable")
    for token in FORBIDDEN_TARGET_PATTERNS:
        if target and token.lower() in target.lower():
            errors.append(f"{where}.target: forbidden {token!r}")


def validate_contract(contract: dict, policy: dict, *,
                      schema: dict | None = None) -> dict:
    """Fail closed on a contract that drifted from its policy or schema."""
    if not isinstance(contract, dict):
        raise DirectiveError(["contract: object required"])
    errors: list[str] = []
    unknown = set(contract) - CONTRACT_KEYS
    if unknown:
        errors.append(f"contract: unknown top-level keys {sorted(unknown)}")
    if contract.get("schema") != CONTRACT_SCHEMA:
        errors.append(f"contract.schema: must be {CONTRACT_SCHEMA}")
    try:
        policy = validate_policy(policy)
    except DirectiveError as exc:
        raise DirectiveError(["policy invalid: " + error for error in exc.errors])
    policy_block = contract.get("policy")
    if not isinstance(policy_block, dict):
        errors.append("contract.policy: object required")
    else:
        if policy_block.get("schema") != POLICY_SCHEMA:
            errors.append("contract.policy.schema: invalid")
        if policy_block.get("policy_version") != policy["policy_version"]:
            errors.append("contract.policy.policy_version: does not match policy")
        if policy_block.get("sha256") != policy_digest(policy):
            errors.append("contract.policy.sha256: does not match policy digest")

    binding = policy["matrix_binding"]
    source = contract.get("source_matrix")
    if not isinstance(source, dict):
        errors.append("contract.source_matrix: object required")
    else:
        if source.get("schema") != MATRIX_SCHEMA:
            errors.append("contract.source_matrix.schema: invalid")
        if source.get("sha256") != binding["sha256"]:
            errors.append("contract.source_matrix.sha256: does not match policy")
        if source.get("rows") != binding["rows"]:
            errors.append("contract.source_matrix.rows: does not match policy")
        if source.get("key_format") != binding["key_format"]:
            errors.append("contract.source_matrix.key_format: invalid")
        if source.get("counts") != binding["counts"]:
            errors.append("contract.source_matrix.counts: does not match policy")
        if source.get("by_kind") != binding["by_kind"]:
            errors.append("contract.source_matrix.by_kind: does not match policy")

    shape = contract.get("matrix_shape")
    if not isinstance(shape, dict):
        errors.append("contract.matrix_shape: object required")
    else:
        kind_columns = shape.get("kind_columns")
        if not isinstance(kind_columns, dict) or set(kind_columns) != set(binding["by_kind"]):
            errors.append("contract.matrix_shape.kind_columns: kind drift")
        else:
            covered = {(row["kind"], row["column"].lower())
                       for row in policy.get("kind_fields", [])
                       if isinstance(row, dict)}
            covered |= {("*", column.lower()) for column in policy["row_diagnostics"]}
            for kind, columns in kind_columns.items():
                for column in columns:
                    if column in IDENTITY_COLUMNS:
                        continue
                    if (kind, column.lower()) not in covered and \
                            ("*", column.lower()) not in covered:
                        errors.append(
                            f"contract.matrix_shape: unclassified column {kind}.{column}")

    targets = {row["id"]: row for row in policy.get("targets", [])}
    entries = contract.get("entries")
    if not isinstance(entries, list):
        errors.append("contract.entries: list required")
        entries = []
    if len(entries) != binding["rows"]:
        errors.append(f"contract.entries: expected {binding['rows']}, got {len(entries)}")
    keys = set()
    kind_count: dict[str, int] = {kind: 0 for kind in binding["by_kind"]}
    by_class = {name: 0 for name in FIELD_CLASSES}
    by_state = {name: 0 for name in TRANSLATION_STATES}
    by_homologation = {name: 0 for name in HOMOLOGATIONS}
    fields_total = 0
    for index, entry in enumerate(entries):
        where = f"contract.entries[{index}]"
        if not isinstance(entry, dict):
            errors.append(f"{where}: object required")
            continue
        unknown = set(entry) - ENTRY_KEYS
        if unknown:
            errors.append(f"{where}: unknown keys {sorted(unknown)}")
        key = entry.get("key")
        if not isinstance(key, str) or not key:
            errors.append(f"{where}.key: required")
            continue
        if key in keys:
            errors.append(f"{where}.key: duplicate {key!r}")
        keys.add(key)
        parts = key.split("|")
        if len(parts) != 4:
            errors.append(f"{where}.key: must be directiva|perfil|variante|etapa")
        else:
            expected = (entry.get("directive"), entry.get("profile"),
                        entry.get("variant"), entry.get("stage"))
            if tuple(parts) != expected:
                errors.append(f"{where}.key: does not match identity fields")
        kind = entry.get("kind")
        if kind not in binding["by_kind"]:
            errors.append(f"{where}.kind: unknown")
        else:
            kind_count[kind] += 1
        if entry.get("profile") not in PROFILES and entry.get("profile") != "GLOBAL":
            errors.append(f"{where}.profile: unknown")
        if kind == "etapa" and entry.get("stage") not in STAGES:
            errors.append(f"{where}.stage: unknown")
        if not _is_int(entry.get("order")):
            errors.append(f"{where}.order: integer required")
        if entry.get("subject") not in ("profile", "global"):
            errors.append(f"{where}.subject: invalid")
        if entry.get("homologation") not in HOMOLOGATIONS:
            errors.append(f"{where}.homologation: invalid")
        fields = entry.get("fields")
        if not isinstance(fields, list) or not fields:
            errors.append(f"{where}.fields: non-empty list required")
            continue
        names = set()
        for findex, field in enumerate(fields):
            fw = f"{where}.fields[{findex}]"
            if isinstance(field, dict):
                marker = str(field.get("name", "")).strip().lower()
                if marker in names:
                    errors.append(f"{fw}: duplicate field name {marker!r}")
                names.add(marker)
            _validate_field(field, policy, kind, fw, targets, errors)
            if isinstance(field, dict):
                if field.get("class") in by_class:
                    by_class[field["class"]] += 1
                if field.get("translation_state") in by_state:
                    by_state[field["translation_state"]] += 1
                if field.get("homologation") in by_homologation:
                    by_homologation[field["homologation"]] += 1
        fields_total += len(fields)
        expected_homologation = ("homologated"
                                 if all(isinstance(field, dict) and
                                        field.get("homologation") == "homologated"
                                        for field in fields)
                                 else "not_homologated")
        if entry.get("homologation") != expected_homologation:
            errors.append(f"{where}.homologation: inconsistent with fields")
    if kind_count != binding["by_kind"]:
        errors.append(f"contract.entries: kind counts {kind_count} != policy")

    counts = contract.get("counts")
    if not isinstance(counts, dict):
        errors.append("contract.counts: object required")
    else:
        expected_counts = {"entries": len(entries), "fields": fields_total,
                           "by_kind": dict(sorted(binding["by_kind"].items())),
                           "by_class": by_class, "by_state": by_state,
                           "by_homologation": by_homologation}
        for key, value in expected_counts.items():
            if counts.get(key) != value:
                errors.append(f"contract.counts.{key}: does not match entries")

    composites = contract.get("composites")
    if not isinstance(composites, list) or len(composites) != len(PROFILES):
        errors.append("contract.composites: one entry per profile required")
        composites = []
    seen_profiles = set()
    for index, composite in enumerate(composites):
        where = f"contract.composites[{index}]"
        if not isinstance(composite, dict):
            errors.append(f"{where}: object required")
            continue
        unknown = set(composite) - COMPOSITE_KEYS
        if unknown:
            errors.append(f"{where}: unknown keys {sorted(unknown)}")
        profile = composite.get("profile")
        if profile not in PROFILES or profile in seen_profiles:
            errors.append(f"{where}.profile: invalid or duplicate")
        seen_profiles.add(profile)
        if composite.get("stage_order") != list(STAGES):
            errors.append(f"{where}.stage_order: must be the canonical L1-L7 order")
        if not isinstance(composite.get("depends_on"), list) or \
                not composite.get("depends_on"):
            errors.append(f"{where}.depends_on: non-empty list required")
        stages = composite.get("stages")
        if not isinstance(stages, list) or len(stages) != len(STAGES):
            errors.append(f"{where}.stages: seven stages required")
            continue
        if [row.get("stage") for row in stages] != list(STAGES):
            errors.append(f"{where}.stages: order/dependencies not preserved")
        typed = [row for row in stages if row.get("typed")]
        untyped = [row for row in stages if not row.get("typed")]
        has_composite = any(len(row.get("operators") or []) > 1 for row in stages)
        must_be_unhomologated = bool(untyped) or has_composite
        if must_be_unhomologated and composite.get("homologation") != "not_homologated":
            errors.append(f"{where}: untyped/composite stages must be not_homologated")
        if composite.get("homologation") == "not_homologated" and \
                not composite.get("reason"):
            errors.append(f"{where}.reason: required when not_homologated")
        for sindex, stage in enumerate(stages):
            sw = f"{where}.stages[{sindex}]"
            if not isinstance(stage, dict):
                errors.append(f"{sw}: object required")
                continue
            unknown = set(stage) - COMPOSITE_STAGE_KEYS
            if unknown:
                errors.append(f"{sw}: unknown keys {sorted(unknown)}")
            if stage.get("typed") and not stage.get("operators"):
                errors.append(f"{sw}: typed stage without operators")
            if not stage.get("typed") and stage.get("operators"):
                errors.append(f"{sw}: untyped stage cannot carry operators")
            if stage.get("typed") and not stage.get("order_preserved"):
                errors.append(f"{sw}: typed stage must preserve order")
            for operator in stage.get("operators") or []:
                if not isinstance(operator, dict) or \
                        operator.get("op") not in (policy["operator_registry"].get("operators") or {}):
                    errors.append(f"{sw}: unknown operator")

    if schema is not None:
        errors.extend(check_schema(contract, schema))
    if errors:
        raise DirectiveError(errors)
    return contract


# --------------------------------------------------------------------------
# Convenience entry point
# --------------------------------------------------------------------------
def load_all(policy_path=POLICY_PATH, contract_path=CONTRACT_PATH,
             schema_path=SCHEMA_PATH) -> tuple[dict, dict, dict]:
    policy = load_policy(policy_path)
    schema = load_schema(schema_path)
    contract = load_contract(contract_path, policy)
    if contract.get("policy", {}).get("sha256") != policy_digest(policy):
        raise DirectiveError(["contract.policy.sha256: stale policy"])
    return policy, contract, schema
