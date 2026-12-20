import asyncio
import json
import time
import aiohttp

from .config import Settings


class ModelError(Exception):
    def __init__(self, code: str, status: int = 503):
        self.code, self.status = code, status
        super().__init__(code)


class ModelAdapter:
    """Bounded HTTP calls; never execute tools or return provider errors verbatim."""

    def __init__(self, settings: Settings):
        self.settings = settings
        self.busy = asyncio.Lock()

    async def request(self, method: str, path: str, payload=None, probe=False):
        timeout = aiohttp.ClientTimeout(total=5 if probe else self.settings.timeout)
        headers = {"Authorization": f"Bearer {self.settings.api_key}"} if self.settings.api_key else {}
        try:
            async with aiohttp.ClientSession(timeout=timeout, headers=headers, trust_env=False) as client:
                async with client.request(method, self.settings.base_url.rstrip("/") + path, json=payload, allow_redirects=False) as response:
                    if response.status >= 300:
                        raise ModelError("model_http_error", 502)
                    raw = bytearray()
                    async for chunk in response.content.iter_chunked(65536):
                        raw.extend(chunk)
                        if len(raw) > 2_000_000:
                            raise ModelError("model_response_too_large", 502)
                    return json.loads(raw)
        except asyncio.TimeoutError as exc:
            raise ModelError("model_timeout", 504) from exc
        except aiohttp.ClientError as exc:
            raise ModelError("model_unavailable") from exc
        except (ValueError, UnicodeError) as exc:
            raise ModelError("invalid_model_response", 502) from exc

    async def models(self):
        data = await self.request("GET", "/models", probe=True)
        if not isinstance(data, dict) or not isinstance(data.get("data"), list):
            raise ModelError("invalid_model_response", 502)
        if any(not isinstance(item, dict) or not isinstance(item.get("id"), str) for item in data["data"]):
            raise ModelError("invalid_model_response", 502)
        return [item["id"] for item in data["data"]]

    async def ready(self):
        if not self.settings.model:
            raise ModelError("model_not_configured")
        if self.settings.model not in await self.models():
            raise ModelError("configured_model_not_available")

    async def chat(self, question: str, max_tokens: int):
        if self.busy.locked():
            raise ModelError("model_busy", 429)
        async with self.busy:
            await self.ready()
            # This Qwen template can spend the whole local budget before answering.
            if self.settings.model == "qwen/qwen3-4b":
                question += "\n/no_think"
            started = time.perf_counter()
            data = await self.request("POST", "/chat/completions", {
                "model": self.settings.model,
                "messages": [
                    {"role": "system", "content": "You are AEGIS, a local AI demonstration. You have no database, document retrieval, or execution tools. Do not claim to have queried business data or performed actions."},
                    {"role": "user", "content": question},
                ],
                "max_tokens": max_tokens, "stream": False, "temperature": 0.2,
            })
            try:
                choice = data["choices"][0]
                if choice.get("finish_reason") == "length":
                    raise ModelError("model_output_truncated", 502)
                answer = choice["message"]["content"]
                if not isinstance(answer, str) or not answer.strip():
                    raise ValueError("Empty answer")
            except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
                raise ModelError("invalid_model_response", 502) from exc
            return {"answer": answer.strip(), "model": self.settings.model,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 2), "source": "local_model"}
