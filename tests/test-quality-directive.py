#!/usr/bin/env python3
"""Tests for the typed quality directive contract and versioned policy (s5).

The contract is derived from the s2 REA matrix (`directiva|perfil|variante|etapa`,
290 rows) and classifies every directive field as `http_header`,
`catalog_attribute`, `actuator_parameter` or `diagnostic`, with a closed
translation state: `exact`, `approximation_pending_ab`, `unsupported` or
`blocked`. Doctrine: docs/QUALITY-DIRECTIVE.md v1.3 §16.2 D2 — `vlcopt.video-filter`
is a dialect reference, never an emission; free chains are forbidden; a composite
that cannot preserve order/dependencies is `not_homologated`.

Uso:
    python tests/test-quality-directive.py
"""

from __future__ import annotations

import copy
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

import quality_directive as qd  # noqa: E402

MATRIX = pathlib.Path(os.environ.get(
    "APE_REA_MATRIX", str(ROOT.parent / "matrix" / "matrix.json")))

POLICY = qd.load_policy()
CONTRACT = qd.load_contract(qd.CONTRACT_PATH, POLICY)
SCHEMA = qd.load_schema()


def find_field(kind: str, name: str, document: dict | None = None) -> tuple[dict, dict]:
    document = document if document is not None else CONTRACT
    for entry in document["entries"]:
        if entry["kind"] != kind:
            continue
        for field in entry["fields"]:
            if field["name"] == name:
                return entry, field
    raise AssertionError(f"field {kind}.{name} not found")


def first_with(predicate, document: dict | None = None) -> dict:
    document = document if document is not None else CONTRACT
    for entry in document["entries"]:
        for field in entry["fields"]:
            if predicate(field):
                return field
    raise AssertionError("no matching field")


class PolicyTests(unittest.TestCase):
    def test_policy_is_versioned_and_bounded(self):
        self.assertEqual(POLICY["schema"], qd.POLICY_SCHEMA)
        self.assertEqual(POLICY["policy_version"], "1.0.0")
        self.assertRegex(POLICY["policy_version"], r"^\d+\.\d+\.\d+$")
        self.assertEqual(POLICY["matrix_binding"]["counts"],
                         {"profiles": 12, "stages": 84, "combinations": 60,
                          "norms": 13})
        self.assertEqual(POLICY["matrix_binding"]["rows"], 290)
        self.assertEqual(sum(POLICY["matrix_binding"]["by_kind"].values()), 290)
        self.assertEqual(len(POLICY["field_rules"]), 115)
        self.assertEqual(len(POLICY["operator_registry"]["operators"]), 10)
        self.assertEqual(len(POLICY["dialect_references"]), 2)

    def test_policy_enums_are_closed(self):
        self.assertEqual(POLICY["enums"]["field_class"],
                         ["http_header", "catalog_attribute", "actuator_parameter",
                          "diagnostic"])
        self.assertEqual(POLICY["enums"]["translation_state"],
                         ["exact", "approximation_pending_ab", "unsupported",
                          "blocked"])
        self.assertEqual(POLICY["enums"]["homologation"],
                         ["homologated", "not_homologated"])

    def test_video_filter_dialect_reference_is_blocked(self):
        refs = {row["id"]: row for row in POLICY["dialect_references"]}
        self.assertIn("vlcopt.video-filter", refs)
        row = refs["vlcopt.video-filter"]
        self.assertEqual(row["grammar"], "libavfilter")
        self.assertEqual(row["translation_state"], "blocked")
        self.assertFalse(row["executable"])
        self.assertTrue(row["evidence"])

    def test_policy_rejects_unknown_translation_state(self):
        policy = copy.deepcopy(POLICY)
        policy["field_rules"][0]["translation_state"] = "probe_exact"
        self.assert_rejected(qd.validate_policy, policy, "translation_state")

    def test_policy_rejects_widened_extvlcopt_allowlist(self):
        policy = copy.deepcopy(POLICY)
        policy["targets"].append({
            "id": "#EXTVLCOPT.video-filter", "field_class": "http_header",
            "receiver": "ott_navigator_1_7_6_1", "executable": True,
            "status": "implemented"})
        self.assert_rejected(qd.validate_policy, policy, "video-filter")

    def test_policy_rejects_removed_dialect_reference(self):
        policy = copy.deepcopy(POLICY)
        policy["dialect_references"] = [row for row in policy["dialect_references"]
                                        if row["id"] != "vlcopt.video-filter"]
        self.assert_rejected(qd.validate_policy, policy, "vlcopt.video-filter")

    def test_policy_rejects_free_chain_capability(self):
        policy = copy.deepcopy(POLICY)
        policy["operator_registry"]["free_chains"] = "allowed"
        self.assert_rejected(qd.validate_policy, policy, "free_chains")

    def test_policy_rejects_approximation_without_gate(self):
        policy = copy.deepcopy(POLICY)
        policy["operator_registry"]["operators"]["bwdif"]["ab_gate"] = ""
        self.assert_rejected(qd.validate_policy, policy, "ab_gate")

    def test_policy_rejects_undeclared_target(self):
        policy = copy.deepcopy(POLICY)
        for rule in policy["field_rules"]:
            if rule["id"] == "http.attribute":
                rule["target"] = "#EXTHTTP.NotDeclared"
        self.assert_rejected(qd.validate_policy, policy, "undeclared target")

    def test_policy_rejects_duplicate_rule_id(self):
        policy = copy.deepcopy(POLICY)
        policy["field_rules"].append({**copy.deepcopy(policy["field_rules"][0]),
                                      "match": {"field": "otro_campo"}})
        self.assert_rejected(qd.validate_policy, policy, "duplicate")

    def test_policy_rejects_missing_row_diagnostic_coverage(self):
        policy = copy.deepcopy(POLICY)
        policy["kind_fields"] = [row for row in policy["kind_fields"]
                                 if not (row["kind"] == "*" and
                                         row["column"] == "evidencia")]
        self.assert_rejected(qd.validate_policy, policy, "missing row diagnostic")

    def assert_rejected(self, validator, document, needle):
        with self.assertRaises(qd.DirectiveError) as ctx:
            validator(document)
        joined = " | ".join(ctx.exception.errors)
        self.assertIn(needle, joined, joined)


class ContractShape(unittest.TestCase):
    def test_counts_and_core_matrix_are_exact(self):
        counts = CONTRACT["counts"]
        self.assertEqual(counts["entries"], 290)
        self.assertEqual(counts["fields"], 887)
        self.assertEqual(counts["composites"], 12)
        self.assertEqual(counts["by_kind"]["perfil_def"], 12)
        self.assertEqual(counts["by_kind"]["etapa"], 84)
        self.assertEqual(counts["by_kind"]["combinacion"], 60)
        self.assertEqual(counts["by_kind"]["norma"], 13)
        self.assertEqual(sum(counts["by_kind"].values()), 290)

    def test_every_class_and_state_is_exercised(self):
        missing_classes = [name for name, value
                           in CONTRACT["counts"]["by_class"].items() if value == 0]
        missing_states = [name for name, value
                          in CONTRACT["counts"]["by_state"].items() if value == 0]
        missing_homologation = [name for name, value
                                in CONTRACT["counts"]["by_homologation"].items()
                                if value == 0]
        self.assertEqual(missing_classes, [])
        self.assertEqual(missing_states, [])
        self.assertEqual(missing_homologation, [])

    def test_identity_keys_are_unique_and_parse(self):
        keys = [entry["key"] for entry in CONTRACT["entries"]]
        self.assertEqual(len(keys), len(set(keys)))
        for entry in CONTRACT["entries"]:
            parts = entry["key"].split("|")
            self.assertEqual(len(parts), 4)
            self.assertEqual(tuple(parts), (entry["directive"], entry["profile"],
                                            entry["variant"], entry["stage"]))
            self.assertIn(entry["subject"], ("profile", "global"))

    def test_matrix_binding_is_the_policy_binding(self):
        source = CONTRACT["source_matrix"]
        self.assertEqual(source["sha256"], POLICY["matrix_binding"]["sha256"])
        self.assertEqual(source["rows"], 290)
        self.assertEqual(source["counts"], POLICY["matrix_binding"]["counts"])
        self.assertEqual(source["by_kind"], POLICY["matrix_binding"]["by_kind"])

    def test_contract_policy_digest_is_current(self):
        self.assertEqual(CONTRACT["policy"]["sha256"], qd.policy_digest(POLICY))
        self.assertEqual(CONTRACT["policy"]["policy_version"],
                         POLICY["policy_version"])

    def test_every_field_has_a_policy_rule(self):
        for entry in CONTRACT["entries"]:
            for field in entry["fields"]:
                rule = qd._match_field_rule(POLICY, entry["kind"], field["name"])
                self.assertIsNotNone(rule, f"{entry['key']}: {field['name']}")
                self.assertEqual(field["rule"], rule["id"])

    def test_matrix_shape_is_fully_classified(self):
        covered = {(row["kind"], row["column"].lower())
                   for row in POLICY["kind_fields"]}
        covered |= {("*", column.lower()) for column in POLICY["row_diagnostics"]}
        for kind, columns in CONTRACT["matrix_shape"]["kind_columns"].items():
            for column in columns:
                if column in qd.IDENTITY_COLUMNS:
                    continue
                self.assertIn((kind, column.lower()), covered,
                              f"unclassified {kind}.{column}")


class NoForbiddenEmission(unittest.TestCase):
    def test_contract_json_has_no_video_filter_tag(self):
        payload = json.dumps(CONTRACT, ensure_ascii=False)
        self.assertNotIn("#EXTVLCOPT:video-filter", payload)
        self.assertNotIn("#KODIPROP", payload)

    def test_no_field_targets_a_forbidden_tag(self):
        for entry in CONTRACT["entries"]:
            for field in entry["fields"]:
                target = field.get("target")
                if target is None:
                    continue
                self.assertNotIn("video-filter", target.lower())
                self.assertNotIn("kodiprop", target.lower())

    def test_extvlcopt_targets_stay_in_the_measured_allowlist(self):
        for target in POLICY["targets"]:
            if target["id"].startswith("#EXTVLCOPT."):
                key = target["id"].split(".", 1)[1]
                self.assertIn(key, qd.OTT_EXTVLCOPT_ALLOWLIST)

    def test_emitted_contract_never_emits_the_dead_tag(self):
        emitted = POLICY["emitted_contract"]
        states = {field["id"]: field["translation_state"]
                  for field in emitted["fields"]}
        self.assertEqual(states["actuator.video-filter"], "blocked")
        self.assertEqual(states["actuator.kodiprop"], "blocked")
        self.assertEqual(states["catalog.codec"], "unsupported")
        for field in emitted["fields"]:
            if field["executable"]:
                self.assertEqual(field["translation_state"], "exact")
                self.assertNotIn("video-filter", json.dumps(field).lower())
        self.assertIn("#EXTVLCOPT:video-filter", emitted["forbidden"])


class TypedOperators(unittest.TestCase):
    def test_chains_are_typed_with_registry_operators(self):
        operators = POLICY["operator_registry"]["operators"]
        chain_fields = 0
        for entry in CONTRACT["entries"]:
            for field in entry["fields"]:
                if "operators" not in field:
                    continue
                chain_fields += 1
                for operator in field["operators"]:
                    self.assertIn(operator["op"], operators)
                    self.assertIsInstance(operator["params"], dict)
                    errors = qd.validate_typed_operators([operator],
                                                         POLICY["operator_registry"])
                    self.assertEqual(errors, [])
        self.assertGreaterEqual(chain_fields, 100)

    def test_composites_are_not_homologated(self):
        self.assertEqual(len(CONTRACT["composites"]), 12)
        for composite in CONTRACT["composites"]:
            self.assertEqual(composite["stage_order"], list(qd.STAGES))
            self.assertEqual([row["stage"] for row in composite["stages"]],
                             list(qd.STAGES))
            self.assertEqual(composite["homologation"], "not_homologated")
            self.assertTrue(composite["reason"])
            untyped = [row["stage"] for row in composite["stages"]
                       if not row["typed"]]
            self.assertIn("L4_scale_to_canvas", untyped)

    def test_approximations_declare_substitution_and_gate(self):
        approximate = [field for entry in CONTRACT["entries"]
                       for field in entry["fields"]
                       if field["translation_state"] == "approximation_pending_ab"]
        self.assertGreaterEqual(len(approximate), 48)
        for field in approximate:
            self.assertEqual(field["substitution"], "declared")
            self.assertTrue(field.get("ab_gate"))
            self.assertFalse(field["executable"])
            self.assertTrue(field.get("reason"))

    def test_blocked_and_unsupported_declare_a_reason(self):
        for entry in CONTRACT["entries"]:
            for field in entry["fields"]:
                if field["translation_state"] in ("blocked", "unsupported"):
                    self.assertTrue(field.get("reason"),
                                    f"{entry['key']}.{field['name']}")
                    self.assertEqual(field["substitution"], "none")

    def test_exact_translations_do_not_substitute(self):
        for entry in CONTRACT["entries"]:
            for field in entry["fields"]:
                if field["translation_state"] == "exact":
                    self.assertEqual(field["substitution"], "none")
                    self.assertEqual(field["homologation"], "homologated")

    def test_no_field_is_executable_in_contract_v1(self):
        for entry in CONTRACT["entries"]:
            for field in entry["fields"]:
                self.assertFalse(field["executable"])

    def test_diagnostics_never_target_an_emission(self):
        for entry in CONTRACT["entries"]:
            for field in entry["fields"]:
                if field["class"] == "diagnostic":
                    self.assertIsNone(field.get("target"))


class ContractRejects(unittest.TestCase):
    def assert_rejected(self, mutate, needle):
        contract = copy.deepcopy(CONTRACT)
        mutate(contract)
        with self.assertRaises(qd.DirectiveError) as ctx:
            qd.validate_contract(contract, POLICY)
        joined = " | ".join(ctx.exception.errors)
        self.assertIn(needle, joined, joined)

    @staticmethod
    def field(contract, kind, name):
        return find_field(kind, name, contract)

    @staticmethod
    def first(contract, predicate):
        return first_with(predicate, contract)

    def test_rejects_video_filter_target(self):
        def mutate(contract):
            entry, field = self.field(contract, "perfil_def", "nombre")
            field["target"] = "#EXTVLCOPT:video-filter=bwdif"
        self.assert_rejected(mutate, "video-filter")

    def test_rejects_kodiprop_target(self):
        def mutate(contract):
            entry, field = self.field(contract, "perfil_def", "nombre")
            field["target"] = "#KODIPROP:video-filter=hqdn3d"
        self.assert_rejected(mutate, "KODIPROP")

    def test_rejects_free_chain_as_target(self):
        def mutate(contract):
            entry, field = self.field(contract, "perfil_def", "nombre")
            field["target"] = "nlmeans=s=3.0:p=7:r=15"
        self.assert_rejected(mutate, "target")

    def test_rejects_unknown_operator(self):
        def mutate(contract):
            field = self.first(contract, lambda f: f.get("operators"))
            field["operators"][0]["op"] = "exec"
        self.assert_rejected(mutate, "unknown operator")

    def test_rejects_unknown_param(self):
        def mutate(contract):
            field = self.first(contract, lambda f: f.get("operators"))
            field["operators"][0]["params"]["arbitrary"] = 1
        self.assert_rejected(mutate, "unknown param")

    def test_rejects_out_of_range_param(self):
        def mutate(contract):
            field = self.first(
                contract,
                lambda f: any(op["op"] == "minterpolate"
                              for op in f.get("operators", [])))
            for operator in field["operators"]:
                if operator["op"] == "minterpolate":
                    operator["params"]["fps"] = 999
        self.assert_rejected(mutate, "out of registry bounds")

    def test_rejects_silent_substitution(self):
        def mutate(contract):
            entry, field = self.field(contract, "perfil_def", "nombre")
            field["substitution"] = "declared"
        self.assert_rejected(mutate, "cannot substitute")

    def test_rejects_approximation_without_gate(self):
        def mutate(contract):
            field = self.first(
                contract,
                lambda f: f["translation_state"] == "approximation_pending_ab")
            field.pop("ab_gate", None)
        self.assert_rejected(mutate, "ab_gate")

    def test_rejects_blocked_without_reason(self):
        def mutate(contract):
            field = self.first(
                contract,
                lambda f: f["translation_state"] == "blocked" and f.get("reason"))
            field.pop("reason")
        self.assert_rejected(mutate, "reason")

    def test_rejects_class_drift(self):
        def mutate(contract):
            entry, field = self.field(contract, "perfil_def", "nombre")
            field["class"] = "diagnostic"
        self.assert_rejected(mutate, "class")

    def test_rejects_unclassified_field(self):
        def mutate(contract):
            entry, field = self.field(contract, "perfil_def", "nombre")
            field["name"] = "free_chain"
        self.assert_rejected(mutate, "no policy rule")

    def test_rejects_duplicate_key(self):
        def mutate(contract):
            contract["entries"].append(copy.deepcopy(contract["entries"][0]))
        self.assert_rejected(mutate, "duplicate")

    def test_rejects_missing_entry(self):
        def mutate(contract):
            contract["entries"].pop()
        self.assert_rejected(mutate, "expected 290")

    def test_rejects_unknown_profile(self):
        def mutate(contract):
            contract["entries"][0]["profile"] = "P9"
        self.assert_rejected(mutate, "unknown")

    def test_rejects_executable_matrix_field(self):
        def mutate(contract):
            entry, field = self.field(contract, "perfil_def", "nombre")
            field["executable"] = True
        self.assert_rejected(mutate, "executable")

    def test_rejects_stale_policy_digest(self):
        def mutate(contract):
            contract["policy"]["policy_version"] = "9.9.9"
        self.assert_rejected(mutate, "policy_version")

    def test_rejects_composite_order_change(self):
        def mutate(contract):
            stages = contract["composites"][0]["stages"]
            stages[0], stages[1] = stages[1], stages[0]
        self.assert_rejected(mutate, "order")

    def test_rejects_composite_homologated_with_untyped_stage(self):
        def mutate(contract):
            contract["composites"][0]["homologation"] = "homologated"
        self.assert_rejected(mutate, "not_homologated")

    def test_rejects_composite_without_reason(self):
        def mutate(contract):
            contract["composites"][0].pop("reason")
        self.assert_rejected(mutate, "reason")

    def test_rejects_entry_homologation_drift(self):
        def mutate(contract):
            entry = next(row for row in contract["entries"]
                         if row["homologation"] == "not_homologated")
            entry["homologation"] = "homologated"
        self.assert_rejected(mutate, "inconsistent")

    def test_rejects_duplicate_field_name(self):
        def mutate(contract):
            entry = contract["entries"][0]
            entry["fields"].append(copy.deepcopy(entry["fields"][0]))
        self.assert_rejected(mutate, "duplicate field")


class SchemaGate(unittest.TestCase):
    def test_contract_matches_its_schema(self):
        self.assertEqual(qd.check_schema(CONTRACT, SCHEMA), [])

    def test_schema_rejects_incomplete_document(self):
        errors = qd.check_schema({"schema": qd.CONTRACT_SCHEMA}, SCHEMA)
        self.assertTrue(errors)
        self.assertTrue(any("missing required" in error for error in errors))

    def test_schema_rejects_wrong_enum(self):
        contract = copy.deepcopy(CONTRACT)
        contract["entries"][0]["fields"][0]["class"] = "arbitrary_class"
        errors = qd.check_schema(contract, SCHEMA)
        self.assertTrue(errors)


class ChainParser(unittest.TestCase):
    def test_typed_chain(self):
        ops = qd.parse_operator_chain(
            "nlmeans=s=3.0:p=7:r=15, gradfun=radius=16:strength=1.0",
            POLICY["operator_registry"])
        self.assertEqual([op["op"] for op in ops], ["nlmeans", "gradfun"])
        self.assertEqual(ops[0]["params"]["s"], 3.0)

    def test_positional_chain(self):
        ops = qd.parse_operator_chain("unsharp=5:5:0.15:5:5:0",
                                      POLICY["operator_registry"])
        self.assertEqual(ops[0]["params"]["luma_msize_x"], 5)
        self.assertEqual(ops[0]["params"]["chroma_amount"], 0.0)

    def test_unknown_operator_fails(self):
        with self.assertRaises(qd.ChainError) as ctx:
            qd.parse_operator_chain("evilfilter=x", POLICY["operator_registry"])
        self.assertIn("unknown_operator", ctx.exception.reason)

    def test_out_of_range_param_fails(self):
        with self.assertRaises(qd.ChainError) as ctx:
            qd.parse_operator_chain("minterpolate=fps=999:mi_mode=mci:mc_mode=aobmc:"
                                    "vsbmc=1:me=epzs:scd=5",
                                    POLICY["operator_registry"])
        self.assertIn("param_above_max", ctx.exception.reason)

    def test_prose_reference_is_not_a_chain(self):
        derived = qd.derive_chain_translation(
            "ref: profiles.P0.output_scale — lanczos contain + pad black",
            POLICY["operator_registry"])
        self.assertEqual(derived["kind"], "reference")
        self.assertEqual(derived["translation_state"], "blocked")
        self.assertEqual(derived["operators"], [])

    def test_composite_is_not_homologated(self):
        derived = qd.derive_chain_translation(
            "nlmeans=s=3.0:p=7:r=15, gradfun=radius=16:strength=1.0",
            POLICY["operator_registry"])
        self.assertEqual(derived["kind"], "composite")
        self.assertEqual(derived["homologation"], "not_homologated")


class Builder(unittest.TestCase):
    def test_matrix_binding_matches_the_s2_file(self):
        if not MATRIX.is_file():
            self.skipTest("s2 matrix not present in this checkout")
        actual = hashlib.sha256(MATRIX.read_bytes()).hexdigest()
        self.assertEqual(actual, POLICY["matrix_binding"]["sha256"])

    def test_committed_contract_is_the_canonical_rebuild(self):
        if not MATRIX.is_file():
            self.skipTest("s2 matrix not present in this checkout")
        matrix = qd.load_json(MATRIX)
        rebuilt = qd.build_contract(
            matrix, POLICY,
            matrix_sha256=hashlib.sha256(MATRIX.read_bytes()).hexdigest())
        payload = (json.dumps(rebuilt, ensure_ascii=False, indent=1, sort_keys=True)
                   + "\n").encode("utf-8")
        self.assertEqual(payload, qd.CONTRACT_PATH.read_bytes())

    def test_build_is_deterministic(self):
        if not MATRIX.is_file():
            self.skipTest("s2 matrix not present in this checkout")
        matrix = qd.load_json(MATRIX)
        sha = hashlib.sha256(MATRIX.read_bytes()).hexdigest()
        first = qd.build_contract(matrix, POLICY, matrix_sha256=sha)
        second = qd.build_contract(matrix, POLICY, matrix_sha256=sha)
        self.assertEqual(qd.canonical(first), qd.canonical(second))

    def test_builder_fails_closed_on_an_untyped_chain(self):
        if not MATRIX.is_file():
            self.skipTest("s2 matrix not present in this checkout")
        matrix = qd.load_json(MATRIX)
        for row in matrix["rows"]:
            if row["kind"] == "etapa":
                parts = row["valor_original"].split(" | ")
                row["valor_original"] = " | ".join(
                    "filtro=evilfilter=x" if part.startswith("filtro=") else part
                    for part in parts)
                break
        with self.assertRaises(qd.DirectiveError) as ctx:
            qd.build_contract(matrix, POLICY, matrix_sha256=None)
        self.assertIn("unparseable", " | ".join(ctx.exception.errors))


if __name__ == "__main__":
    unittest.main(verbosity=2)
