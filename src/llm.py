"""Thin, defensive wrapper around the Groq chat API.

Everything upstream asks for JSON and gets a dict back. Failures never raise
into request handlers -- they return a fallback so an interview can continue.
"""
import json
import logging
import re
import time
from typing import Any, Dict, List, Optional

from groq import Groq

from . import config

log = logging.getLogger("careerpilot.llm")

_client: Optional[Groq] = None


class LLMUnavailable(RuntimeError):
    """Raised when no API key is configured and a call is attempted."""


def get_client() -> Groq:
    global _client
    if _client is None:
        if not is_configured():
            raise LLMUnavailable(
                "CAREERPILOT_GROQ_KEY is not set to a real key. "
                "Copy .env.example to .env and add your key from https://console.groq.com/keys"
            )
        _client = Groq(api_key=config.GROQ_API_KEY.strip())
    return _client


# The value shipped in .env.example -- present but useless.
PLACEHOLDER_KEYS = {"", "your_groq_api_key_here", "your_secured_api_key", "changeme"}


def is_configured() -> bool:
    """True only for a key that could plausibly work.

    A non-empty check is not enough: copying .env.example leaves the placeholder
    in place, which would otherwise pass the guard and fail later as a 401.
    """
    key = (config.GROQ_API_KEY or "").strip()
    return key.lower() not in PLACEHOLDER_KEYS and len(key) >= 20


def _extract_json(raw: str) -> Dict[str, Any]:
    """Parse a JSON object out of a model response, tolerating stray prose."""
    raw = raw.strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    # Strip markdown fences if the model added them despite json mode.
    fenced = re.search(r"```(?:json)?\s*(.+?)\s*```", raw, re.S)
    if fenced:
        try:
            return json.loads(fenced.group(1))
        except json.JSONDecodeError:
            pass
    # Last resort: the outermost {...} span.
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(raw[start : end + 1])
        except json.JSONDecodeError:
            pass
    raise ValueError(f"Could not parse JSON from model output: {raw[:200]}")


def complete_json(
    prompt: str,
    system: str = "You are a precise assistant. You reply with valid JSON only.",
    model: Optional[str] = None,
    temperature: float = 0.3,
    max_tokens: int = 1200,
    retries: int = 2,
    fallback: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Ask for a JSON object. Returns `fallback` (or {}) if every attempt fails."""
    model = model or config.MAIN_MODEL
    last_error: Optional[Exception] = None
    # Some models intermittently reject their own output in strict JSON mode
    # ("json_validate_failed"). When that happens we drop the constraint and
    # lean on _extract_json instead of losing the call entirely.
    use_json_mode = True

    for attempt in range(retries + 1):
        try:
            kwargs: Dict[str, Any] = {}
            if use_json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            response = get_client().chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=max_tokens,
                temperature=temperature,
                **kwargs,
            )
            return _extract_json(response.choices[0].message.content or "")
        except LLMUnavailable as exc:
            # No key configured. Degrade to the fallback rather than 500-ing a
            # request; callers that truly need the model check is_configured().
            log.error("complete_json: %s", exc)
            return dict(fallback or {})
        except Exception as exc:  # noqa: BLE001 - the whole point is not to leak
            last_error = exc
            if use_json_mode and "json_validate_failed" in str(exc):
                use_json_mode = False
                log.warning("Model rejected strict JSON mode; retrying without it.")
                continue  # immediate retry, this one is not worth backing off for
            log.warning("complete_json attempt %d/%d failed: %s", attempt + 1, retries + 1, exc)
            if attempt < retries:
                time.sleep(0.6 * (attempt + 1))

    log.error("complete_json exhausted retries: %s", last_error)
    return dict(fallback or {})


def complete_text(
    prompt: str,
    system: str = "You are a helpful assistant.",
    model: Optional[str] = None,
    temperature: float = 0.6,
    max_tokens: int = 400,
    fallback: str = "",
) -> str:
    model = model or config.MAIN_MODEL
    try:
        response = get_client().chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return (response.choices[0].message.content or "").strip()
    except LLMUnavailable as exc:
        log.error("complete_text: %s", exc)
        return fallback
    except Exception as exc:  # noqa: BLE001
        log.error("complete_text failed: %s", exc)
        return fallback


def as_list(value: Any, limit: int = 12) -> List[str]:
    """Coerce whatever the model returned into a clean list of strings."""
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, (list, tuple)):
        return []
    out: List[str] = []
    for item in value:
        if isinstance(item, dict):
            item = item.get("text") or item.get("name") or item.get("criterion") or ""
        text = str(item).strip()
        if text:
            out.append(text)
    return out[:limit]
