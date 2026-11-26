"""Centralized configuration for ForgeAI loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


def _as_int(value: str | None, default: int) -> int:
    try:
        return int(value) if value is not None and value.strip() != "" else default
    except ValueError:
        return default


def _as_float(value: str | None, default: float) -> float:
    try:
        return float(value) if value is not None and value.strip() != "" else default
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    """Application settings sourced exclusively from environment variables."""

    base_dir: Path = BASE_DIR
    storage_dir: Path = field(default_factory=lambda: Path(os.getenv("FORGEAI_STORAGE_DIR", str(BASE_DIR / "storage"))))
    artifacts_dir: Path = field(default_factory=lambda: Path(os.getenv("ARTIFACTS_DIR", str(BASE_DIR / "artifacts"))))
    demo_data_dir: Path = field(default_factory=lambda: Path(os.getenv("DEMO_DATA_DIR", str(BASE_DIR / "demo_data"))))
    prompts_dir: Path = field(default_factory=lambda: Path(os.getenv("PROMPTS_DIR", str(BASE_DIR / "prompts"))))

    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "gemini").strip())
    llm_api_key: str = field(
        default_factory=lambda: (
            os.getenv("LLM_API_KEY")
            or (os.getenv("GEMINI_API_KEY") if os.getenv("LLM_PROVIDER", "gemini").strip() == "gemini" else "")
            or ""
        ).strip()
    )
    llm_base_url: str = field(
        default_factory=lambda: os.getenv(
            "LLM_BASE_URL",
            "https://generativelanguage.googleapis.com/v1beta/openai",
        ).rstrip("/")
    )
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "gemini-3.8-flash").strip())
    llm_timeout_seconds: float = field(default_factory=lambda: _as_float(os.getenv("LLM_TIMEOUT_SECONDS"), 30.0))

    judge_llm_provider: str = field(default_factory=lambda: os.getenv("JUDGE_LLM_PROVIDER", "").strip())
    judge_llm_api_key: str = field(default_factory=lambda: os.getenv("JUDGE_LLM_API_KEY", "").strip())
    judge_llm_base_url: str = field(default_factory=lambda: os.getenv("JUDGE_LLM_BASE_URL", "").strip().rstrip("/"))
    judge_llm_model: str = field(default_factory=lambda: os.getenv("JUDGE_LLM_MODEL", "").strip())

    ollama_base_url: str = field(default_factory=lambda: os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1").rstrip("/"))
    ollama_model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "llama3.2").strip())

    embedding_backend: str = field(default_factory=lambda: os.getenv("EMBEDDING_BACKEND", "auto").strip().lower())
    embedding_model: str = field(default_factory=lambda: os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2").strip())

    max_file_size_mb: int = field(default_factory=lambda: _as_int(os.getenv("MAX_FILE_SIZE_MB"), 15))
    allowed_extensions: frozenset[str] = frozenset({".pdf", ".csv", ".txt", ".md", ".json"})

    max_optimization_iterations: int = field(
        default_factory=lambda: min(3, max(1, _as_int(os.getenv("MAX_OPTIMIZATION_ITERATIONS"), 3)))
    )
    acceptance_score_threshold: float = field(
        default_factory=lambda: _as_float(os.getenv("ACCEPTANCE_SCORE_THRESHOLD"), 0.85)
    )
    backend_url: str = field(default_factory=lambda: os.getenv("FORGEAI_BACKEND_URL", "http://127.0.0.1:8000").rstrip("/"))


def get_settings() -> Settings:
    """Return fresh settings reflecting current environment variables."""
    settings = Settings()
    settings.artifacts_dir.mkdir(parents=True, exist_ok=True)
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    return settings


def mask_secret(secret: str) -> str:
    """Mask API credentials for safe UI and diagnostic display."""
    if not secret:
        return "not_configured"
    if len(secret) <= 8:
        return "***"
    return f"{secret[:3]}...{secret[-3:]}"


def get_safe_config_summary() -> dict[str, Any]:
    """Return non-sensitive runtime configuration summary distinguishing configured vs active AI."""
    s = get_settings()
    if s.llm_provider == "ollama":
        configured_model = s.ollama_model
        active_provider = "ollama" if bool(s.ollama_base_url and s.ollama_model) else "none"
        actual_llm = bool(s.ollama_base_url and s.ollama_model)
        fallback_reason = "" if actual_llm else "OLLAMA_BASE_URL or OLLAMA_MODEL is not configured."
    else:
        configured_model = s.llm_model
        has_key = bool(s.llm_api_key)
        active_provider = s.llm_provider if has_key else "none"
        actual_llm = has_key
        fallback_reason = (
            ""
            if has_key
            else (
                "GEMINI_API_KEY (or LLM_API_KEY) is not configured in environment; running deterministic fallback."
                if s.llm_provider == "gemini"
                else "LLM_API_KEY is not configured in environment; running deterministic fallback."
            )
        )

    return {
        "configured_provider": s.llm_provider,
        "configured_model": configured_model,
        "active_provider": active_provider,
        "actual_llm_execution": actual_llm,
        "execution_mode": "live_llm" if actual_llm else "deterministic_fallback",
        "fallback_reason": fallback_reason,
        "llm_provider": s.llm_provider,
        "llm_model": configured_model,
        "llm_base_url": s.llm_base_url,
        "llm_api_key_status": "configured" if bool(s.llm_api_key) else "not_configured",
        "llm_api_key_masked": mask_secret(s.llm_api_key),
        "judge_llm_configured": bool(s.judge_llm_api_key or s.judge_llm_model or s.judge_llm_provider == "ollama"),
        "judge_llm_provider": s.judge_llm_provider or s.llm_provider,
        "judge_llm_model": s.judge_llm_model or configured_model,
        "ollama_base_url": s.ollama_base_url,
        "ollama_model": s.ollama_model,
        "embedding_backend": s.embedding_backend,
        "max_file_size_mb": s.max_file_size_mb,
        "max_optimization_iterations": s.max_optimization_iterations,
        "acceptance_score_threshold": s.acceptance_score_threshold,
    }
