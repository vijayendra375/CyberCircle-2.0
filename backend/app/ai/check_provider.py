"""One-shot live provider check (feature 25, operator tool).

Run:  .venv\\Scripts\\python.exe -m app.ai.check_provider

Behaviour (privacy- and quota-safe by design):
- If GROQ_API_KEY / GROQ_MODEL are NOT present in the environment, it
  prints "LIVE: NOT VERIFIED" and makes NO request.
- If they ARE present, it makes exactly ONE minimal real request and prints
  only the status, HTTP code and latency — never the key, never any content.

A passing run verifies transport + authentication only; it does not verify
model output quality (that is covered by the mocked contract tests).
"""

from __future__ import annotations

import os
import time


def main() -> int:
    api_key = os.environ.get("GROQ_API_KEY", "").strip()
    model = os.environ.get("GROQ_MODEL", "").strip()
    base_url = os.environ.get("GROQ_BASE_URL", "https://api.groq.com/openai/v1").strip().rstrip("/")

    if not api_key or not model:
        print("LIVE: NOT VERIFIED — GROQ_API_KEY/GROQ_MODEL not set.")
        print("No request was made. Deterministic explanations are unaffected.")
        return 0

    import httpx

    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "Reply with OK."}],
        "max_tokens": 5,
    }
    started = time.perf_counter()
    try:
        with httpx.Client(timeout=15.0) as client:
            response = client.post(
                f"{base_url}/chat/completions",
                json=payload,
                headers={"Authorization": f"Bearer {api_key}"},
            )
        latency_ms = round((time.perf_counter() - started) * 1000)
        status = "ok" if response.status_code == 200 else "error"
        # Only status/HTTP code/latency — never the key, never the content.
        print(f"LIVE: {status.upper()} http={response.status_code} latency_ms={latency_ms}")
    except httpx.HTTPError as exc:
        print(f"LIVE: ERROR error_type={type(exc).__name__}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
