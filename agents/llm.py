"""Gemini, through the REST API (no extra dependency), with two rules:

  * Every call asks for JSON of a fixed shape and is validated by the caller.
    A reply that does not parse is retried once, then dropped — the agent
    then says "too early to say" or uses its plain-text fallback. The AI only
    ever explains numbers that code has already worked out.
  * No key, a dead key or a quota error must never stop a run. `ask()` returns
    None and the caller carries on without prose.

The model name lives in settings so it can change without a deploy. Cost and
tokens are recorded per run on mk_agent_runs by events.py.
"""
import json
import os
import re
import time
from typing import Any, Dict, Optional, Tuple

import requests
from loguru import logger

_API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

# Rough list prices (USD per 1M tokens) so the dashboard can show a cost.
_PRICE = {
    "flash": (0.30, 2.50),
    "lite": (0.10, 0.40),
    "pro": (1.25, 10.0),
}


def _price_for(model: str) -> Tuple[float, float]:
    m = model.lower()
    if "lite" in m:
        return _PRICE["lite"]
    if "pro" in m:
        return _PRICE["pro"]
    return _PRICE["flash"]


def api_key() -> str:
    return os.getenv("MK_GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY") or ""


def available() -> bool:
    return bool(api_key())


class LLMResult(dict):
    """The parsed JSON plus usage: result['_usage'] = {model, tokens_in, tokens_out, cost}."""


def ask(prompt: str, *, model: str, system: str = "", temperature: float = 0.3,
        max_output_tokens: int = 2048, timeout: int = 60) -> Optional[LLMResult]:
    """Ask for a JSON object. Returns the parsed object, or None when the model
    could not be used — never raises."""
    key = api_key()
    if not key:
        return None
    body: Dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_output_tokens,
            "responseMimeType": "application/json",
        },
    }
    if system:
        body["systemInstruction"] = {"parts": [{"text": system}]}

    last_err = ""
    for attempt in range(2):
        try:
            r = requests.post(
                _API.format(model=model),
                headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                json=body,
                timeout=timeout,
            )
        except requests.RequestException as e:
            last_err = f"network: {e}"
            time.sleep(1.5)
            continue
        if r.status_code == 429:
            last_err = "quota"
            time.sleep(4)
            continue
        if r.status_code != 200:
            try:
                last_err = r.json().get("error", {}).get("message", r.text[:200])
            except Exception:
                last_err = r.text[:200]
            # a dead key or a wrong model will not fix itself on retry
            break
        try:
            data = r.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            usage = data.get("usageMetadata", {})
        except Exception as e:
            last_err = f"bad response: {e}"
            continue
        parsed = _parse_json(text)
        if parsed is None:
            last_err = "reply was not valid JSON"
            continue
        pin, pout = _price_for(model)
        tin = int(usage.get("promptTokenCount", 0) or 0)
        tout = int(usage.get("candidatesTokenCount", 0) or 0)
        res = LLMResult(parsed)
        res["_usage"] = {"model": model, "tokens_in": tin, "tokens_out": tout,
                         "cost": round((tin * pin + tout * pout) / 1_000_000, 6)}
        return res
    logger.warning(f"[Agents LLM] unavailable ({model}): {last_err}")
    return None


def _parse_json(text: str) -> Optional[Dict[str, Any]]:
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S)
    try:
        v = json.loads(text)
        return v if isinstance(v, dict) else {"items": v}
    except Exception:
        m = re.search(r"\{.*\}", text, flags=re.S)
        if m:
            try:
                v = json.loads(m.group(0))
                return v if isinstance(v, dict) else None
            except Exception:
                return None
    return None


def status() -> Dict[str, Any]:
    """For the dashboard: is there a key, and does the model answer?"""
    if not api_key():
        return {"ok": False, "reason": "no key (set MK_GEMINI_API_KEY or GEMINI_API_KEY)"}
    model = os.getenv("MK_LLM_MODEL", os.getenv("GEMINI_MODEL", "gemini-2.5-flash"))
    res = ask('Return {"ok": true}', model=model, max_output_tokens=20, timeout=20)
    if res is None:
        return {"ok": False, "reason": "key or model not working", "model": model}
    return {"ok": True, "model": model}
