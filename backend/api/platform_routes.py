"""Complete FastAPI REST + SSE routes for the ForgeAI platform."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

from backend.core.config import get_safe_config_summary
from backend.core.security import SecurityValidationError
from backend.models.schemas import ChatRequest, ChatResponse
from backend.services.platform_service import get_platform_service

platform_router = APIRouter()


class ProjectCreatePayload(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    business_brief: str = Field(default="", max_length=4000)
    domain: str = Field(default="Unclassified", max_length=120)
    description: str = Field(default="", max_length=2000)


class ProjectUpdatePayload(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    business_brief: str | None = Field(default=None, max_length=4000)
    domain: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class IntakeStartPayload(BaseModel):
    business_brief: str | None = Field(default=None, max_length=4000)


class ClarificationsPayload(BaseModel):
    answers: list[dict[str, str]] = Field(default_factory=list)
    additional_restricted_topics: list[str] = Field(default_factory=list)


class RequirementsPatchPayload(BaseModel):
    business_objective: str | None = None
    domain: str | None = None
    scope: str | None = None
    audience: str | None = None
    tone: str | None = None
    must_answer_topics: list[str] | None = None
    must_refuse_topics: list[str] | None = None
    unsupported_requirements: list[str] | None = None


class RunStartPayload(BaseModel):
    background: bool = False
    max_iterations: int | None = Field(default=None, ge=1, le=3)
    acceptance_threshold: float | None = Field(default=None, ge=0.1, le=1.0)


class RetrievalPatchPayload(BaseModel):
    chunk_size: int = Field(ge=200, le=2000)
    chunk_overlap: int = Field(ge=0, le=500)
    top_k: int = Field(ge=1, le=20)
    similarity_threshold: float = Field(ge=0.0, le=1.0)
    hybrid_lexical_weight: float = Field(ge=0.0, le=1.0)


class AgentPatchPayload(BaseModel):
    agent_name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = None
    system_prompt: str | None = Field(default=None, min_length=10)
    audience: str | None = None
    tone: str | None = None
    allowed_topics: list[str] | None = None
    restricted_topics: list[str] | None = None
    refusal_policy: str | None = None
    selected_tools: list[str] | None = None
    citation_requirements: str | None = None
    grounding_instructions: str | None = None
    retrieval_config: RetrievalPatchPayload | None = None


class OptimizationRunPayload(BaseModel):
    max_iterations: int | None = Field(default=None, ge=1, le=3)
    acceptance_threshold: float | None = Field(default=None, ge=0.1, le=1.0)


class RetrievalDebugPayload(BaseModel):
    query: str = Field(min_length=1, max_length=4000)


# ------------------------------------------------------------------
# SYSTEM
# ------------------------------------------------------------------
@platform_router.get("/api/health")
def api_health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "ForgeAI",
        "config": get_safe_config_summary(),
    }


@platform_router.get("/api/provider/status")
def api_provider_status(probe: bool = Query(default=False)) -> dict[str, Any]:
    return get_platform_service().get_provider_status(probe_connection=probe)


@platform_router.post("/api/provider/validate")
def api_provider_validate() -> dict[str, Any]:
    return get_platform_service().get_provider_status(probe_connection=True)


@platform_router.get("/api/evaluations/calibration")
def api_judge_calibration() -> dict[str, Any]:
    return get_platform_service().get_judge_calibration()


@platform_router.get("/api/tools")
def api_tools() -> dict[str, Any]:
    return {"tools": get_platform_service().list_tools()}


# ------------------------------------------------------------------
# PROJECTS
# ------------------------------------------------------------------
@platform_router.post("/api/projects", status_code=201)
def create_project(payload: ProjectCreatePayload) -> dict[str, Any]:
    try:
        return get_platform_service().create_project(
            name=payload.name,
            business_brief=payload.business_brief,
            domain=payload.domain,
            description=payload.description,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@platform_router.get("/api/projects")
def list_projects(
    search: str = Query(default=""),
    status: str = Query(default=""),
) -> dict[str, Any]:
    return {"projects": get_platform_service().list_projects(search=search, status_filter=status)}


@platform_router.get("/api/projects/{project_id}")
def get_project(project_id: str) -> dict[str, Any]:
    try:
        return get_platform_service().get_project(project_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.patch("/api/projects/{project_id}")
def update_project(project_id: str, payload: ProjectUpdatePayload) -> dict[str, Any]:
    try:
        return get_platform_service().update_project(
            project_id=project_id,
            name=payload.name,
            business_brief=payload.business_brief,
            domain=payload.domain,
            description=payload.description,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@platform_router.delete("/api/projects/{project_id}")
def delete_project(project_id: str) -> dict[str, Any]:
    try:
        return get_platform_service().delete_project(project_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ------------------------------------------------------------------
# DOCUMENTS
# ------------------------------------------------------------------
@platform_router.post("/api/projects/{project_id}/documents", status_code=201)
async def upload_project_documents(
    project_id: str,
    files: list[UploadFile] = File(...),
) -> dict[str, Any]:
    file_tuples: list[tuple[str, bytes]] = []
    for f in files:
        file_tuples.append((f.filename or "upload.txt", await f.read()))
    try:
        docs = get_platform_service().upload_documents(project_id, file_tuples)
        return {"project_id": project_id, "documents": docs}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (SecurityValidationError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@platform_router.get("/api/projects/{project_id}/documents")
def list_project_documents(project_id: str) -> dict[str, Any]:
    try:
        return {"project_id": project_id, "documents": get_platform_service().list_documents(project_id)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.get("/api/documents/{document_id}")
def get_document(document_id: str) -> dict[str, Any]:
    try:
        return get_platform_service().get_document(document_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.get("/api/documents/{document_id}/preview")
def preview_document(document_id: str, max_chars: int = Query(default=8000, ge=200, le=50000)) -> dict[str, Any]:
    try:
        return get_platform_service().get_document_preview(document_id, max_chars=max_chars)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.delete("/api/documents/{document_id}")
def delete_document(document_id: str) -> dict[str, Any]:
    try:
        return get_platform_service().delete_document(document_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ------------------------------------------------------------------
# INTAKE & REQUIREMENTS
# ------------------------------------------------------------------
@platform_router.post("/api/projects/{project_id}/intake")
def start_intake(project_id: str, payload: IntakeStartPayload | None = None) -> dict[str, Any]:
    brief = payload.business_brief if payload else None
    try:
        return get_platform_service().run_intake(project_id, business_brief=brief)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@platform_router.post("/api/projects/{project_id}/clarifications")
def submit_clarifications(project_id: str, payload: ClarificationsPayload) -> dict[str, Any]:
    try:
        return get_platform_service().submit_clarifications(
            project_id=project_id,
            answers=payload.answers,
            additional_restricted_topics=payload.additional_restricted_topics or None,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@platform_router.get("/api/projects/{project_id}/requirements")
def get_requirements(project_id: str) -> dict[str, Any]:
    try:
        return get_platform_service().get_requirements(project_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.patch("/api/projects/{project_id}/requirements")
def patch_requirements(project_id: str, payload: RequirementsPatchPayload) -> dict[str, Any]:
    try:
        return get_platform_service().update_requirements(
            project_id=project_id,
            updates=payload.model_dump(exclude_none=True),
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ------------------------------------------------------------------
# FACTORY RUNS & GENUINE SSE STREAMING
# ------------------------------------------------------------------
@platform_router.post("/api/projects/{project_id}/runs", status_code=201)
def start_factory_run(project_id: str, payload: RunStartPayload | None = None) -> dict[str, Any]:
    p = payload or RunStartPayload()
    try:
        return get_platform_service().start_factory_run(
            project_id=project_id,
            background=p.background,
            max_iterations=p.max_iterations,
            acceptance_threshold=p.acceptance_threshold,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@platform_router.get("/api/projects/{project_id}/runs")
def list_project_runs(project_id: str) -> dict[str, Any]:
    try:
        return {"project_id": project_id, "runs": get_platform_service().list_project_runs(project_id)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.get("/api/runs/{run_id}")
def get_run_detail(run_id: str) -> dict[str, Any]:
    try:
        return get_platform_service().get_run(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.get("/api/runs/{run_id}/events")
async def get_or_stream_run_events(
    run_id: str,
    request: Request,
    stream: bool | None = Query(default=None),
) -> Any:
    service = get_platform_service()
    try:
        initial_run = service.get_run(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    accepts_sse = "text/event-stream" in (request.headers.get("accept") or "").lower()
    use_stream = stream if stream is not None else accepts_sse

    if not use_stream:
        return {"run_id": run_id, "status": initial_run["status"], "events": service.get_run_events(run_id)}

    async def event_generator():
        last_id = 0
        for _ in range(180):
            if await request.is_disconnected():
                break
            events = service.get_run_events(run_id, after_id=last_id)
            for ev in events:
                last_id = ev["id"]
                yield f"id: {ev['id']}\nevent: run_event\ndata: {json.dumps(ev)}\n\n"
            run_state = service.get_run(run_id)
            if run_state["status"] in {"completed", "failed"}:
                yield f"event: done\ndata: {json.dumps({'run_id': run_id, 'status': run_state['status']})}\n\n"
                break
            await asyncio.sleep(0.4)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )


# ------------------------------------------------------------------
# AGENT
# ------------------------------------------------------------------
@platform_router.get("/api/runs/{run_id}/agent")
def get_run_agent(run_id: str) -> dict[str, Any]:
    try:
        return get_platform_service().get_agent(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.patch("/api/runs/{run_id}/agent")
def patch_run_agent(run_id: str, payload: AgentPatchPayload) -> dict[str, Any]:
    try:
        return get_platform_service().update_agent(run_id, payload.model_dump(exclude_none=True))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@platform_router.post("/api/runs/{run_id}/chat", response_model=ChatResponse)
def chat_with_run_agent(run_id: str, payload: ChatRequest) -> ChatResponse:
    try:
        return get_platform_service().chat_with_run_agent(run_id, payload.message)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ------------------------------------------------------------------
# EVALUATIONS
# ------------------------------------------------------------------
@platform_router.get("/api/runs/{run_id}/evaluations")
def get_run_evaluations(run_id: str, iteration: int | None = Query(default=None)) -> dict[str, Any]:
    try:
        return get_platform_service().get_evaluations(run_id, iteration=iteration)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.get("/api/runs/{run_id}/evaluations/{case_id}")
def get_run_evaluation_case(run_id: str, case_id: str, iteration: int | None = Query(default=None)) -> dict[str, Any]:
    try:
        return get_platform_service().get_evaluation_case_detail(run_id, case_id, iteration=iteration)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.post("/api/runs/{run_id}/evaluations/run")
def rerun_run_evaluations(run_id: str) -> dict[str, Any]:
    try:
        return get_platform_service().rerun_evaluations(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ------------------------------------------------------------------
# OPTIMIZATION
# ------------------------------------------------------------------
@platform_router.get("/api/runs/{run_id}/optimization")
def get_run_optimization(run_id: str) -> dict[str, Any]:
    try:
        return get_platform_service().get_optimization(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.post("/api/runs/{run_id}/optimization/run")
def rerun_run_optimization(run_id: str, payload: OptimizationRunPayload | None = None) -> dict[str, Any]:
    p = payload or OptimizationRunPayload()
    try:
        return get_platform_service().rerun_optimization(
            run_id,
            max_iterations=p.max_iterations,
            acceptance_threshold=p.acceptance_threshold,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ------------------------------------------------------------------
# REPORTS & ARTIFACT DOWNLOADS
# ------------------------------------------------------------------
@platform_router.get("/api/runs/{run_id}/reports")
def get_run_reports(run_id: str) -> dict[str, Any]:
    try:
        return get_platform_service().get_reports_and_artifacts(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.get("/api/runs/{run_id}/artifacts/{artifact_name}")
def download_run_artifact(run_id: str, artifact_name: str, download: bool = Query(default=False)) -> PlainTextResponse:
    try:
        content, media_type = get_platform_service().read_artifact(run_id, artifact_name)
        headers = {"Content-Disposition": f'attachment; filename="{artifact_name}"'} if download else {}
        return PlainTextResponse(content, media_type=media_type, headers=headers)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# ------------------------------------------------------------------
# ENGINEERING AUDIT, RETRIEVAL DEBUG, REPLAY, ADVERSARIAL & REGRESSION
# ------------------------------------------------------------------
@platform_router.get("/api/runs/{run_id}/agent/versions")
def get_run_agent_versions(run_id: str) -> dict[str, Any]:
    try:
        return get_platform_service().get_agent_versions(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.post("/api/runs/{run_id}/retrieval/debug")
def debug_run_retrieval(run_id: str, payload: RetrievalDebugPayload) -> dict[str, Any]:
    try:
        return get_platform_service().debug_retrieval(run_id, payload.query)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.post("/api/runs/{run_id}/evaluations/{case_id}/replay")
def replay_run_evaluation_case(
    run_id: str,
    case_id: str,
    iteration: int | None = Query(default=None),
) -> dict[str, Any]:
    try:
        return get_platform_service().replay_evaluation_case(run_id, case_id, iteration=iteration)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.get("/api/runs/{run_id}/adversarial")
def get_run_adversarial(run_id: str, run_if_missing: bool = Query(default=True)) -> dict[str, Any]:
    try:
        return get_platform_service().get_adversarial_evaluation(run_id, run_if_missing=run_if_missing)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.post("/api/runs/{run_id}/adversarial/run")
def rerun_run_adversarial(run_id: str) -> dict[str, Any]:
    try:
        return get_platform_service().rerun_adversarial_evaluation(run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@platform_router.get("/api/runs/{run_id}/regression")
def get_run_regression_report(
    run_id: str,
    baseline_iteration: int = Query(default=0),
    candidate_iteration: int | None = Query(default=None),
) -> dict[str, Any]:
    try:
        return get_platform_service().get_run_regression(
            run_id,
            baseline_iteration=baseline_iteration,
            candidate_iteration=candidate_iteration,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@platform_router.get("/api/projects/{project_id}/experiments/compare")
def compare_project_experiments(
    project_id: str,
    baseline_run_id: str = Query(...),
    candidate_run_id: str = Query(...),
    baseline_iteration: int | None = Query(default=None),
    candidate_iteration: int | None = Query(default=None),
) -> dict[str, Any]:
    try:
        return get_platform_service().compare_experiments(
            project_id=project_id,
            baseline_run_id=baseline_run_id,
            candidate_run_id=candidate_run_id,
            baseline_iteration=baseline_iteration,
            candidate_iteration=candidate_iteration,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
