#!/usr/bin/env python3
"""Decide one quality directive deterministically over the s5 policy/contract.

Usage:
    python tools/policy/decide-quality-directive.py --input request.json
    python tools/policy/decide-quality-directive.py --input request.json --out decision.json
    python tools/policy/decide-quality-directive.py --input request.json --no-schema-check

The tool is read-only: it loads the versioned policy/contract, validates the
typed input against `Quality-Decision-Input.v1.schema.json`, evaluates the
deterministic decision and validates the output against
`Quality-Decision-Output.v1.schema.json`. Nothing is deployed, written to a
device or sent over the network.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "server"))

import quality_decision as qdec  # noqa: E402
import quality_directive as qd  # noqa: E402

INPUT_SCHEMA = REPO / "config" / "Quality-Decision-Input.v1.schema.json"
OUTPUT_SCHEMA = REPO / "config" / "Quality-Decision-Output.v1.schema.json"


def serialized(decision: dict) -> bytes:
    return (json.dumps(decision, ensure_ascii=False, indent=1, sort_keys=True)
            + "\n").encode("utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--out")
    parser.add_argument("--policy", default=str(qd.POLICY_PATH))
    parser.add_argument("--contract", default=str(qd.CONTRACT_PATH))
    parser.add_argument("--no-schema-check", action="store_true")
    parser.add_argument("--pretty", action="store_true",
                        help="pretty-print the decision instead of one JSON line")
    args = parser.parse_args()

    try:
        document = qd.load_json(args.input)
    except qd.DirectiveError as exc:
        print(json.dumps({"error": "invalid_input_json",
                          "errors": exc.errors}, ensure_ascii=False))
        return 2
    if not args.no_schema_check:
        errors = qd.check_schema(document, qd.load_schema(INPUT_SCHEMA))
        if errors:
            print(json.dumps({"error": "input_schema", "errors": errors},
                             ensure_ascii=False))
            return 2
    engine = qdec.load_engine(pathlib.Path(args.policy),
                              pathlib.Path(args.contract))
    decision = engine.decide(document)
    if not args.no_schema_check:
        errors = qd.check_schema(decision, qd.load_schema(OUTPUT_SCHEMA))
        if errors:
            print(json.dumps({"error": "output_schema", "errors": errors},
                             ensure_ascii=False))
            return 3
    payload = serialized(decision)
    if args.out:
        path = pathlib.Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
    if args.pretty:
        print(payload.decode("utf-8"))
    else:
        print(json.dumps({
            "schema": "ape.s3.s8.decision-receipt/1",
            "decision": decision["decision"],
            "reason_codes": decision["reason_codes"],
            "config_delivery_to_aure": decision["claims"]["config_delivery_to_aure"],
            "ott_application": decision["claims"]["ott_application"],
            "http_status": decision["http"]["status"],
            "digest": decision["digest"],
            "out": args.out,
        }, ensure_ascii=False, sort_keys=True))
    return 0 if decision["decision"] == "ALLOW" else 1


if __name__ == "__main__":
    raise SystemExit(main())
