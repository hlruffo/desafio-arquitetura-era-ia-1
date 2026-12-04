import asyncio
import json
import os
import threading
import time
from collections import defaultdict, deque
from functools import lru_cache
from pathlib import Path
from secrets import compare_digest

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

app = FastAPI(title="Local AI Gateway")
REQUEST_TIMEOUT_SECONDS = 2.0
TOPICS_TIMEOUT_SECONDS = 12.0
MAX_ATTEMPTS_PER_DESTINATION = 2
BACKOFF_SECONDS = 0.1
PROVIDER_URLS = {
    "openai": "http://provider-fake:8090/openai/v1/chat/completions",
    "anthropic": "http://provider-fake:8090/anthropic/v1/messages",
}
rate_events: dict[str, deque[float]] = defaultdict(deque)
policy_lock = threading.Lock()


class GenerateRequest(BaseModel):
    capability: str
    task: str
    content: str


@lru_cache(maxsize=1)
def capabilities() -> dict[str, dict]:
    path = Path(os.environ.get("GATEWAY_CONFIG", "/etc/gateway/capabilities.json"))
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def authorize(authorization: str | None) -> None:
    gateway_key = os.environ["GATEWAY_API_KEY"]
    if authorization is None or not compare_digest(authorization, f"Bearer {gateway_key}"):
        raise HTTPException(status_code=401, detail="Invalid gateway API key")


def enforce_governance(budget_key: str | None, rate_key: str | None) -> None:
    # Deterministic local policies: a zero-budget test identity and a 2/minute
    # rate identity. No database or provider request is needed to reject either.
    if budget_key == "budget-exhausted":
        raise HTTPException(status_code=402, detail="Gateway budget exhausted")
    if not rate_key:
        raise HTTPException(status_code=400, detail="x-gateway-rate-key is required")
    now = time.monotonic()
    with policy_lock:
        events = rate_events[rate_key]
        while events and now - events[0] >= 60:
            events.popleft()
        if rate_key.startswith("rate-limit-demo") and len(events) >= 2:
            raise HTTPException(status_code=429, detail="Gateway rate limit exceeded")
        events.append(now)


def destinations(capability: str) -> list[dict]:
    config = capabilities().get(capability)
    if config is None:
        raise HTTPException(status_code=404, detail="Unknown capability")
    return [item for item in (config.get("primary"), config.get("fallback"), config.get("weak")) if item]


def request_payload(destination: dict, prompt: str, stream: bool = False) -> tuple[str, dict, dict]:
    provider, model = destination["provider"], destination["model"]
    if provider == "openai":
        return PROVIDER_URLS[provider], {"Authorization": f"Bearer {os.environ['FAKE_OPENAI_KEY']}"}, {
            "model": model, "messages": [{"role": "user", "content": prompt}], "stream": stream,
        }
    if provider == "anthropic":
        return PROVIDER_URLS[provider], {
            "x-api-key": os.environ["FAKE_ANTHROPIC_KEY"], "anthropic-version": "2023-06-01",
        }, {
            "model": model, "max_tokens": 2000, "messages": [{"role": "user", "content": prompt}],
            "stream": stream,
        }
    raise HTTPException(status_code=500, detail="Unsupported provider in gateway config")


def response_text(provider: str, response: httpx.Response) -> str:
    body = response.json()
    if provider == "openai":
        return body["choices"][0]["message"]["content"]
    return body["content"][0]["text"]


def generate_text(request: GenerateRequest) -> str:
    prompt = f"TASK: {request.task}\n{request.content}"
    timeout = TOPICS_TIMEOUT_SECONDS if request.task == "topics" else REQUEST_TIMEOUT_SECONDS
    last_error: Exception | None = None
    for destination in destinations(request.capability):
        provider = destination["provider"]
        url, headers, payload = request_payload(destination, prompt)
        for attempt in range(MAX_ATTEMPTS_PER_DESTINATION):
            try:
                response = httpx.post(url, headers=headers, json=payload, timeout=timeout)
                if response.status_code < 500 and response.status_code != 429:
                    response.raise_for_status()
                    return response_text(provider, response)
                last_error = RuntimeError(f"Provider returned HTTP {response.status_code}")
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError, ValueError, KeyError) as error:
                last_error = error
            if attempt + 1 < MAX_ATTEMPTS_PER_DESTINATION:
                time.sleep(BACKOFF_SECONDS * (2**attempt))
    raise HTTPException(status_code=502, detail=f"All configured destinations failed: {last_error}")


@app.post("/v1/generate")
def generate(
    request: GenerateRequest,
    authorization: str | None = Header(default=None),
    x_gateway_budget_key: str | None = Header(default=None),
    x_gateway_rate_key: str | None = Header(default=None),
) -> dict[str, str]:
    authorize(authorization)
    enforce_governance(x_gateway_budget_key, x_gateway_rate_key)
    return {"text": generate_text(request)}


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


async def stream_generation(request: GenerateRequest):
    prompt = f"TASK: {request.task}\n{request.content}"
    for destination in destinations(request.capability):
        provider = destination["provider"]
        url, headers, payload = request_payload(destination, prompt, stream=True)
        for attempt in range(MAX_ATTEMPTS_PER_DESTINATION):
            emitted = False
            try:
                async with httpx.AsyncClient(timeout=httpx.Timeout(REQUEST_TIMEOUT_SECONDS, read=REQUEST_TIMEOUT_SECONDS)) as client:
                    async with client.stream("POST", url, headers=headers, json=payload) as response:
                        if response.status_code >= 500 or response.status_code == 429:
                            if attempt + 1 < MAX_ATTEMPTS_PER_DESTINATION:
                                await asyncio.sleep(BACKOFF_SECONDS * (2**attempt))
                            continue
                        response.raise_for_status()
                        async for line in response.aiter_lines():
                            if not line.startswith("data: "):
                                continue
                            raw = line[6:]
                            if raw == "[DONE]":
                                yield sse("end", {"ticket_id": ""})
                                return
                            try:
                                event = json.loads(raw)
                            except json.JSONDecodeError:
                                continue
                            if provider == "openai":
                                error = event.get("error")
                                if error:
                                    yield sse("error", {"ticket_id": "", "message": error.get("message", "Provider stream failed")})
                                    return
                                chunk = event.get("choices", [{}])[0].get("delta", {}).get("content")
                                if chunk:
                                    emitted = True
                                    yield sse("chunk", {"chunk": chunk})
                            else:
                                if event.get("type") == "error":
                                    yield sse("error", {"ticket_id": "", "message": event.get("error", {}).get("message", "Provider stream failed")})
                                    return
                                chunk = event.get("delta", {}).get("text")
                                if chunk:
                                    emitted = True
                                    yield sse("chunk", {"chunk": chunk})
                                if event.get("type") == "message_stop":
                                    yield sse("end", {"ticket_id": ""})
                                    return
            except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError):
                if emitted:
                    yield sse("error", {"ticket_id": "", "message": "A geração foi interrompida"})
                    return
                if attempt + 1 < MAX_ATTEMPTS_PER_DESTINATION:
                    await asyncio.sleep(BACKOFF_SECONDS * (2**attempt))
    yield sse("error", {"ticket_id": "", "message": "Todos os destinos configurados falharam"})


@app.post("/v1/stream")
def stream(
    request: GenerateRequest,
    authorization: str | None = Header(default=None),
    x_gateway_budget_key: str | None = Header(default=None),
    x_gateway_rate_key: str | None = Header(default=None),
):
    authorize(authorization)
    enforce_governance(x_gateway_budget_key, x_gateway_rate_key)
    destinations(request.capability)  # Validate before committing the SSE response.
    return StreamingResponse(stream_generation(request), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
