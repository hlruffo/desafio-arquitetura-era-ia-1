"""Black-box acceptance checks for the final contracts (compose must be running)."""

import json
import time
import unittest
import urllib.error
import urllib.request
from uuid import uuid4

EDGE = "http://localhost:8000"
ADMIN = "http://localhost:8090"
GATEWAY = "http://localhost:8091"
API_KEY = "local-gateway-key-change-me"
CLASSIFY = {"ticket_id": "TK-00042", "text": "Meu pedido #481516 não chegou e já passou do prazo, urgente"}


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(url, data=None, headers=None, timeout=20, follow_redirects=True):
    body = None if data is None else json.dumps(data).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", **(headers or {})})
    started = time.monotonic()
    opener = urllib.request.build_opener() if follow_redirects else urllib.request.build_opener(NoRedirectHandler())
    try:
        with opener.open(req, timeout=timeout) as response:
            return response.status, response.headers, response.read(), time.monotonic() - started
    except urllib.error.HTTPError as error:
        result = error.code, error.headers, error.read(), time.monotonic() - started
        error.close()
        return result


def admin(path, payload=None):
    return request(ADMIN + path, payload)


def set_failure(provider, mode, model=None):
    payload = {"provider": provider, "mode": mode}
    if model:
        payload["model"] = model
    admin("/admin/failures", payload)


def calls():
    return json.loads(admin("/admin/calls?last=5000")[2])


class FinalContractTests(unittest.TestCase):
    def setUp(self):
        admin("/admin/reset", {})

    def tearDown(self):
        admin("/admin/reset", {})

    def test_f1_is_complete_within_three_seconds(self):
        status, _, body, elapsed = request(EDGE + "/tickets/classification", CLASSIFY)
        self.assertEqual(status, 200)
        self.assertLess(elapsed, 3)
        self.assertEqual(json.loads(body), {"ticket_id": "TK-00042", "category": "delivery", "priority": "high"})

    def test_f1_technical_fallback_and_timeout(self):
        set_failure("openai", "error_500", "gpt-fake-large")
        status, _, body, _ = request(EDGE + "/tickets/classification", CLASSIFY)
        self.assertEqual(status, 200)
        seen = calls()
        self.assertEqual([call["provider"] for call in reversed(seen)], ["openai", "openai", "anthropic"])
        admin("/admin/reset", {})
        set_failure("openai", "timeout", "gpt-fake-large")
        status, _, body, elapsed = request(EDGE + "/tickets/classification", CLASSIFY, timeout=16)
        self.assertEqual(status, 200)
        self.assertLess(elapsed, 15)
        self.assertEqual(json.loads(body)["category"], "delivery")

    def test_mini_fallback_is_limited_by_feature_evidence(self):
        set_failure("openai", "error_500", "gpt-fake-large")
        set_failure("anthropic", "error_500", "claude-fake-large")
        status, _, body, _ = request(EDGE + "/tickets/classification", CLASSIFY)
        self.assertEqual(status, 200)
        seen = list(reversed(calls()))
        self.assertEqual([call["model"] for call in seen[-1:]], ["gpt-fake-mini"])
        admin("/admin/reset", {})
        set_failure("openai", "error_500", "gpt-fake-large")
        set_failure("anthropic", "error_500", "claude-fake-large")
        body = json.dumps(CLASSIFY).encode()
        req = urllib.request.Request(EDGE + "/tickets/reply-suggestion", data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as response:
            stream = response.read()
        self.assertEqual(response.status, 200)
        self.assertIn(b"event: end", stream)
        admin("/admin/reset", {})
        set_failure("openai", "error_500", "gpt-fake-large")
        set_failure("anthropic", "error_500", "claude-fake-large")
        status, headers, _, _ = request(EDGE + "/reports/topics", {"start": "2026-08-01", "end": "2026-08-31"})
        self.assertEqual(status, 202)
        status_url = EDGE + headers["Location"]
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            status, headers, body, _ = request(status_url, follow_redirects=False)
            if status == 303:
                break
            state = json.loads(body)
            self.assertNotEqual(state["state"], "failed", state)
            time.sleep(0.5)
        else:
            self.fail("report did not complete on the equivalent mini model")
        _, _, body, _ = request(EDGE + headers["Location"])
        self.assertEqual(json.loads(body)["total_tickets"], 5000)
        self.assertTrue(any(call["model"] == "claude-fake-mini" and call["task"] == "topics" for call in calls()))
        admin("/admin/reset", {})
        set_failure("openai", "error_500", "gpt-fake-large")
        set_failure("anthropic", "error_500", "claude-fake-large")
        status, _, _, _ = request(EDGE + "/tickets/extraction", CLASSIFY)
        self.assertEqual(status, 502)

    def test_f4_uses_technical_fallback_and_timeout_bound(self):
        payload = {"ticket_id": "TK-00042", "text": "Quero trocar o pedido #605065, fone de ouvido bluetooth"}
        set_failure("openai", "error_500", "gpt-fake-large")
        status, _, body, _ = request(EDGE + "/tickets/extraction", payload)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["product"], "fone de ouvido bluetooth")
        seen = list(reversed(calls()))
        self.assertEqual([call["provider"] for call in seen], ["openai", "openai", "anthropic"])
        admin("/admin/reset", {})
        set_failure("openai", "timeout", "gpt-fake-large")
        status, _, body, elapsed = request(EDGE + "/tickets/extraction", payload, timeout=16)
        self.assertEqual(status, 200)
        self.assertLess(elapsed, 15)

    def test_f2_streams_early_and_surfaces_midstream_error(self):
        body = json.dumps(CLASSIFY).encode()
        req = urllib.request.Request(EDGE + "/tickets/reply-suggestion", data=body, headers={"Content-Type": "application/json"})
        start = time.monotonic()
        with urllib.request.urlopen(req, timeout=20) as response:
            self.assertEqual(response.status, 200)
            self.assertTrue(response.headers["Content-Type"].startswith("text/event-stream"))
            first = response.readline()
            self.assertLess(time.monotonic() - start, 1.5)
            self.assertIn(b'"chunk"', first)
            tail = response.read()
        self.assertIn(b"event: end", tail)
        admin("/admin/reset", {})
        set_failure("anthropic", "midstream_error", "claude-fake-large")
        req = urllib.request.Request(EDGE + "/tickets/reply-suggestion", data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as response:
            stream = response.read()
        self.assertIn(b"event: error", stream)

    def test_f3_async_returns_all_5000_tickets(self):
        status, headers, body, elapsed = request(EDGE + "/reports/topics", {"start": "2026-08-01", "end": "2026-08-31"})
        self.assertEqual(status, 202)
        self.assertLess(elapsed, 1)
        self.assertEqual(headers.get("Retry-After"), "1")
        status_url = EDGE + headers["Location"]
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            status, headers, body, _ = request(status_url, follow_redirects=False)
            if status == 303:
                result_url = EDGE + headers["Location"]
                break
            state = json.loads(body)
            self.assertNotEqual(state["state"], "failed", state)
            time.sleep(0.5)
        else:
            self.fail("report did not complete within 60 seconds")
        status, _, body, _ = request(result_url)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["total_tickets"], 5000)
        self.assertGreaterEqual(sum(call["task"] == "topics" for call in calls()), 34)

    def test_f3_failed_state_is_visible_when_providers_fail(self):
        set_failure("openai", "error_500")
        set_failure("anthropic", "error_500")
        status, headers, _, elapsed = request(EDGE + "/reports/topics", {"start": "2026-08-01", "end": "2026-08-31"})
        self.assertEqual(status, 202)
        self.assertLess(elapsed, 1)
        status_url = EDGE + headers["Location"]
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            status, _, body, _ = request(status_url, follow_redirects=False)
            state = json.loads(body)
            if state["state"] == "failed":
                self.assertTrue(state["reason"])
                return
            time.sleep(0.5)
        self.fail("failed report remained pending/running for 60 seconds")

    def test_gateway_governance_rejects_before_provider(self):
        before = len(calls())
        headers = {"Authorization": f"Bearer {API_KEY}", "x-gateway-budget-key": "budget-exhausted", "x-gateway-rate-key": "rate-demo"}
        status, _, _, _ = request(GATEWAY + "/v1/generate", {"capability": "ticket-classification", "task": "classify", "content": "entrega atrasada"}, headers)
        self.assertEqual(status, 402)
        self.assertEqual(len(calls()), before)
        headers["x-gateway-budget-key"] = "budget-demo"
        headers["x-gateway-rate-key"] = f"rate-limit-demo-{uuid4().hex}"
        for _ in range(2):
            request(GATEWAY + "/v1/generate", {"capability": "ticket-classification", "task": "classify", "content": "entrega atrasada"}, headers)
        attempted = len(calls())
        status, _, _, _ = request(GATEWAY + "/v1/generate", {"capability": "ticket-classification", "task": "classify", "content": "entrega atrasada"}, headers)
        self.assertEqual(status, 429)
        self.assertEqual(len(calls()), attempted)


if __name__ == "__main__":
    unittest.main()
