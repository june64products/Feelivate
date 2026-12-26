"""Claude (Anthropic SDK), with two rules:

  * Every call asks for JSON of a fixed shape and is validated by the caller.
    A reply that does not parse is retried once, then dropped — the agent
    then says "too early to say" or uses its plain-text fallback. The AI only
    ever explains numbers that code has already worked out.
  * No key, a dead key, a rate limit or a refusal must never stop a run.
    `ask()` returns None and the caller carries on without prose.

The model name lives in settings (`llm_model`, default Claude Opus 5) so it
can change without a deploy. Cost and tokens are recorded per run on
mk_agent_runs by events.py. The key is MK_ANTHROPIC_API_KEY (or the plain
ANTHROPIC_API_KEY); it never appears in prompts, the DB or logs.
"""
import json
import os
import re
import threading
import time
from typing import Any, Dict, List, Optional, Tuple

from loguru import logger

try:
    import anthropic
except Exception:  # the SDK is in requirements; without it the agents run without prose
    anthropic = None  # type: ignore

DEFAULT_MODEL = "claude-opus-5"

# List prices (USD per 1M tokens): (input, output). Cache reads cost 10% of
# input, cache writes 125%. Unknown ids are priced like Opus.
_PRICE = [
    ("fable", (10.0, 50.0)),
    ("mythos", (10.0, 50.0)),
    ("opus", (5.0, 25.0)),
    ("sonnet-5", (2.0, 10.0)),
    ("sonnet", (3.0, 15.0)),
    ("haiku", (1.0, 5.0)),
]

# With the refusal fallback the API re-runs a declined request on a sibling
# model inside the same call. Marketing copy never triggers it; we still ask
# for it, and drop it for good if this org cannot use the beta.
_FALLBACK_BETA = "server-side-fallback-2026-07-01"

_lock = threading.Lock()
_client_cache: Dict[str, Any] = {}
_models: Dict[str, Any] = {"at": 0.0, "ids": None}   # cached list, refreshed hourly
_no_fallbacks = False                                 # beta refused once → stop sending it
_told: set = set()
_last_error = ""                                      # why the last call gave up (dashboard)


def _price_for(model: str) -> Tuple[float, float]:
    m = (model or "").lower()
    for key, price in _PRICE:
        if key in m:
            return price
    return _PRICE[2][1]


def api_key() -> str:
    return os.getenv("MK_ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_API_KEY") or ""


def available() -> bool:
    return bool(api_key()) and anthropic is not None


def _client(timeout: float = 120.0):
    """One SDK client per key (the SDK keeps its own connection pool)."""
    key = api_key()
    if not key or anthropic is None:
        return None
    with _lock:
        c = _client_cache.get(key)
        if c is None:
            c = anthropic.Anthropic(api_key=key, max_retries=2, timeout=timeout)
            _client_cache.clear()
            _client_cache[key] = c
        return c


class LLMResult(dict):
    """The parsed JSON plus usage: result['_usage'] = {model, tokens_in, tokens_out, cost}."""


def list_models(force: bool = False) -> Optional[List[str]]:
    """Model ids this key can call; None when the list cannot be fetched."""
    c = _client(timeout=20.0)
    if c is None:
        return None
    with _lock:
        if not force and _models["ids"] is not None and time.time() - _models["at"] < 3600:
            return list(_models["ids"])
    try:
        ids = [m.id for m in c.models.list()]
    except Exception as e:
        logger.warning(f"[Agents LLM] model list unavailable: {_short(e)}")
        return None
    with _lock:
        _models["ids"], _models["at"] = ids, time.time()
    return list(ids)


def resolve(model: str) -> str:
    """The model to call for a configured name ("" / "auto" → the default)."""
    m = (model or "").strip()
    return DEFAULT_MODEL if not m or m.lower().startswith("auto") else m


def current_model(model: str = DEFAULT_MODEL) -> str:
    return resolve(model)


def _short(e: Exception) -> str:
    msg = getattr(e, "message", None) or str(e)
    return re.sub(r"sk-ant-[A-Za-z0-9_\-]+", "sk-ant-…", str(msg))[:200]


def ask(prompt: str, *, model: str, system: str = "", temperature: float = 0.3,
        max_output_tokens: int = 2048, timeout: int = 120, images: Optional[List[bytes]] = None) -> Optional[LLMResult]:
    """Ask for a JSON object. Returns the parsed object, or None when the model
    could not be used — never raises. `temperature` is accepted for the callers'
    sake and ignored: current Claude models decide that themselves. `images` are
    JPEG bytes shown to the model before the prompt (cover-frame choice)."""
    global _last_error, _no_fallbacks
    c = _client(timeout=float(timeout))
    if c is None:
        return None
    wanted = model
    model = resolve(wanted)
    if model != wanted and wanted not in _told:
        _told.add(wanted)
        logger.info(f"[Agents LLM] using {model} for '{wanted}'")

    sys_text = (system + "\n\n" if system else "") + \
        "Reply with a single JSON object and nothing else — no prose, no code fence."
    # thinking is on by default and counts toward max_tokens: leave room for it
    max_tokens = max(8192, int(max_output_tokens) * 4)
    content: Any = prompt
    if images:
        import base64
        content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                  "data": base64.standard_b64encode(b).decode("ascii")}} for b in images]
        content.append({"type": "text", "text": prompt})

    last_err = ""
    for attempt in range(3):
        kwargs: Dict[str, Any] = dict(model=model, max_tokens=max_tokens, system=sys_text,
                                      messages=[{"role": "user", "content": content}])
        if not _no_fallbacks:
            kwargs["extra_headers"] = {"anthropic-beta": _FALLBACK_BETA}
            kwargs["extra_body"] = {"fallbacks": "default"}
        try:
            r = c.messages.create(**kwargs)
        except anthropic.AuthenticationError as e:
            last_err = f"key rejected: {_short(e)}"
            break
        except anthropic.PermissionDeniedError as e:
            last_err = f"key not allowed: {_short(e)}"
            break
        except anthropic.NotFoundError as e:
            last_err = f"model not found: {_short(e)}"
            if model != DEFAULT_MODEL:
                logger.warning(f"[Agents LLM] {model} not found; using {DEFAULT_MODEL}")
                model = DEFAULT_MODEL
                continue
            break
        except anthropic.BadRequestError as e:
            msg = _short(e)
            if not _no_fallbacks and ("fallback" in msg.lower() or "beta" in msg.lower()):
                _no_fallbacks = True
                logger.info("[Agents LLM] refusal fallback not available for this org; continuing without it")
                continue
            last_err = f"bad request: {msg}"
            break
        except anthropic.RateLimitError as e:
            last_err = f"rate limited: {_short(e)}"
            time.sleep(6)
            continue
        except anthropic.APIStatusError as e:
            last_err = f"api {getattr(e, 'status_code', '?')}: {_short(e)}"
            if getattr(e, "status_code", 500) >= 500:
                time.sleep(3)
                continue
            break
        except anthropic.APIConnectionError as e:
            last_err = f"network: {_short(e)}"
            time.sleep(2)
            continue
        except Exception as e:
            last_err = f"unexpected: {_short(e)}"
            break

        if getattr(r, "stop_reason", "") == "refusal":
            det = getattr(r, "stop_details", None)
            last_err = f"refused ({getattr(det, 'category', None) or 'policy'})"
            break
        text = "".join(getattr(b, "text", "") for b in (r.content or []) if getattr(b, "type", "") == "text")
        parsed = _parse_json(text)
        if parsed is None:
            last_err = "reply was not valid JSON" + (" (cut off)" if getattr(r, "stop_reason", "") == "max_tokens" else "")
            continue
        u = getattr(r, "usage", None)
        tin = int(getattr(u, "input_tokens", 0) or 0)
        tout = int(getattr(u, "output_tokens", 0) or 0)
        cr = int(getattr(u, "cache_read_input_tokens", 0) or 0)
        cw = int(getattr(u, "cache_creation_input_tokens", 0) or 0)
        pin, pout = _price_for(getattr(r, "model", model) or model)
        cost = (tin * pin + cr * pin * 0.1 + cw * pin * 1.25 + tout * pout) / 1_000_000
        res = LLMResult(parsed)
        res["_usage"] = {"model": getattr(r, "model", model) or model, "tokens_in": tin + cr + cw,
                         "tokens_out": tout, "cost": round(cost, 6)}
        return res

    _last_error = f"{model}: {last_err}"[:200]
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


def status(model: str = DEFAULT_MODEL, model_pro: str = DEFAULT_MODEL) -> Dict[str, Any]:
    """For the dashboard: is there a key, which models it can use, and does the
    chosen one answer?"""
    if anthropic is None:
        return {"ok": False, "reason": "the anthropic package is not installed"}
    if not api_key():
        return {"ok": False, "reason": "no key (set MK_ANTHROPIC_API_KEY or ANTHROPIC_API_KEY)"}
    ids = list_models(force=True)
    out: Dict[str, Any] = {
        "configured": {"fast": resolve(model), "pro": resolve(model_pro)},
        "available": {"models": [i for i in (ids or []) if i.startswith("claude")][:12]},
    }
    if ids is None:
        out.update({"ok": False, "reason": f"Anthropic did not accept the key — {_last_error or 'see server log'}"[:200],
                    "model": resolve(model)})
        return out
    res = ask('Return {"ok": true}', model=model, max_output_tokens=20, timeout=60)
    if res is None:
        out.update({"ok": False, "reason": f"no answer — {_last_error}"[:200], "model": resolve(model)})
        return out
    out.update({"ok": True, "model": res["_usage"]["model"], "model_pro": resolve(model_pro),
                "refusal_fallback": not _no_fallbacks})
    return out
