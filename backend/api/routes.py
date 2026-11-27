"""FastAPI HTTP endpoints for ForgeAI."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from backend.core.config import get_safe_config_summary
from backend.core.security import SecurityValidationError
from backend.models.schemas import ChatRequest, ChatResponse
from backend.services.run_service import get_run_service

router = APIRouter()


class ClarifyPayload(BaseModel):
    answers: list[dict[str, str]] = Field(default_factory=list)
    additional_restricted_topics: list[str] = Field(default_factory=list)


class BuildAgentPayload(BaseModel):
    additional_restricted_topics: list[str] = Field(default_factory=list)


class EvaluatePayload(BaseModel):
    max_iterations: int | None = Field(default=None, ge=1, le=3)
    acceptance_threshold: float | None = Field(default=None, ge=0.1, le=1.0)


@router.get("/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "ForgeAI",
        "config": get_safe_config_summary(),
    }


@router.get("/api/tools")
def list_tools() -> dict[str, Any]:
    service = get_run_service()
    return {"tools": service.list_tools()}


@router.get("/api/dashboard")
def get_dashboard() -> dict[str, Any]:
    return get_run_service().get_dashboard_metrics()


@router.get("/api/runs")
def list_runs() -> dict[str, Any]:
    return {"runs": get_run_service().list_runs()}


@router.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict[str, Any]:
    try:
        return get_run_service().load_run(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/runs")
async def create_run(
    brief: str = Form(...),
    run_id: str | None = Form(default=None),
    files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    service = get_run_service()
    file_tuples: list[tuple[str, bytes]] = []
    for f in files:
        content = await f.read()
        file_tuples.append((f.filename or "uploaded.txt", content))
    try:
        return service.create_run(brief=brief, files=file_tuples, run_id=run_id)
    except (SecurityValidationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/runs/{run_id}/requirements")
def generate_requirements(run_id: str, payload: ClarifyPayload) -> dict[str, Any]:
    try:
        return get_run_service().generate_requirements_and_groundability(
            run_id=run_id,
            answers=payload.answers,
            additional_restricted_topics=payload.additional_restricted_topics,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/runs/{run_id}/build-agent")
def build_agent(run_id: str, payload: BuildAgentPayload | None = None) -> dict[str, Any]:
    p = payload or BuildAgentPayload()
    try:
        return get_run_service().build_agent_from_requirements(
            run_id=run_id,
            additional_restricted_topics=p.additional_restricted_topics,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/runs/{run_id}/clarify")
def clarify_and_build(run_id: str, payload: ClarifyPayload) -> dict[str, Any]:
    try:
        return get_run_service().clarify_and_build(run_id=run_id, answers=payload.answers)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/runs/{run_id}/evaluate")
def evaluate_and_optimize(run_id: str, payload: EvaluatePayload | None = None) -> dict[str, Any]:
    p = payload or EvaluatePayload()
    try:
        return get_run_service().evaluate_and_optimize(
            run_id=run_id,
            max_iterations=p.max_iterations,
            acceptance_threshold=p.acceptance_threshold,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/api/runs/{run_id}/chat", response_model=ChatResponse)
def chat_with_agent(run_id: str, payload: ChatRequest) -> ChatResponse:
    try:
        return get_run_service().chat(run_id=run_id, message=payload.message)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/runs/{run_id}/artifact/{filename}")
def get_artifact(run_id: str, filename: str) -> PlainTextResponse:
    try:
        content = get_run_service().get_artifact_content(run_id=run_id, filename=filename)
        media = "text/markdown" if filename.endswith(".md") else "application/json"
        return PlainTextResponse(content, media_type=media)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/api/runs/{run_id}/report/{fmt}")
def get_report(run_id: str, fmt: str) -> Any:
    if fmt.lower() not in {"json", "md"}:
        raise HTTPException(status_code=400, detail="Report format must be 'json' or 'md'.")
    try:
        content = get_run_service().get_report(run_id=run_id, fmt=fmt)
        if fmt.lower() == "md":
            return PlainTextResponse(content, media_type="text/markdown")
        return PlainTextResponse(content, media_type="application/json")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
