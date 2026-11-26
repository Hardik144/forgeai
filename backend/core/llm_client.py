"""OpenAI-compatible LLM client with strict timeouts, retry, latency/usage telemetry, and honest fallback reporting."""

from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import httpx

from backend.core.config import Settings, get_settings
from backend.core.logging_config import get_logger

logger = get_logger("forgeai.llm")


@dataclass
class ProviderTelemetryState:
    """Thread-safe telemetry tracking real LLM invocations vs deterministic fallback."""

    last_successful_request_at: str | None = None
    last_error: str | None = None
    last_latency_ms: float | None = None
    last_usage: dict[str, Any] = field(default_factory=dict)
    cumulative_usage: dict[str, int] = field(
        default_factory=lambda: {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
    )
    last_call_succeeded: bool | None = None
    total_requests: int = 0
    total_llm_success: int = 0
    total_fallback_calls: int = 0


_TELEMETRY_LOCK = threading.Lock()
_TELEMETRY = ProviderTelemetryState()


def reset_provider_telemetry() -> None:
    global _TELEMETRY
    with _TELEMETRY_LOCK:
        _TELEMETRY = ProviderTelemetryState()


def record_llm_success(latency_ms: float, usage: dict[str, Any] | None = None) -> None:
    with _TELEMETRY_LOCK:
        _TELEMETRY.total_requests += 1
        _TELEMETRY.total_llm_success += 1
        _TELEMETRY.last_call_succeeded = True
        _TELEMETRY.last_successful_request_at = datetime.now(timezone.utc).isoformat()
        _TELEMETRY.last_latency_ms = round(latency_ms, 2)
        u = usage or {}
        _TELEMETRY.last_usage = dict(u)
        _TELEMETRY.cumulative_usage["prompt_tokens"] += int(u.get("prompt_tokens", 0) or 0)
        _TELEMETRY.cumulative_usage["completion_tokens"] += int(u.get("completion_tokens", 0) or 0)
        _TELEMETRY.cumulative_usage["total_tokens"] += int(u.get("total_tokens", 0) or 0)
        _TELEMETRY.last_error = None


def record_llm_fallback(reason: str, error: str = "") -> None:
    with _TELEMETRY_LOCK:
        _TELEMETRY.total_requests += 1
        _TELEMETRY.total_fallback_calls += 1
        _TELEMETRY.last_call_succeeded = False
        if error:
            _TELEMETRY.last_error = error
        elif not _TELEMETRY.last_error:
            _TELEMETRY.last_error = reason


def get_provider_telemetry() -> dict[str, Any]:
    with _TELEMETRY_LOCK:
        return {
            "last_successful_request": _TELEMETRY.last_successful_request_at,
            "last_error": _TELEMETRY.last_error,
            "last_latency_ms": _TELEMETRY.last_latency_ms,
            "last_usage": dict(_TELEMETRY.last_usage),
            "cumulative_usage": dict(_TELEMETRY.cumulative_usage),
            "last_call_succeeded": _TELEMETRY.last_call_succeeded,
            "total_requests": _TELEMETRY.total_requests,
            "total_llm_success": _TELEMETRY.total_llm_success,
            "total_fallback_calls": _TELEMETRY.total_fallback_calls,
        }


@dataclass
class LLMCompletionResult:
    """Result from an LLM completion or explicit deterministic fallback signal."""

    ok: bool
    content: str = ""
    parsed_json: Any = None
    execution_mode: str = "deterministic_fallback"
    model: str = ""
    fallback_reason: str = ""
    error: str = ""
    latency_ms: float | None = None
    usage: dict[str, Any] = field(default_factory=dict)


class OpenAICompatibleClient:
    """Thin, reliable client for OpenAI-compatible chat completion APIs (including Ollama)."""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        provider: str = "openai_compatible",
        timeout_seconds: float = 30.0,
    ) -> None:
        self.api_key = api_key.strip()
        self.base_url = base_url.rstrip("/")
        self.model = model.strip()
        self.provider = provider
        self.timeout_seconds = timeout_seconds

    @property
    def is_configured(self) -> bool:
        if self.provider == "ollama":
            return bool(self.base_url and self.model)
        return bool(self.api_key and self.base_url and self.model)

    def unavailable_reason(self) -> str:
        if self.provider == "ollama":
            if not self.base_url or not self.model:
                return "Ollama base URL or model is not configured."
            return ""
        if not self.api_key:
            if self.provider == "gemini":
                return "GEMINI_API_KEY (or LLM_API_KEY) is not configured in environment; using deterministic fallback."
            return "LLM_API_KEY is not configured in environment; using deterministic fallback."
        if not self.base_url or not self.model:
            return "LLM_BASE_URL or LLM_MODEL is missing."
        return ""

    def check_connection(self, verify_completion: bool = True) -> dict[str, Any]:
        """
        Genuinely validate provider reachability, credentials, model availability, latency,
        and token usage without ever fabricating success or exposing API keys.
        """
        reason = self.unavailable_reason()
        if reason:
            record_llm_fallback(reason)
            return {
                "reachable": False,
                "configured_provider": self.provider,
                "active_provider": "none",
                "execution_mode": "deterministic_fallback",
                "model": self.model,
                "latency_ms": None,
                "usage": {},
                "detail": reason,
            }

        if verify_completion:
            url = f"{self.base_url}/chat/completions"
            headers: dict[str, str] = {"Content-Type": "application/json"}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            candidate_models = [self.model]
            if self.provider == "gemini":
                for fallback_model in ("gemini-3.7-flash", "gemini-3.5-flash-lite"):
                    if fallback_model not in candidate_models:
                        candidate_models.append(fallback_model)

            start = time.perf_counter()
            last_err = ""
            last_latency = None
            for model_name in candidate_models:
                payload = {
                    "model": model_name,
                    "messages": [{"role": "user", "content": "Reply with OK"}],
                    "temperature": 0.0,
                    "max_tokens": 8,
                }
                try:
                    with httpx.Client(timeout=min(self.timeout_seconds, 8.0)) as client:
                        resp = client.post(url, headers=headers, json=payload)
                    last_latency = round((time.perf_counter() - start) * 1000.0, 2)
                    if resp.status_code < 400:
                        data = resp.json()
                        choices = data.get("choices") or []
                        if choices:
                            usage = data.get("usage") or {}
                            record_llm_success(latency_ms=last_latency, usage=usage)
                            return {
                                "reachable": True,
                                "configured_provider": self.provider,
                                "active_provider": self.provider,
                                "execution_mode": "live_llm",
                                "model": model_name,
                                "latency_ms": last_latency,
                                "usage": usage,
                                "detail": f"Verified live completion with {self.provider} ({model_name})",
                            }
                    last_err = _format_http_error(resp.status_code, resp.text)
                    if resp.status_code not in {429, 500, 502, 503, 504}:
                        break
                except (httpx.TimeoutException, httpx.RequestError, ValueError) as exc:
                    last_latency = round((time.perf_counter() - start) * 1000.0, 2)
                    last_err = f"{type(exc).__name__}: {exc}"

            record_llm_fallback(f"Connection test failed ({last_err})", error=last_err)
            return {
                "reachable": False,
                "configured_provider": self.provider,
                "active_provider": "none",
                "execution_mode": "deterministic_fallback",
                "model": self.model,
                "latency_ms": last_latency,
                "usage": {},
                "detail": last_err,
            }

        url = f"{self.base_url}/models"
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        start = time.perf_counter()
        try:
            with httpx.Client(timeout=min(self.timeout_seconds, 5.0)) as client:
                resp = client.get(url, headers=headers)
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            if resp.status_code < 400:
                return {
                    "reachable": True,
                    "configured_provider": self.provider,
                    "active_provider": self.provider,
                    "execution_mode": "live_llm",
                    "model": self.model,
                    "latency_ms": latency_ms,
                    "usage": {},
                    "detail": f"Connected to {self.provider} ({self.model})",
                }
            err = f"HTTP {resp.status_code} from {self.base_url}/models"
            record_llm_fallback(err, error=err)
            return {
                "reachable": False,
                "configured_provider": self.provider,
                "active_provider": "none",
                "execution_mode": "deterministic_fallback",
                "model": self.model,
                "latency_ms": latency_ms,
                "usage": {},
                "detail": err,
            }
        except (httpx.TimeoutException, httpx.RequestError) as exc:
            err = f"{type(exc).__name__}: {exc}"
            record_llm_fallback(err, error=err)
            return {
                "reachable": False,
                "configured_provider": self.provider,
                "active_provider": "none",
                "execution_mode": "deterministic_fallback",
                "model": self.model,
                "latency_ms": None,
                "usage": {},
                "detail": err,
            }

    def chat_completion(
        self,
        messages: list[dict[str, str]],
        temperature: float = 0.2,
        max_tokens: int = 1600,
        expect_json: bool = False,
    ) -> LLMCompletionResult:
        reason = self.unavailable_reason()
        if reason:
            record_llm_fallback(reason)
            return LLMCompletionResult(
                ok=False,
                execution_mode="deterministic_fallback",
                model=self.model,
                fallback_reason=reason,
            )

        url = f"{self.base_url}/chat/completions"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if expect_json and self.provider != "ollama":
            payload["response_format"] = {"type": "json_object"}

        last_error = ""
        start = time.perf_counter()
        candidate_models = [self.model]
        if self.provider == "gemini":
            for fallback_model in ("gemini-3.7-flash", "gemini-3.5-flash-lite"):
                if fallback_model not in candidate_models:
                    candidate_models.append(fallback_model)

        for model_name in candidate_models:
            payload["model"] = model_name
            for attempt in range(2):
                try:
                    with httpx.Client(timeout=self.timeout_seconds) as client:
                        resp = client.post(url, headers=headers, json=payload)
                    if resp.status_code in {429, 500, 502, 503, 504}:
                        last_error = _format_http_error(resp.status_code, resp.text)
                        if attempt == 0 and resp.status_code != 429:
                            time.sleep(0.8)
                            continue
                        break
                    if resp.status_code >= 400:
                        last_error = _format_http_error(resp.status_code, resp.text)
                        break
                    data = resp.json()
                    choices = data.get("choices") or []
                    if not choices:
                        last_error = "LLM response contained no choices."
                        break
                    content = (choices[0].get("message") or {}).get("content", "").strip()
                    parsed = _extract_json(content) if expect_json else None
                    if expect_json and parsed is None:
                        last_error = "Expected JSON from LLM but could not parse response."
                        break
                    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
                    usage = data.get("usage") or {}
                    record_llm_success(latency_ms=latency_ms, usage=usage)
                    logger.info("LLM call succeeded model=%s latency_ms=%.2f usage=%s", model_name, latency_ms, usage)
                    return LLMCompletionResult(
                        ok=True,
                        content=content,
                        parsed_json=parsed,
                        execution_mode="llm",
                        model=model_name,
                        latency_ms=latency_ms,
                        usage=usage,
                    )
                except (httpx.TimeoutException, httpx.RequestError, ValueError) as exc:
                    last_error = f"{type(exc).__name__}: {exc}"
                    if attempt == 0:
                        time.sleep(0.5)
                        continue
                    break

        reason_msg = f"LLM provider unreachable or returned invalid response ({last_error}); using deterministic fallback."
        record_llm_fallback(reason_msg, error=last_error)
        logger.warning("LLM request fell back to deterministic mode (%s): %s", self.model, last_error)
        return LLMCompletionResult(
            ok=False,
            execution_mode="deterministic_fallback",
            model=self.model,
            fallback_reason=reason_msg,
            error=last_error,
        )


def _format_http_error(status_code: int, body: str) -> str:
    """Extract a concise human-readable message from JSON error payloads."""
    try:
        parsed = json.loads(body)
        if isinstance(parsed, list) and parsed:
            parsed = parsed[0]
        if isinstance(parsed, dict):
            err = parsed.get("error")
            if isinstance(err, dict) and err.get("message"):
                msg = str(err["message"]).strip().splitlines()[0]
                return f"HTTP {status_code}: {msg}"
            if parsed.get("message"):
                return f"HTTP {status_code}: {str(parsed['message']).strip()}"
    except (ValueError, TypeError):
        pass
    compact = " ".join((body or "").split())
    return f"HTTP {status_code}: {compact[:220]}"


def _extract_json(text: str) -> Any:
    if not text:
        return None
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```(?:json)?\s*", "", stripped)
        stripped = re.sub(r"\s*```$", "", stripped)
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        match = re.search(r"(\{[\s\S]*\}|\[[\s\S]*\])", stripped)
        if match:
            try:
                return json.loads(match.group(1))
            except json.JSONDecodeError:
                return None
    return None


def get_primary_llm_client(settings: Settings | None = None) -> OpenAICompatibleClient:
    s = settings or get_settings()
    if s.llm_provider == "ollama":
        return OpenAICompatibleClient(
            api_key="ollama",
            base_url=s.ollama_base_url,
            model=s.ollama_model,
            provider="ollama",
            timeout_seconds=s.llm_timeout_seconds,
        )
    return OpenAICompatibleClient(
        api_key=s.llm_api_key,
        base_url=s.llm_base_url,
        model=s.llm_model,
        provider=s.llm_provider,
        timeout_seconds=s.llm_timeout_seconds,
    )


def get_judge_llm_client(settings: Settings | None = None) -> OpenAICompatibleClient:
    """Prefer independent judge LLM credentials/model when configured to reduce self-preference bias."""
    s = settings or get_settings()
    if s.judge_llm_provider == "ollama":
        return OpenAICompatibleClient(
            api_key="ollama",
            base_url=s.judge_llm_base_url or s.ollama_base_url,
            model=s.judge_llm_model or s.ollama_model,
            provider="ollama",
            timeout_seconds=s.llm_timeout_seconds,
        )
    if s.judge_llm_api_key or s.judge_llm_model:
        return OpenAICompatibleClient(
            api_key=s.judge_llm_api_key or s.llm_api_key,
            base_url=s.judge_llm_base_url or s.llm_base_url,
            model=s.judge_llm_model or s.llm_model,
            provider=s.judge_llm_provider or s.llm_provider,
            timeout_seconds=s.llm_timeout_seconds,
        )
    return get_primary_llm_client(s)
