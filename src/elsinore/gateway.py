"""Minimal Apertus gateway client (OpenAI-compatible), stdlib only.

Reads LLM_BASE_URL and LLM_API_KEY from the environment (or takes base_url / api_key explicitly, e.g.
for a separate on-prem Auditor endpoint). LLM_API_KEY may be unset for a local server without a key.
Disk cache keyed by (model, messages, params, prompt_version), so reruns replay identical answers;
the cache is read before the environment, so a fully cached run needs no endpoint at all.
Retries 429/5xx and dropped connections with backoff and honours Retry-After; never retries 400/401/402/403.
"""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import random
import time
import urllib.error
import urllib.request
from pathlib import Path

CACHE = Path(os.environ.get("ELSINORE_LLM_CACHE", "cache/llm"))
PROMPT_VERSION = "auditor-v1"


class GatewayError(RuntimeError):
    pass


def chat(model: str, messages: list[dict], *, schema: dict | None = None, temperature: float = 0.0,
         max_tokens: int = 1500, timeout: float = 120, retries: int = 4, extra: dict | None = None,
         base_url: str | None = None, api_key: str | None = None) -> dict:
    body = {"model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens,
            "seed": 0, **(extra or {})}
    if schema:
        body["response_format"] = {"type": "json_schema", "json_schema": schema}
    key = hashlib.sha256(json.dumps([PROMPT_VERSION, body], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    path = CACHE / f"{key}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))

    base = (base_url or os.environ.get("LLM_BASE_URL") or "").rstrip("/")
    if not base:
        raise GatewayError("no cached answer and no endpoint: set LLM_BASE_URL (see .env.example)")
    token = api_key or os.environ.get("LLM_API_KEY") or "none"
    req = urllib.request.Request(
        f"{base}/chat/completions", data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                out = json.loads(r.read())
            break
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and attempt < retries:
                wait = float(e.headers.get("Retry-After") or 2 ** attempt) + random.random()
                time.sleep(min(wait, 60))
                continue
            raise GatewayError(f"HTTP {e.code}: {e.read()[:300]!r}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException) as e:
            # dropped or reset connections (ConnectionResetError, RemoteDisconnected, IncompleteRead) are transient
            if attempt < retries:
                time.sleep(2 ** attempt + random.random())
                continue
            raise GatewayError(str(e)) from e
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    return out


def content(resp: dict) -> str:
    msg = resp["choices"][0]["message"]
    return (msg.get("content") or "").strip()
