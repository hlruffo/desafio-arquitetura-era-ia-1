import json
import os
import time
from functools import lru_cache
from pathlib import Path
from secrets import compare_digest

import httpx
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="Local AI Gateway")
REQUEST_TIMEOUT_SECONDS = 20.0
MAX_ATTEMPTS = 2
PROVIDER_URLS = {
    "openai": "http://provider-fake:8090/openai/v1/chat/completions",
    "anthropic": "http://provider-fake:8090/anthropic/v1/messages",
}


class GenerateRequest(BaseModel):
    capability: str
    task: str
    content: str


@lru_cache(maxsize=1)
def capabilities() -> dict[str, dict[str, str]]:
    path = Path(os.environ.get("GATEWAY_CONFIG", "/etc/gateway/capabilities.json"))
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/generate")
def generate(
    request: GenerateRequest,
    authorization: str | None = Header(default=None),
) -> dict[str, str]:
    gateway_key = os.environ["GATEWAY_API_KEY"]
    if authorization is None or not compare_digest(authorization, f"Bearer {gateway_key}"):
        raise HTTPException(status_code=401, detail="Invalid gateway API key")

    destination = capabilities().get(request.capability)
    if destination is None:
        raise HTTPException(status_code=404, detail="Unknown capability")
    provider = destination["provider"]
    model = destination["model"]
    prompt = f"TASK: {request.task}\n{request.content}"
    if provider == "openai":
        url = PROVIDER_URLS[provider]
        headers = {"Authorization": f"Bearer {os.environ['FAKE_OPENAI_KEY']}"}
        payload = {"model": model, "messages": [{"role": "user", "content": prompt}]}
    elif provider == "anthropic":
        url = PROVIDER_URLS[provider]
        headers = {
            "x-api-key": os.environ["FAKE_ANTHROPIC_KEY"],
            "anthropic-version": "2023-06-01",
        }
        payload = {
            "model": model,
            "max_tokens": 2000,
            "messages": [{"role": "user", "content": prompt}],
        }
    else:
        raise HTTPException(status_code=500, detail="Unsupported provider in gateway config")

    for attempt in range(MAX_ATTEMPTS):
        try:
            response = httpx.post(
                url,
                headers=headers,
                json=payload,
                timeout=REQUEST_TIMEOUT_SECONDS,
            )
            if response.status_code == 429 or response.status_code >= 500:
                if attempt + 1 == MAX_ATTEMPTS:
                    raise HTTPException(status_code=502, detail="Provider retries exhausted")
            else:
                response.raise_for_status()
                body = response.json()
                if provider == "openai":
                    return {"text": body["choices"][0]["message"]["content"]}
                return {"text": body["content"][0]["text"]}
        except (httpx.TimeoutException, httpx.TransportError) as error:
            if attempt + 1 == MAX_ATTEMPTS:
                raise HTTPException(status_code=502, detail="Provider request failed") from error
        time.sleep(0.1 * (2**attempt))
    raise HTTPException(status_code=502, detail="Provider retries exhausted")
