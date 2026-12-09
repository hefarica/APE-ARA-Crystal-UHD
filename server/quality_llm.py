#!/usr/bin/env python3
"""APE Quality Brain — governed LLM triage.

Only called for an unclassified TRIAGE advice, only inside the token budget,
and only allow-listed settings may survive. The deterministic core keeps the
decision power: the model can never change a channel, a module or a URL.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

import quality_brain as qb

DEFAULT_ENDPOINT = "https://api.deepseek.com/chat/completions"
DEFAULT_MODEL = "deepseek-chat"
DEFAULT_KEY_FILE = "/opt/ape-jit/llm-key.json"
MAX_RESPONSE = 8192

SYSTEM = ("You are the APE quality triage. Reply only one JSON object: "
          '{"settings": {...}, "reason": "...", "severity": "low|high"}. '
          "Never propose a setting outside the allowlist, never touch modules, "
          "never change channels. If unsure, return empty settings.")


class LLMError(Exception):
    """Typed LLM failure; the deterministic advice stays in force."""


def load_key(path=None):
    candidate = Path(path or os.environ.get("APE_BRAIN_LLM_KEY_FILE", DEFAULT_KEY_FILE))
    try:
        doc = json.loads(candidate.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    key = doc.get("key") if isinstance(doc, dict) else None
    return key if isinstance(key, str) and len(key) >= 20 else None


def enabled() -> bool:
    return os.environ.get("APE_BRAIN_LLM", "0") == "1"


def request_body(prompt: str, model: str) -> dict:
    return {"model": model, "temperature": 0, "max_tokens": 600,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": prompt}]}


def call(prompt: str, *, key=None, endpoint=None, model=None, opener=None,
         timeout: float = 25.0) -> dict:
    key = key or load_key()
    if not key:
        raise LLMError("no key")
    endpoint = endpoint or os.environ.get("LLM_ENDPOINT", DEFAULT_ENDPOINT)
    model = model or os.environ.get("LLM_MODEL", DEFAULT_MODEL)
    opener = opener or urllib.request.urlopen
    request = urllib.request.Request(
        endpoint, data=json.dumps(request_body(prompt, model)).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    try:
        with opener(request, timeout=timeout) as response:
            body = response.read(MAX_RESPONSE + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LLMError(type(exc).__name__) from exc
    if len(body) > MAX_RESPONSE:
        raise LLMError("response too large")
    try:
        doc = json.loads(body)
        content = doc["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LLMError("shape") from exc
    match = re.search(r"\{.*\}", content or "", re.S)
    if not match:
        raise LLMError("json")
    try:
        return json.loads(match.group(0))
    except ValueError as exc:
        raise LLMError("json") from exc


def validate_proposal(proposal: dict) -> dict:
    if not isinstance(proposal, dict):
        raise LLMError("proposal")
    settings = qb.validate_settings(proposal.get("settings") or {})
    reason = str(proposal.get("reason") or "")[:160]
    severity = proposal.get("severity") if proposal.get("severity") in ("low", "high") else "low"
    return {"settings": settings, "reason": reason, "severity": severity}


def triage(facts: dict, advice_doc: dict, budget: qb.Budget, *, opener=None) -> dict:
    """Consult the model for one TRIAGE event inside the budget; else deterministic."""
    if advice_doc.get("decision") != "TRIAGE":
        return {"used": False, "error": "NOT_TRIAGE"}
    prompt = qb.build_llm_prompt(facts, advice_doc)
    tokens = qb.estimate_tokens(prompt)
    allowed, why = budget.allow(advice_doc.get("facts_digest", ""), tokens)
    if not allowed:
        return {"used": False, "error": why}
    try:
        proposal = validate_proposal(call(prompt, opener=opener))
    except (LLMError, qb.BrainError) as exc:
        return {"used": False, "error": str(exc)[:48]}
    budget.spend(advice_doc.get("facts_digest", ""), tokens)
    return {"used": True, "decision": "HOLD_NATIVE",
            "settings": proposal["settings"], "reason": proposal["reason"],
            "severity": proposal["severity"], "tokens": tokens}
