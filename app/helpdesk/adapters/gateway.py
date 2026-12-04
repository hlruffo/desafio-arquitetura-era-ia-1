import time

import httpx

from .. import config


class GatewayHTTPClient:
    """HTTP adapter for the local AI gateway."""

    def __init__(self) -> None:
        self._client = httpx.Client(
            base_url=config.GATEWAY_URL,
            timeout=config.GATEWAY_TIMEOUT_SECONDS,
            headers={"Authorization": f"Bearer {config.GATEWAY_API_KEY}"},
        )

    def generate(self, capability: str, task: str, content: str) -> str:
        payload = {"capability": capability, "task": task, "content": content}
        for attempt in range(config.GATEWAY_MAX_ATTEMPTS):
            try:
                response = self._client.post("/v1/generate", json=payload)
                if response.status_code == 429 or response.status_code >= 500:
                    if attempt + 1 == config.GATEWAY_MAX_ATTEMPTS:
                        response.raise_for_status()
                else:
                    response.raise_for_status()
                    return response.json()["text"]
            except (httpx.TimeoutException, httpx.TransportError):
                if attempt + 1 == config.GATEWAY_MAX_ATTEMPTS:
                    raise
            time.sleep(0.1 * (2**attempt))
        raise RuntimeError("Gateway request exhausted retries")
