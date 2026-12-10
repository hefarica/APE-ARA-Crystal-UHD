#!/usr/bin/env python3
"""Build or verify the typed quality directive contract from the s2 REA matrix.

Usage:
    python tools/policy/build-quality-directive-contract.py \
        --matrix work/visual-policy/matrix/matrix.json
    python tools/policy/build-quality-directive-contract.py \
        --matrix work/visual-policy/matrix/matrix.json --check

`--check` fails (exit 1) if the committed contract differs from the canonical
rebuild or if policy/schema validation fails. Nothing is deployed and no network
is used; the matrix is read, typed and validated in memory.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "server"))

import quality_directive as qd  # noqa: E402

DEFAULT_MATRIX = (REPO.parents[2] / "work" / "visual-policy" / "matrix" / "matrix.json")


def serialized(contract: dict) -> bytes:
    return (json.dumps(contract, ensure_ascii=False, indent=1, sort_keys=True)
            + "\n").encode("utf-8")


def receipt(contract: dict, path: pathlib.Path, payload: bytes) -> dict:
    counts = contract["counts"]
    return {
        "schema": "ape.s3.s5.build-receipt/1",
        "contract": str(path),
        "contract_sha256": hashlib.sha256(payload).hexdigest(),
        "policy_version": contract["policy"]["policy_version"],
        "policy_sha256": contract["policy"]["sha256"],
        "matrix_sha256": contract["source_matrix"]["sha256"],
        "entries": counts["entries"],
        "fields": counts["fields"],
        "by_class": counts["by_class"],
        "by_state": counts["by_state"],
        "by_homologation": counts["by_homologation"],
        "composites": counts["composites"],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--matrix", default=os.environ.get("APE_REA_MATRIX",
                                                           str(DEFAULT_MATRIX)))
    parser.add_argument("--policy", default=str(qd.POLICY_PATH))
    parser.add_argument("--out", default=str(qd.CONTRACT_PATH))
    parser.add_argument("--check", action="store_true",
                        help="verify the committed contract is the canonical rebuild")
    args = parser.parse_args()

    matrix_path = pathlib.Path(args.matrix)
    if not matrix_path.is_file():
        print(json.dumps({"error": "matrix_not_found", "matrix": str(matrix_path)}))
        return 2
    matrix_sha = hashlib.sha256(matrix_path.read_bytes()).hexdigest()
    policy = qd.load_policy(args.policy)
    matrix = qd.load_json(matrix_path)
    contract = qd.build_contract(matrix, policy, matrix_sha256=matrix_sha)
    payload = serialized(contract)
    out = pathlib.Path(args.out)

    if args.check:
        if not out.is_file():
            print(json.dumps({"error": "contract_missing", "contract": str(out)}))
            return 1
        existing = out.read_bytes()
        if existing != payload:
            print(json.dumps({
                "error": "contract_out_of_date",
                "contract": str(out),
                "expected_sha256": hashlib.sha256(payload).hexdigest(),
                "actual_sha256": hashlib.sha256(existing).hexdigest(),
            }))
            return 1
        qd.load_contract(out, policy)
        print(json.dumps({"status": "in_date",
                          **receipt(contract, out, payload)}, sort_keys=True))
        return 0

    out.write_bytes(payload)
    print(json.dumps({"status": "written",
                      **receipt(contract, out, payload)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
