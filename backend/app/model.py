import asyncio
import json
import time

import aiohttp

from .config import Settings

# Keep the two attempts together below the browser's 130 s deadline.
# A separate model-list probe uses up to 5 s before generation starts.
GENERATION_BUDGET_SECONDS = 122
TIMEOUT_BACKOFF_SECONDS = 0.5
MAX_RESPONSE_BYTES = 2_000_000
SYSTEM_PROMPT = (
    "You are AEGIS, a local AI demonstration. You have no database, document retrieval, "
    "or execution tools. Do not claim to have queried business data or performed actions."
)


class ModelError(Exception):
    # Carry a stable code to FastAPI so a raw provider response never reaches the UI.
    def __init__(self, code: str, status: int = 503):
        super().__init__(code)
        self.code, self.status = code, status
        self.retried = False


class ModelAdapter:
    """Bounded HTTP calls; never execute tools or return provider errors verbatim."""

    # Share one lock per API process. Keep it through the retry so a second
    # question cannot take the model while the first request is waiting.
    def __init__(self, settings: Settings):
        self.settings = settings
        self.busy = asyncio.Lock()

    # Make exactly one HTTP call. Read in chunks so even a huge provider reply
    # can be rejected before loading the entire response into memory.
    async def request(self, method: str, path: str, payload=None, probe=False):
        timeout = aiohttp.ClientTimeout(total=5 if probe else self.settings.timeout)
        headers = {"Authorization": f"Bearer {self.settings.api_key}"} if self.settings.api_key else {}
        try:
            async with aiohttp.ClientSession(timeout=timeout, headers=headers, trust_env=False) as client:
                async with client.request(method, self.settings.base_url.rstrip("/") + path, json=payload, allow_redirects=False) as response:
                    if response.status in (408, 504):
                        raise ModelError("model_timeout", 504)
                    if response.status >= 300:
                        raise ModelError("model_http_error", 502)
                    raw = bytearray()
                    async for chunk in response.content.iter_chunked(65536):
                        raw.extend(chunk)
                        if len(raw) > MAX_RESPONSE_BYTES:
                            raise ModelError("model_response_too_large", 502)
                    return json.loads(raw)
        except asyncio.TimeoutError as exc:
            raise ModelError("model_timeout", 504) from exc
        except aiohttp.ClientError as exc:
            raise ModelError("model_unavailable") from exc
        except (ValueError, UnicodeError) as exc:
            raise ModelError("invalid_model_response", 502) from exc

    # Validate the model catalog before reading IDs. A broken catalog should
    # produce a provider error rather than an incorrect "model missing" warning.
    async def models(self):
        data = await self.request("GET", "/models", probe=True)
        if not isinstance(data, dict) or not isinstance(data.get("data"), list):
            raise ModelError("invalid_model_response", 502)
        if any(not isinstance(item, dict) or not isinstance(item.get("id"), str) for item in data["data"]):
            raise ModelError("invalid_model_response", 502)
        return [item["id"] for item in data["data"]]

    # Check availability without generating text. Probes never retry, so the
    # dashboard can report a missing model promptly even during an outage.
    async def ready(self):
        if not self.settings.model:
            raise ModelError("model_not_configured")
        if self.settings.model not in await self.models():
            raise ModelError("configured_model_not_available")

    # Build a fresh payload for each attempt. Keep the original question intact
    # and never send a partial or oversized provider response back as context.
    def _payload(self, question: str, max_tokens: int, retry_reason: str | None):
        system = SYSTEM_PROMPT
        if retry_reason == "model_timeout":
            system += " Answer directly and briefly. Omit introductions and examples."
        elif retry_reason in ("model_response_too_large", "model_output_truncated"):
            # A byte overflow warrants a smaller output allowance. For a token
            # cutoff, leave room to finish and ask for a much shorter answer.
            if retry_reason == "model_response_too_large":
                max_tokens = max(1, max_tokens // 2)
            # A concrete target works better than "be concise" on small local
            # models. This is a hint, not a token conversion or a hard word cap.
            word_target = max(1, max_tokens // 4)
            system += (
                " Your previous answer exceeded the output limit. Write a shorter answer."
                f" Give ONLY the main result in at most {word_target} words."
                " Skip all examples, background, formatting and explanations. Finish within this limit."
            )
        # This Qwen template can spend its whole allowance before answering.
        if self.settings.model == "qwen/qwen3-4b":
            question += "\n/no_think"
        return {
            "model": self.settings.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": question},
            ],
            "max_tokens": max_tokens, "stream": False, "temperature": 0.2,
        }

    # Validate each attempt before treating it as a success. A length cutoff
    # can come with plausible-looking text, so check it before reading content.
    @staticmethod
    def _answer(data) -> str:
        try:
            choice = data["choices"][0]
            if choice.get("finish_reason") == "length":
                raise ModelError("model_output_truncated", 502)
            answer = choice["message"]["content"]
            if not isinstance(answer, str) or not answer.strip():
                raise ValueError("Empty answer")
            return answer.strip()
        except (KeyError, IndexError, TypeError, ValueError, AttributeError) as exc:
            raise ModelError("invalid_model_response", 502) from exc

    # Own all generation retries here. After the catalog check, make at most
    # two generation calls, even when the second failure has a different cause.
    async def chat(self, question: str, max_tokens: int):
        if self.busy.locked():
            raise ModelError("model_busy", 429)
        async with self.busy:
            await self.ready()
            started = time.perf_counter()
            retry_reason = None
            try:
                async with asyncio.timeout(GENERATION_BUDGET_SECONDS):
                    for attempt in (1, 2):
                        payload = self._payload(question, max_tokens, retry_reason)
                        try:
                            data = await self.request("POST", "/chat/completions", payload)
                            answer = self._answer(data)
                            break
                        except ModelError as exc:
                            exc.retried = attempt == 2
                            if exc.retried or exc.code not in (
                                "model_timeout", "model_response_too_large", "model_output_truncated"
                            ):
                                raise
                            if exc.code == "model_timeout":
                                await asyncio.sleep(TIMEOUT_BACKOFF_SECONDS)
                            retry_reason = exc.code
            except TimeoutError as exc:
                error = ModelError("model_timeout", 504)
                error.retried = retry_reason is not None
                raise error from exc
            return {
                "answer": answer, "model": self.settings.model, "source": "local_model",
                "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                "retried": retry_reason is not None,
            }
