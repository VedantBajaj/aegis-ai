"""Real HTTP integration tests against a deterministic local model stub.

This verifies the adapter contract, not actual model inference.
Run: python -m unittest discover -s tests -v
"""
import asyncio
import json
import socket
import unittest
from dataclasses import replace
from unittest.mock import patch

import aiohttp
from aiohttp import web
import uvicorn

from app.api import create_app
from app.config import Settings
from app.model import ModelAdapter


class PlatformTests(unittest.IsolatedAsyncioTestCase):
    # Start a real API and a controllable imitation of LM Studio on unused
    # loopback ports. Each test gets fresh servers, request history and a lock.
    async def asyncSetUp(self):
        self.mode = "ok"
        self.model_id = "test-chat"
        self.captured = None
        self.calls = []
        self.sequence = []
        self.probes = 0

        # Simulate the model catalog separately from chat so we can verify
        # that a failed readiness check never triggers a generation attempt.
        async def models(request):
            self.probes += 1
            if self.mode == "http_error":
                return web.Response(status=401, text="private provider detail")
            if self.mode == "malformed_models":
                return web.json_response({"data": [None]})
            return web.json_response({"data": [] if self.mode == "missing" else [{"id": self.model_id}]})

        # Record each payload to check the retry instructions. A sequence
        # describes successive failures and successes for one user question.
        async def chat(request):
            self.captured = await request.json()
            self.calls.append(self.captured)
            mode = self.sequence.pop(0) if self.sequence else self.mode
            if mode == "timeout":
                await asyncio.sleep(2)
            if mode == "http_timeout":
                return web.Response(status=504)
            if mode == "denied":
                return web.Response(status=401, text="private provider detail")
            if mode == "invalid_json":
                return web.Response(text="not json")
            if mode == "bad_shape":
                return web.json_response({"choices": []})
            if mode == "truncated":
                return web.json_response({"choices": [{"finish_reason": "length", "message": {"content": "partial"}}]})
            if mode == "oversized":
                return web.Response(body=b"x" * 2_000_001)
            return web.json_response({"choices": [{"message": {"content": "SQL queries structured data."}}]})

        stub = web.Application()
        stub.router.add_get("/v1/models", models)
        stub.router.add_post("/v1/chat/completions", chat)
        self.runner = web.AppRunner(stub)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        self.settings = Settings(base_url=f"http://127.0.0.1:{port}/v1", model=self.model_id, timeout=1, api_key="")
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.base = f"http://127.0.0.1:{self.sock.getsockname()[1]}"
        self.server = uvicorn.Server(uvicorn.Config(create_app(self.settings), log_level="error", access_log=False))
        self.task = asyncio.create_task(self.server.serve(sockets=[self.sock]))
        for _ in range(200):
            if self.server.started:
                break
            if self.task.done():
                await self.task
            await asyncio.sleep(.01)
        self.assertTrue(self.server.started)
        self.client = aiohttp.ClientSession()

    # Release sockets and background tasks so later tests can run independently.
    async def asyncTearDown(self):
        await self.client.close()
        self.server.should_exit = True
        await asyncio.wait_for(self.task, 5)
        self.sock.close()
        await self.runner.cleanup()

    # Exercise FastAPI over HTTP, including parsing, validation and middleware.
    # Tests supply JSON for POST and omit it for GET.
    async def request(self, path, payload=None, **kwargs):
        async with self.client.request("GET" if payload is None else "POST", self.base + path, json=payload, **kwargs) as response:
            return response.status, await response.json(), response.headers

    # Pin the sample figures and request ID used by the UI and diagnostics.
    async def test_health_and_mock_contract(self):
        status, data, headers = await self.request("/health")
        self.assertEqual((status, data), (200, {"status": "alive"}))
        self.assertEqual(len(headers["X-Request-ID"]), 32)
        status, data, _ = await self.request("/api/orders/summary")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"total_orders": 150, "total_revenue": 12500.5, "currency": "USD", "source": "mock"})

    # Removing the model should affect readiness while the API stays alive.
    async def test_readiness_failure_and_recovery(self):
        self.assertEqual((await self.request("/ready"))[0], 200)
        self.mode = "missing"
        self.assertEqual((await self.request("/ready"))[0], 503)
        self.assertEqual((await self.request("/health"))[0], 200)
        self.mode = "ok"
        self.assertEqual((await self.request("/ready"))[0], 200)

    # A healthy request must reach the model once, with the user's trimmed
    # question, the requested token cap and no execution tools.
    async def test_chat_success_and_provider_contract(self):
        status, data, _ = await self.request("/api/chat", {"question": " Explain SQL. ", "max_tokens": 64})
        self.assertEqual(status, 200)
        self.assertEqual(data["source"], "local_model")
        self.assertFalse(data["retried"])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(data["answer"], "SQL queries structured data.")
        self.assertEqual(self.captured["messages"][-1]["content"], "Explain SQL.")
        self.assertEqual(self.captured["max_tokens"], 64)
        self.assertNotIn("tools", self.captured)

    # Rebuilding a Qwen retry must never append the template switch twice.
    async def test_qwen_answer_budget(self):
        self.model_id = "qwen/qwen3-4b"
        self.sequence = ["truncated", "ok"]
        adapter = ModelAdapter(replace(self.settings, model=self.model_id))
        await adapter.chat("Explain SQL.", 64)
        self.assertEqual(len(self.calls), 2)
        for payload in self.calls:
            self.assertEqual(payload["messages"][-1]["content"], "Explain SQL.\n/no_think")
            self.assertEqual(payload["max_tokens"], 64)
        self.assertIn("shorter", self.captured["messages"][0]["content"])
        self.assertIn("at most 16 words", self.captured["messages"][0]["content"])

    # A second cutoff ends the request. Even plausible partial text stays hidden.
    async def test_truncated_answer_is_not_a_success(self):
        self.mode = "truncated"
        status, data, _ = await self.request("/api/chat", {"question": "hi"})
        self.assertEqual((status, data["error"]), (502, "model_output_truncated"))
        self.assertNotIn("partial", json.dumps(data))
        self.assertTrue(data["retried"])
        self.assertEqual(len(self.calls), 2)

    # Force a real socket read timeout, then allow a complete second response.
    # The user should see one answer and elapsed time including the failed call.
    async def test_timeout_then_success(self):
        self.sequence = ["timeout", "ok"]
        status, data, _ = await self.request("/api/chat", {"question": "Explain SQL."})
        self.assertEqual((status, data["retried"]), (200, True))
        self.assertEqual((self.probes, len(self.calls)), (1, 2))
        self.assertGreaterEqual(data["latency_ms"], 1000)
        self.assertIn("briefly", self.captured["messages"][0]["content"])

    # A size retry asks for a shorter answer and never increases the original
    # allowance. Even a one-token request must keep a valid positive limit.
    async def test_oversized_then_success(self):
        for limit in (512, 1):
            with self.subTest(limit=limit):
                self.calls.clear()
                self.sequence = ["oversized", "ok"]
                status, data, _ = await self.request("/api/chat", {"question": "SQL?", "max_tokens": limit})
                self.assertEqual((status, data["retried"]), (200, True))
                self.assertEqual([p["max_tokens"] for p in self.calls], [limit, max(1, limit // 2)])
                first, second = self.calls
                self.assertIn("shorter", second["messages"][0]["content"])
                target = max(1, second["max_tokens"] // 4)
                self.assertIn(f"at most {target} words", second["messages"][0]["content"])
                self.assertEqual(first["messages"][1], second["messages"][1])
                self.assertEqual(len(second["messages"]), 2)

    # Switching failure types must not reset the retry limit or leave the model busy.
    async def test_mixed_failures_stop_after_two_calls(self):
        self.sequence = ["http_timeout", "oversized", "ok"]
        status, data, _ = await self.request("/api/chat", {"question": "hi"})
        self.assertEqual((status, data["error"], data["retried"]), (502, "model_response_too_large", True))
        self.assertEqual(len(self.calls), 2)
        self.assertEqual((await self.request("/api/chat", {"question": "next"}))[0], 200)

    # Simulate a short total deadline, so a slow retry cannot outlive the UI.
    async def test_generation_deadline(self):
        self.sequence = ["truncated", "timeout"]
        with patch("app.model.GENERATION_BUDGET_SECONDS", 0.5):
            status, data, _ = await self.request("/api/chat", {"question": "hi"})
        self.assertEqual((status, data["error"], data["retried"]), (504, "model_timeout", True))
        self.assertEqual(len(self.calls), 2)

    # Authentication, malformed responses and failed readiness require a
    # configuration or provider fix. Repeating the generation would waste work.
    async def test_non_retryable_failures(self):
        for mode in ("denied", "invalid_json", "bad_shape", "missing"):
            with self.subTest(mode=mode):
                self.calls.clear()
                self.mode = mode
                status, data, _ = await self.request("/api/chat", {"question": "hi"})
                self.assertEqual(status, 503 if mode == "missing" else 502)
                self.assertNotIn("retried", data)
                self.assertNotIn("private provider detail", json.dumps(data))
                self.assertEqual(len(self.calls), 0 if mode == "missing" else 1)

    # Reject invalid requests before they use any model capacity.
    async def test_validation_rejects_empty_excess_and_unknown_fields(self):
        for payload in ({"question": "   "}, {"question": "x" * 4001}, {"question": "hi", "max_tokens": 513}, {"question": "hi", "max_tokens": True}, {"question": "hi", "tool": "shell"}):
            with self.subTest(payload=str(payload)[:80]):
                self.assertEqual((await self.request("/api/chat", payload))[0], 422)
        self.assertIsNone(self.captured)

    # Exhaust both attempts and verify the final timeout remains HTTP 504.
    async def test_timeout_returns_controlled_error(self):
        self.mode = "timeout"
        status, data, _ = await self.request("/api/chat", {"question": "hi"})
        self.assertEqual((status, data["error"]), (504, "model_timeout"))
        self.assertEqual(len(self.calls), 2)

    # Broken JSON, unexpected structures and excessive bytes must never be
    # returned to the browser as a successful answer.
    async def test_bad_model_responses(self):
        for mode in ("invalid_json", "bad_shape", "oversized", "malformed_models"):
            self.mode = mode
            with self.subTest(mode=mode):
                self.assertEqual((await self.request("/api/chat", {"question": "hi"}))[0], 502)

    # Ensure a provider's private diagnostic body stays behind the API.
    async def test_provider_errors_do_not_leak(self):
        self.mode = "http_error"
        status, data, _ = await self.request("/api/chat", {"question": "hi"})
        self.assertEqual(status, 502)
        self.assertNotIn("private provider detail", json.dumps(data))
        self.assertEqual((await self.request("/ready"))[0], 503)

    # Stop the stub completely to test a refused connection over real sockets.
    async def test_connection_refused(self):
        await self.runner.cleanup()
        status, data, _ = await self.request("/api/chat", {"question": "hi"})
        self.assertEqual((status, data["error"]), (503, "model_unavailable"))

    # Only the approved browser origin should receive a CORS allow header.
    async def test_cors_allowlist(self):
        _, _, allowed = await self.request("/health", headers={"Origin": "http://127.0.0.1:3000"})
        self.assertEqual(allowed.get("Access-Control-Allow-Origin"), "http://127.0.0.1:3000")
        _, _, denied = await self.request("/health", headers={"Origin": "https://example.invalid"})
        self.assertNotIn("Access-Control-Allow-Origin", denied)

    # Send a second question while the first is retrying. The lock must cover
    # the entire generation cycle so the second user receives a clear busy error.
    async def test_parallel_generation_is_bounded(self):
        self.sequence = ["truncated", "timeout"]
        self.mode = "timeout"
        pending = asyncio.create_task(self.request("/api/chat", {"question": "first"}))
        for _ in range(100):
            if len(self.calls) == 2:
                break
            await asyncio.sleep(.01)
        self.assertEqual(len(self.calls), 2)
        status, data, _ = await self.request("/api/chat", {"question": "second"})
        self.assertEqual((status, data["error"]), (429, "model_busy"))
        await pending


class ConfigurationTests(unittest.TestCase):
    # Refuse embedded credentials and invalid settings before any network use.
    def test_invalid_configuration(self):
        for url in ("file:///tmp/model", "http://user:password@localhost/v1", "http://localhost/v1?key=secret"):
            with self.assertRaises(ValueError):
                Settings(base_url=url)
        with self.assertRaises(ValueError):
            Settings(timeout=0)

    # A printed settings object should never expose its API token.
    def test_secret_excluded_from_repr(self):
        self.assertNotIn("secret-value", repr(Settings(api_key="secret-value")))


if __name__ == "__main__":
    unittest.main()
