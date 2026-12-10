#!/usr/bin/env python3
"""APE Quality Brain service — observes, decides and writes state.

Read-only over the APE modules (OTT session state, master, LAB). It writes only
its own state file and token ledger; it never edits, repairs or restarts a
module. The decision comes from the deterministic core; the LLM can only triage
an unclassified event under a hard budget (disabled unless configured).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

try:
    import grp
except ImportError:  # Windows: state files are written without a group change
    grp = None

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import quality_brain as qb  # noqa: E402
import brain_advice as advice_pub  # noqa: E402
import platform_facts as pf  # noqa: E402

try:
    import channel_master as cm  # noqa: E402
except Exception:  # pragma: no cover - the service still reports facts without slots
    cm = None

try:
    import quality_llm  # noqa: E402
except Exception:  # pragma: no cover - LLM stays disabled if the adapter is absent
    quality_llm = None

DEFAULT_OTT = "/var/lib/ape-ott-api/ott-session-state.json"
DEFAULT_MASTER = str(HERE / "APE-Fusion-Premium-OTT-API.json")
DEFAULT_LAB = str(HERE / "LAB-Maestro-v9.4.2.json")
DEFAULT_OUT = "/var/lib/ape-ott-api/brain-state.json"
DEFAULT_BUDGET = "/var/lib/ape-quality-brain/budget.json"
DEFAULT_ADVICE_DIR = "/var/lib/ape-ott-api/brain-advice"
DEFAULT_ADVICE_TTL_S = advice_pub.DEFAULT_TTL_S


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def buffer_floor_ms(master, profile_id):
    """Buffer floor from the APE master for the profile; None when not declared."""
    try:
        settings = ((master.get("profiles") or {}).get(profile_id) or {}).get("settings") or {}
        player = settings.get("playerBuffer")
        if type(player) is int and player > 0:
            return player
        seconds = settings.get("bufferSeconds")
        if isinstance(seconds, (int, float)) and seconds > 0:
            return int(seconds * 1000)
    except (AttributeError, TypeError):
        return None
    return None


def profile_for(title):
    if cm is None or not title:
        return "P3"
    try:
        channel = cm.Channel("slot", "master", 0, str(title)[:160], "")
        return cm.resolve_profile(channel)["profile"]
    except Exception:
        return "P3"


_CREDENTIAL = re.compile(
    r"(token|secret|password|authorization|cookie|bearer)\s*[:=]\s*[^\s,;]+", re.I)


def media_error(value):
    """The player's error text as a bounded, URL- and credential-free fact (t6).

    The ingest already redacts it; the brain does not trust its inputs and redacts
    again, so no provider URL or secret can reach a fact digest or an LLM prompt.
    """
    if not isinstance(value, str) or not value:
        return None
    text = qb.sanitize(value)
    text = _CREDENTIAL.sub(lambda match: match.group(1) + "=[redacted]", text)
    return text or None


def facts_from(state, master, platform=None):
    """Map the OTT session state to bounded brain facts. No URLs, no secrets.

    `platform` is the read-only platform observation (`platform_facts.platform_facts`).
    It is clock-free on purpose: the same files must produce the same facts digest so
    the LLM cooldown and the device advice dedupe keep working.
    """
    state = state if isinstance(state, dict) else {}
    publication = state.get("publication") or {}
    metadata = publication.get("metadata") or {}
    title = metadata.get("title") or metadata.get("display_title") or state.get("unresolved_title")
    playback = str(state.get("playback") or "UNKNOWN")
    profile_id = profile_for(title)
    facts = {
        "schema": qb.SCHEMA_FACTS,
        "device_id": str(state.get("last_device") or ""),
        "playback": playback,
        "publication": {
            "state": str(publication.get("state_name") or publication.get("state") or "UNKNOWN"),
            "buffer_ms": publication.get("buffer_ms")
            if type(publication.get("buffer_ms")) is int else None,
            "measurement_fresh": publication.get("measurement_fresh") is True,
            # t41/B4: the server ages the measurement with its own clock; a state
            # that stops being republished becomes stale and the brain observes.
            "updated_at_unix": state.get("updated_at_unix")
            if type(state.get("updated_at_unix")) is int else None,
            "age_ms": publication.get("publication_age_ms")
            if type(publication.get("publication_age_ms")) is int else None,
        },
        "session": {
            "package": str(publication.get("package") or ""),
            "state": str(publication.get("state_name") or ""),
            # The 700 producer publishes the MediaSession error text; a 699 state
            # file has no such key and the fact stays None (nothing is invented).
            "error": media_error(publication.get("error")),
        },
        # t41/B3: sin medicion no hay hecho, no un hecho falso. `probe` queda vacio
        # (explicitamente sin medir) y `player` solo existe si el device lo reporta;
        # el cerebro marca N/D las decisiones que dependen de ellos.
        "probe": {},
        "profile": {"id": profile_id},
        "buffer_floor_ms": buffer_floor_ms(master, profile_id),
    }
    if isinstance(platform, dict):
        facts["platform"] = platform
    return facts


def write_state(path, doc):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1, sort_keys=True), encoding="utf-8")
    if grp is not None:
        try:
            os.chown(tmp, 0, grp.getgrnam("ape-ott-api").gr_gid)
        except (KeyError, OSError):
            pass
    os.chmod(tmp, 0o640)
    tmp.replace(path)


def publish_advice(args, facts, advice, now: int) -> dict:
    """Publish the device-scoped advice. Never raises: the loop must keep observing.

    t41/B9: scope is the LAST device that reported (`state.last_device`). With
    several devices the others keep their previous file until its TTL expires:
    the state declares `advice_scope: LAST_DEVICE_ONLY` so the limit is explicit
    instead of implied by the contract.
    """
    directory = getattr(args, "advice_dir", DEFAULT_ADVICE_DIR)
    ttl = getattr(args, "advice_ttl", DEFAULT_ADVICE_TTL_S)
    device = facts.get("device_id") if isinstance(facts, dict) else None
    if not directory:
        return {"state": "DISABLED", "reason": "NO_ADVICE_DIR"}
    if not isinstance(device, str) or not advice_pub.DEVICE.fullmatch(device):
        return {"state": "DISABLED", "reason": "NO_DEVICE"}
    try:
        doc = advice_pub.publish(directory, device, advice, now=now, ttl_s=ttl)
    except (OSError, ValueError, TypeError) as exc:
        # Fail closed: no file means the API answers N/D, never a partial directive.
        return {"state": "ERROR", "error": type(exc).__name__}
    return {"state": "PUBLISHED", "device_id": device, "digest": doc["digest"],
            "advice_digest": doc["advice_digest"], "ttl_s": doc["ttl_s"],
            "seen": doc["dedupe"]["seen"], "repeat": doc["dedupe"]["repeat"],
            "dir": str(directory)}


def tick(args, ticks: int) -> dict:
    state = read_json(args.ott_state, {})
    master = read_json(args.master, {})
    lab = read_json(args.lab, {})
    platform = pf.from_args(args)
    now = int(time.time())
    facts = facts_from(state, master, platform=platform)
    advice = qb.advise(facts, now=now)
    # t41/B3: matriz de alcanzabilidad publicada en el estado (no en el advice:
    # el contrato del consumidor no cambia).
    reach = qb.reachability(facts, now=now)
    budget = qb.Budget(args.budget)
    prompt = qb.build_llm_prompt(facts, advice, lab)
    governed = qb.govern(advice, budget, tokens=qb.estimate_tokens(prompt))
    llm_enabled = bool(quality_llm is not None and quality_llm.enabled())
    llm_info = {"enabled": llm_enabled, "used": False,
                "error": "NOT_TRIAGE" if llm_enabled else "DISABLED"}
    if llm_enabled and governed.get("decision") == "TRIAGE" and governed.get("llm_allowed"):
        result = quality_llm.triage(facts, governed, budget)
        if result.get("used"):
            governed = dict(governed)
            governed["decision"] = result["decision"]
            governed["settings"] = result["settings"]
            governed["llm_reason_text"] = result.get("reason", "")
            governed["llm_severity"] = result.get("severity", "low")
            llm_info = {"enabled": True, "used": True,
                        "tokens": result.get("tokens")}
        else:
            llm_info = {"enabled": True, "used": False,
                        "error": result.get("error")}
    # The only output surface: one app-level, device-scoped advice file per tick.
    # policy_deltas and every system/PQ setting stay untouched (phase 1).
    publication = publish_advice(args, facts, governed, now)
    # Clock-derived view (devstate age, reconciliation age, valid deltas). It lives
    # next to the facts, never inside them: facts stay digest-stable.
    try:
        platform_view = pf.derive_view(platform, now=now,
                                       device_id=facts.get("device_id"),
                                       device_name=getattr(args, "device_name", None))
    except Exception:  # noqa: BLE001 - observing must never break the loop
        platform_view = {"schema": pf.SCHEMA_PLATFORM_VIEW, "as_of_unix": now,
                         "status": pf.ND, "reason": "VIEW_ERROR"}
    doc = {
        "schema": "ape.brain.state/1",
        "at_unix": now,
        "facts": facts,
        "advice": governed,
        "reachability": reach,
        "advice_scope": "LAST_DEVICE_ONLY",
        "budget": budget.view(),
        "llm": llm_info,
        "publication": publication,
        "platform": platform_view,
        "service": {"pid": os.getpid(), "interval_s": args.interval,
                    "llm_enabled": llm_enabled, "ticks": ticks,
                    "state_source": str(args.ott_state),
                    "advice_dir": str(getattr(args, "advice_dir", DEFAULT_ADVICE_DIR)),
                    "advice_ttl_s": int(getattr(args, "advice_ttl", DEFAULT_ADVICE_TTL_S)),
                    "vpp_write_implemented": advice_pub.VPP_WRITE_IMPLEMENTED},
    }
    write_state(args.out, doc)
    return doc


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--ott-state", default=DEFAULT_OTT)
    parser.add_argument("--master", default=DEFAULT_MASTER)
    parser.add_argument("--lab", default=DEFAULT_LAB)
    parser.add_argument("--out", default=DEFAULT_OUT)
    parser.add_argument("--budget", default=DEFAULT_BUDGET)
    parser.add_argument("--advice-dir", default=DEFAULT_ADVICE_DIR)
    parser.add_argument("--advice-ttl", type=int, default=DEFAULT_ADVICE_TTL_S)
    parser.add_argument("--interval", type=int, default=10)
    parser.add_argument("--once", action="store_true")
    pf.add_arguments(parser)
    args = parser.parse_args()
    if not advice_pub.MIN_TTL_S <= args.advice_ttl <= advice_pub.MAX_TTL_S:
        print(f"advice ttl outside [{advice_pub.MIN_TTL_S},{advice_pub.MAX_TTL_S}]",
              file=sys.stderr, flush=True)
        return 2
    try:
        advice_pub.assert_vpp_disabled()
    except RuntimeError as exc:
        # Phase 2 is documented and not implemented: enabling the flag must fail
        # loudly instead of pretending to write a VPP directive.
        print(f"APE quality brain refused to start: {exc}", file=sys.stderr, flush=True)
        return 2
    ticks = 0
    while True:
        ticks += 1
        try:
            tick(args, ticks)
        except Exception as exc:  # noqa: BLE001 - the service must keep observing
            try:
                write_state(args.out, {"schema": "ape.brain.state/1",
                                       "at_unix": int(time.time()),
                                       "error": type(exc).__name__,
                                       "service": {"ticks": ticks,
                                                   "pid": os.getpid()}})
            except Exception:
                pass
        if args.once:
            return 0
        time.sleep(max(2, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
