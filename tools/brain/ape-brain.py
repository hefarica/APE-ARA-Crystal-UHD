#!/usr/bin/env python3
"""APE Quality Brain CLI — deterministic advice from bounded facts.

Reads a facts file or the live OTT session state, prints the Advice JSON. Never
writes to a module; `--out` only writes the advice document.
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "server"))

import quality_brain as qb  # noqa: E402
import quality_brain_service as svc  # noqa: E402
import platform_facts as pf  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--facts")
    parser.add_argument("--ott-state", default=svc.DEFAULT_OTT)
    parser.add_argument("--master", default=svc.DEFAULT_MASTER)
    parser.add_argument("--profile")
    parser.add_argument("--buffer-floor-ms", type=int)
    parser.add_argument("--attempt", type=int, default=0)
    parser.add_argument("--out")
    parser.add_argument("--platform-view", action="store_true",
                        help="also print the clock-derived platform view to stderr")
    pf.add_arguments(parser)
    args = parser.parse_args()
    if args.facts:
        facts = json.loads(Path(args.facts).read_text(encoding="utf-8"))
    else:
        facts = svc.facts_from(svc.read_json(args.ott_state, {}),
                               svc.read_json(args.master, {}),
                               platform=pf.from_args(args))
    if args.profile:
        facts["profile"] = {"id": args.profile}
    if args.buffer_floor_ms is not None:
        facts["buffer_floor_ms"] = args.buffer_floor_ms
    facts["attempt"] = args.attempt
    if args.platform_view and isinstance(facts.get("platform"), dict):
        print(json.dumps(pf.derive_view(facts["platform"], now=int(time.time())),
                         indent=1, sort_keys=True), file=sys.stderr)
    advice = qb.advise(facts)
    text = json.dumps(advice, indent=1, sort_keys=True)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
