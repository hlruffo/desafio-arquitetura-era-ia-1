import time
import json
from collections.abc import Iterator

import httpx
from fastapi import HTTPException

from .. import config


class GatewayHTTPClient:
    """HTTP adapter for the local AI gateway."""

    def __init__(self) -> None:
        self._client = httpx.Client(
            base_url=config.GATEWAY_URL,
            timeout=config.GATEWAY_TIMEOUT_SECONDS,
            headers={
                "Authorization": f"Bearer {config.GATEWAY_API_KEY}",
                "x-gateway-budget-key": config.GATEWAY_BUDGET_KEY,
                "x-gateway-rate-key": config.GATEWAY_RATE_KEY,
            },
        )

    def generate(self, capability: str, task: str, content: str) -> str:
        payload = {"capability": capability, "task": task, "content": content}
        for attempt in range(config.GATEWAY_MAX_ATTEMPTS):
            try:
                response = self._client.post("/v1/generate", json=payload)
                if response.status_code == 429 or response.status_code >= 500:
                    if attempt + 1 == config.GATEWAY_MAX_ATTEMPTS:
                        raise HTTPException(status_code=response.status_code, detail="AI Gateway rejected or could not complete the request")
                else:
                    if response.is_error:
                        raise HTTPException(status_code=response.status_code, detail="AI Gateway rejected the request")
                    return response.json()["text"]
            except (httpx.TimeoutException, httpx.TransportError) as error:
                if attempt + 1 == config.GATEWAY_MAX_ATTEMPTS:
                    raise HTTPException(status_code=502, detail="AI Gateway timed out or is unavailable") from error
            time.sleep(0.1 * (2**attempt))
        raise RuntimeError("Gateway request exhausted retries")

    def stream(self, capability: str, task: str, content: str) -> Iterator[tuple[str, dict]]:
        payload = {"capability": capability, "task": task, "content": content}
        with self._client.stream("POST", "/v1/stream", json=payload) as response:
            response.raise_for_status()
            event_name = "message"
            data_lines: list[str] = []
            for line in response.iter_lines():
                if line.startswith("event: "):
                    event_name = line[7:]
                elif line.startswith("data: "):
                    data_lines.append(line[6:])
                elif not line and data_lines:
                    try:
                        yield event_name, json.loads("\n".join(data_lines))
                    except json.JSONDecodeError:
                        yield "error", {"message": "Resposta SSE inválida"}
                    event_name, data_lines = "message", []
