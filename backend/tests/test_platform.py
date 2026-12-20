"""Real HTTP integration tests against a deterministic local model stub.

This verifies the adapter contract, not actual model inference.
Run: python -m unittest discover -s tests -v
"""
import asyncio
import json
import socket
import unittest

import aiohttp
from aiohttp import web
import uvicorn

from app.api import create_app
from app.config import Settings


class PlatformTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.mode = "ok"
        self.model_id = "test-chat"
        self.captured = None

        async def models(request):
            if self.mode == "http_error":
                return web.Response(status=401, text="private provider detail")
            if self.mode == "malformed_models":
                return web.json_response({"data": [None]})
            return web.json_response({"data": [] if self.mode == "missing" else [{"id": self.model_id}]})

        async def chat(request):
            self.captured = await request.json()
            if self.mode == "timeout":
                await asyncio.sleep(2)
            if self.mode == "invalid_json":
                return web.Response(text="not json")
            if self.mode == "bad_shape":
                return web.json_response({"choices": []})
            if self.mode == "truncated":
                return web.json_response({"choices": [{"finish_reason": "length", "message": {"content": "partial"}}]})
            if self.mode == "oversized":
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
        self.settings = Settings(base_url=f"http://127.0.0.1:{port}/v1", model=self.model_id, timeout=1)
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

    async def asyncTearDown(self):
        await self.client.close()
        self.server.should_exit = True
        await asyncio.wait_for(self.task, 5)
        self.sock.close()
        await self.runner.cleanup()

    async def request(self, path, payload=None, **kwargs):
        async with self.client.request("GET" if payload is None else "POST", self.base + path, json=payload, **kwargs) as response:
            return response.status, await response.json(), response.headers

    async def test_health_and_mock_contract(self):
        status, data, headers = await self.request("/health")
        self.assertEqual((status, data), (200, {"status": "alive"}))
        self.assertEqual(len(headers["X-Request-ID"]), 32)
        status, data, _ = await self.request("/api/orders/summary")
        self.assertEqual(status, 200)
        self.assertEqual(data, {"total_orders": 150, "total_revenue": 12500.5, "currency": "USD", "source": "mock"})

    async def test_readiness_failure_and_recovery(self):
        self.assertEqual((await self.request("/ready"))[0], 200)
        self.mode = "missing"
        self.assertEqual((await self.request("/ready"))[0], 503)
        self.assertEqual((await self.request("/health"))[0], 200)
        self.mode = "ok"
        self.assertEqual((await self.request("/ready"))[0], 200)

    async def test_chat_success_and_provider_contract(self):
        status, data, _ = await self.request("/api/chat", {"question": " Explain SQL. ", "max_tokens": 64})
        self.assertEqual(status, 200)
        self.assertEqual(data["source"], "local_model")
        self.assertEqual(data["answer"], "SQL queries structured data.")
        self.assertEqual(self.captured["messages"][-1]["content"], "Explain SQL.")
        self.assertEqual(self.captured["max_tokens"], 64)
        self.assertNotIn("tools", self.captured)

    async def test_qwen_answer_budget(self):
        from dataclasses import replace
        from app.model import ModelAdapter

        self.model_id = "qwen/qwen3-4b"
        adapter = ModelAdapter(replace(self.settings, model=self.model_id))
        await adapter.chat("Explain SQL.", 64)
        self.assertEqual(self.captured["messages"][-1]["content"], "Explain SQL.\n/no_think")
        self.assertEqual(self.captured["max_tokens"], 64)

    async def test_truncated_answer_is_not_a_success(self):
        self.mode = "truncated"
        status, data, _ = await self.request("/api/chat", {"question": "hi"})
        self.assertEqual((status, data["error"]), (502, "model_output_truncated"))
        self.assertNotIn("partial", json.dumps(data))

    async def test_validation_rejects_empty_excess_and_unknown_fields(self):
        for payload in ({"question": "   "}, {"question": "x" * 4001}, {"question": "hi", "max_tokens": 513}, {"question": "hi", "max_tokens": True}, {"question": "hi", "tool": "shell"}):
            with self.subTest(payload=str(payload)[:80]):
                self.assertEqual((await self.request("/api/chat", payload))[0], 422)
        self.assertIsNone(self.captured)

    async def test_timeout_returns_controlled_error(self):
        self.mode = "timeout"
        status, data, _ = await self.request("/api/chat", {"question": "hi"})
        self.assertEqual((status, data["error"]), (504, "model_timeout"))

    async def test_bad_model_responses(self):
        for mode in ("invalid_json", "bad_shape", "oversized", "malformed_models"):
            self.mode = mode
            with self.subTest(mode=mode):
                self.assertEqual((await self.request("/api/chat", {"question": "hi"}))[0], 502)

    async def test_provider_errors_do_not_leak(self):
        self.mode = "http_error"
        status, data, _ = await self.request("/api/chat", {"question": "hi"})
        self.assertEqual(status, 502)
        self.assertNotIn("private provider detail", json.dumps(data))
        self.assertEqual((await self.request("/ready"))[0], 503)

    async def test_connection_refused(self):
        await self.runner.cleanup()
        status, data, _ = await self.request("/api/chat", {"question": "hi"})
        self.assertEqual((status, data["error"]), (503, "model_unavailable"))

    async def test_cors_allowlist(self):
        _, _, allowed = await self.request("/health", headers={"Origin": "http://127.0.0.1:3000"})
        self.assertEqual(allowed.get("Access-Control-Allow-Origin"), "http://127.0.0.1:3000")
        _, _, denied = await self.request("/health", headers={"Origin": "https://example.invalid"})
        self.assertNotIn("Access-Control-Allow-Origin", denied)

    async def test_parallel_generation_is_bounded(self):
        self.mode = "timeout"
        pending = asyncio.create_task(self.request("/api/chat", {"question": "first"}))
        for _ in range(100):
            if self.captured:
                break
            await asyncio.sleep(.01)
        self.assertIsNotNone(self.captured)
        status, data, _ = await self.request("/api/chat", {"question": "second"})
        self.assertEqual((status, data["error"]), (429, "model_busy"))
        await pending


class ConfigurationTests(unittest.TestCase):
    def test_invalid_configuration(self):
        for url in ("file:///tmp/model", "http://user:password@localhost/v1", "http://localhost/v1?key=secret"):
            with self.assertRaises(ValueError):
                Settings(base_url=url)
        with self.assertRaises(ValueError):
            Settings(timeout=0)

    def test_secret_excluded_from_repr(self):
        self.assertNotIn("secret-value", repr(Settings(api_key="secret-value")))


if __name__ == "__main__":
    unittest.main()
