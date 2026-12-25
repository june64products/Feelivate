"""Gemini, through the REST API (no extra dependency), with two rules:

  * Every call asks for JSON of a fixed shape and is validated by the caller.
    A reply that does not parse is retried once, then dropped — the agent
    then says "too early to say" or uses its plain-text fallback. The AI only
    ever explains numbers that code has already worked out.
  * No key, a dead key or a quota error must never stop a run. `ask()` returns
    None and the caller carries on without prose.

The model name lives in settings so it can change without a deploy. The
default is "auto": the service asks Google which models the key can use and
picks the newest Flash (or Pro for the weekly plan), so nobody has to know
today's model names. A named model that the key cannot use falls back the same
way. Cost and tokens are recorded per run on mk_agent_runs by events.py.
"""
import json
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

import requests
from loguru import logger

_API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
_LIST = "https://generativelanguage.googleapis.com/v1beta/models"

# Preferred names, newest first. Anything not listed is still found by the
# generic rule below (newest "flash"/"pro" the key can call).
_PREFER = {
    "fast": ["gemini-3.5-flash", "gemini-3.5-flash-lite", "gemini-3-flash", "gemini-3-flash-preview",
             "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-flash-latest", "gemini-2.0-flash"],
    "pro": ["gemini-3.5-pro", "gemini-3-pro", "gemini-3-pro-preview", "gemini-2.5-pro", "gemini-pro-latest"],
}
_AUTO = {"auto": "fast", "auto-fast": "fast", "auto-pro": "pro", "": "fast"}
# Model families that answer with something other than plain text, or special variants.
_SKIP = ("tts", "image", "embedding", "live", "audio", "robotics", "computer-use", "veo", "imagen", "aqa", "exp",
         "banana", "nano", "customtools")
# Errors that mean the key itself is the problem (switching models cannot help).
_KEY_ERR = ("api key", "api_key", "leaked", "unregistered callers")

_lock = threading.Lock()
_models: Dict[str, Any] = {"at": 0.0, "names": None}   # cached list, refreshed hourly
_bad: set = set()                                       # names Google refused for this key
_cool: Dict[str, float] = {}                            # name -> time until which it is over quota
_told: set = set()                                      # fallbacks already logged once
_last_error = ""                                        # why the last call gave up (dashboard)


def _usable(name: str) -> bool:
    return name not in _bad and _cool.get(name, 0.0) < time.time()


def _is_auto(model: str) -> bool:
    return (model or "").strip().lower() in _AUTO


def list_models(force: bool = False) -> Optional[List[str]]:
    """Names the key may call generateContent on; None when the list cannot be fetched."""
    key = api_key()
    if not key:
        return None
    with _lock:
        if not force and _models["names"] is not None and time.time() - _models["at"] < 3600:
            return list(_models["names"])
    names: List[str] = []
    token = None
    try:
        for _ in range(5):
            params = {"pageSize": 200}
            if token:
                params["pageToken"] = token
            r = requests.get(_LIST, params=params, headers={"x-goog-api-key": key}, timeout=15)
            if r.status_code != 200:
                return None
            data = r.json()
            for m in data.get("models", []):
                if "generateContent" in (m.get("supportedGenerationMethods") or []):
                    names.append(str(m.get("name", "")).replace("models/", ""))
            token = data.get("nextPageToken")
            if not token:
                break
    except Exception as e:
        logger.warning(f"[Agents LLM] model list unavailable: {e}")
        return None
    with _lock:
        _models["names"], _models["at"] = names, time.time()
    return list(names)


def _version(name: str) -> Tuple[float, int]:
    """Sort key: version number, then stable before preview/lite."""
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", name)
    v = float(m.group(1)) if m else 0.0
    penalty = 0 if ("preview" not in name and "lite" not in name) else (1 if "lite" in name else 2)
    return (v, -penalty)


def resolve(model: str, kind: Optional[str] = None) -> str:
    """The model to call for a configured name: itself when the key can use it,
    otherwise the best alternative of the same kind. Never raises."""
    model = (model or "").strip()
    if kind is None:
        kind = _AUTO.get(model.lower()) or ("pro" if "pro" in model.lower() else "fast")
    names = list_models()
    if names is None:                       # offline / no key: trust the name
        return _PREFER[kind][0] if _is_auto(model) else model
    usable = [n for n in names if _usable(n)]
    if model in usable and not _is_auto(model):
        return model
    pref = next((p for p in _PREFER[kind] if p in usable), None)
    word = "pro" if kind == "pro" else "flash"
    cands = sorted([n for n in usable if word in n and not any(s in n for s in _SKIP)], key=_version, reverse=True)
    newest = cands[0] if cands else None
    # a newer family we have not listed by name still wins over an older listed one
    if pref and newest and _version(newest)[0] > _version(pref)[0]:
        return newest
    if pref:
        return pref
    if newest:
        return newest
    if kind == "pro":                       # no Pro the key can use right now: the newest Flash
        return resolve(model, kind="fast")
    return model if not _is_auto(model) else _PREFER[kind][0]


def current_model(model: str = "auto-pro") -> str:
    """For the dashboard: the model a run would use right now."""
    return resolve(model)


def _kind_of(model: str) -> str:
    m = (model or "").lower()
    return _AUTO.get(m) or ("pro" if "pro" in m else "fast")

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

    global _last_error
    wanted = model
    kind = _kind_of(wanted)
    model = resolve(wanted)
    if model != wanted and wanted not in _told:
        _told.add(wanted)
        logger.info(f"[Agents LLM] using {model} for '{wanted}'")

    # Walk down the ladder: the chosen model, then the next best of its kind,
    # then (for Pro) the newest Flash — at most four models per call.
    tried: List[str] = []
    last_err = ""
    while model and model not in tried and len(tried) < 4:
        tried.append(model)
        got, last_err, why = _call(key, model, body, timeout)
        if got is not None:
            parsed, usage = got
            pin, pout = _price_for(model)
            tin = int(usage.get("promptTokenCount", 0) or 0)
            tout = int(usage.get("candidatesTokenCount", 0) or 0)
            res = LLMResult(parsed)
            res["_usage"] = {"model": model, "tokens_in": tin, "tokens_out": tout,
                             "cost": round((tin * pin + tout * pout) / 1_000_000, 6)}
            return res
        if why == "key":                     # a dead key: nothing to switch to
            break
        if why == "quota":                   # rest this model for 15 minutes
            _cool[model] = time.time() + 900
            logger.warning(f"[Agents LLM] {model} over quota; resting it 15 min")
        elif why == "refused":               # this key cannot use it: remember that
            _bad.add(model)
            logger.warning(f"[Agents LLM] {model} refused ({last_err[:90]})")
        else:                                # network / broken replies: not the model's fault
            break
        nxt = resolve(wanted)
        if nxt in tried and kind == "pro":
            nxt = resolve(wanted, kind="fast")
        if nxt in tried:
            break
        logger.info(f"[Agents LLM] switching to {nxt}")
        model = nxt
    _last_error = f"{model}: {last_err}"[:160]
    logger.warning(f"[Agents LLM] unavailable ({' → '.join(tried)}): {last_err}")
    return None


def _call(key: str, model: str, body: Dict[str, Any], timeout: int):
    """One model, up to three tries. Returns ((parsed, usage) | None, error, why)
    with why in ok / quota / refused / key / network."""
    err = ""
    for _ in range(3):
        try:
            r = requests.post(_API.format(model=model), json=body, timeout=timeout,
                              headers={"x-goog-api-key": key, "Content-Type": "application/json"})
        except requests.RequestException as e:
            err = f"network: {e}"
            time.sleep(1.5)
            continue
        if r.status_code == 429:
            err = "quota"
            time.sleep(4)
            continue
        if r.status_code >= 500:
            err = f"google {r.status_code}"
            time.sleep(2)
            continue
        if r.status_code != 200:
            try:
                err = r.json().get("error", {}).get("message", r.text[:200])
            except Exception:
                err = r.text[:200]
            low = err.lower()
            if any(k in low for k in _KEY_ERR):
                return None, err, "key"
            return None, err, "refused"
        try:
            data = r.json()
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            usage = data.get("usageMetadata", {})
        except Exception as e:
            err = f"bad response: {e}"
            continue
        parsed = _parse_json(text)
        if parsed is None:
            err = "reply was not valid JSON"
            continue
        return (parsed, usage), "", "ok"
    return None, err, ("quota" if err == "quota" else "network")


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


def status(model: str = "auto", model_pro: str = "auto-pro") -> Dict[str, Any]:
    """For the dashboard: is there a key, which models it can use, and does the
    chosen one answer?"""
    if not api_key():
        return {"ok": False, "reason": "no key (set MK_GEMINI_API_KEY or GEMINI_API_KEY)"}
    names = list_models(force=True)
    if names is None:
        return {"ok": False, "reason": "Google did not accept the key (leaked, disabled or wrong)", "model": model}
    text = [n for n in names if not any(s in n for s in _SKIP)]
    out = {
        "configured": {"fast": model, "pro": model_pro},
        "available": {
            "fast": sorted([n for n in text if "flash" in n], key=_version, reverse=True)[:8],
            "pro": sorted([n for n in text if "pro" in n and "flash" not in n], key=_version, reverse=True)[:5],
        },
    }
    res = ask('Return {"ok": true}', model=model, max_output_tokens=20, timeout=20)
    used = (res or {}).get("_usage", {}).get("model") if res else None
    if res is None:
        out.update({"ok": False, "reason": f"no model answered — {_last_error}"[:200], "model": resolve(model)})
        return out
    out.update({"ok": True, "model": used or resolve(model), "model_pro": resolve(model_pro)})
    return out
