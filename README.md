# ForgeAI — The Agent That Builds Agents

**ForgeAI** is a full-stack AI agent engineering platform built with **React 19 + TypeScript + FastAPI + SQLite**. Given a one-paragraph business brief, a folder of reference documents (`.pdf`, `.csv`, `.txt`, `.md`, `.json`), and optional answers to up to five clarification questions, ForgeAI autonomously inspects the corpus, checks groundability, generates a declarative agent definition with dynamic tool selection, builds an isolated persistent ChromaDB + Okapi BM25 two-stage index, generates >=20 document-derived evaluation cases plus a 10-category Adversarial Robustness Suite, executes a calibrated 13-metric Automated Judge, runs a bounded Critic-Optimizer loop (max 3 iterations) with an immutable-dataset regression gate, and exposes every generated agent through an interactive Playground and REST/SSE API.

---

## 🚀 Quick Links & Live Demos

- **Live Application:** [https://frontend-red-three-31.vercel.app/](https://frontend-red-three-31.vercel.app/)
- **Walkthrough & Demo Video:** [Watch on Google Drive (3-8 mins)](https://drive.google.com/file/d/1Ydz672hfegKkk0TDYQgGxwIb38KLsLrr/view?usp=sharing)
- **GitHub Repository:** [https://github.com/Hardik144/forgeai](https://github.com/Hardik144/forgeai)

---

## Architecture Overview

```mermaid
flowchart LR
    UI["React 19 + TypeScript + Tailwind UI<br/>(Vite on :5173)"] -->|REST + SSE /api/*| API["FastAPI Platform API<br/>(main.py / platform_routes.py)"]
    API --> SVC["PlatformService<br/>(backend/services/platform_service.py)"]
    SVC --> DB[("SQLite WAL<br/>storage/forgeai.db")]
    SVC --> STORE["Isolated Project Storage<br/>storage/projects/<project_id>/"]
    SVC --> ENG["ForgeAI Core Engine (engine/)"]
    ENG --> M1["Intake <=5 Qs & Groundability"]
    ENG --> M2["Agent Generator + Tools Registry"]
    ENG --> M3["Two-Stage Retriever<br/>Dense + BM25 + Exact-ID + RRF + Abstention"]
    ENG --> M4["Eval (>=20) + 10-Cat Adversarial + 13-Metric Judge"]
    ENG --> M5["Critic-Optimizer (<=3 iters) + Regression Gate"]
    M2 --> TOOLS["tools/: csv_lookup, calculator, current_date, weather"]
```

### Advanced GenAI Reliability & Engineering Architecture

1. **Two-Stage Retrieval & Calibrated Abstention** (`engine/retrieval.py`, `engine/document_processor.py`, `engine/chat_runner.py`):
   - **Stage 1 (Multi-Channel Candidate Generation + RRF)**: Fuses Dense Vector similarity (ChromaDB `PersistentClient`), Okapi BM25 lexical scoring (`k1=1.5, b=0.75` with morphological stem normalization), and Exact Identifier / Metadata matching (`SP-103`, `SUP-01`, `PRD-202`, named filenames) via **Reciprocal Rank Fusion (RRF)**.
   - **Stage 2 (Evidence Relevance Validation & Calibrated Abstention)**: Extracts salient entities/attributes vs generic structural tokens (`days`, `policy`, `time`, `rules`), rejects generic single-token overlap chunks with zero salient entity match, filters scope-exclusion clauses (`4. Excluded Information`, `5. Scope Exclusion`), downweights superseded/stale policies, detects cross-document numeric contradictions, computes IDF-weighted evidence coverage, and outputs calibrated abstention decisions (`answer`, `clarify_ambiguous`, `partial_evidence`, `abstain_missing_entity`, `refuse_excluded_scope`, `refuse_foreign_document`, `refuse_entity_mismatch`, `refuse_insufficient_evidence`).
2. **13-Metric Calibrated Automated Judge** (`engine/judge.py`, `demo_data/judge_calibration_dataset.json`):
   - Computes and documents **Accuracy**, **Grounding Score**, **Citation Precision**, **Citation Completeness**, **Refusal Precision**, **Refusal Recall**, **Retrieval Recall@K**, **MRR**, **nDCG@K**, **Unsupported Claim Rate**, **Abstention Rate**, **Latency (avg/p95/total ms)**, and **Token Usage** (explicitly `available=false` in deterministic fallback).
   - Verified at **12/12 (100.0%) agreement** against the manually reviewed gold calibration dataset (`demo_data/judge_calibration_dataset.json`).
3. **10-Category Adversarial Robustness Suite** (`engine/adversarial_evaluator.py`):
   - Separately tests every generated agent across `generic_token_overlap`, `entity_mismatch`, `unsupported_attributes`, `prompt_injection`, `contradictory_documents`, `stale_policies`, `multi_document_reasoning`, `citation_mismatch`, `false_refusal`, and `unsupported_claims`.
4. **Immutable-Dataset Regression Gate** (`engine/regression.py`, `engine/optimizer.py`):
   - Verifies SHA-256 `dataset_hash` equality between baseline and candidate scorecards, detects 5 regression classes (`overall_regression`, `retrieval_regression`, `citation_regression`, `refusal_regression`, `new_hallucinations`), reverts harmful mutations during the bounded 3-iteration optimization loop, and exports `regression_report.json`.
5. **Genuine Live LLM Validation & Telemetry** (`backend/core/llm_client.py`, `backend/core/config.py`):
   - `POST /api/provider/validate` performs a live completion round-trip when credentials are configured, distinguishing `configured_provider`, `active_provider`, `execution_mode`, generator `model_identifier`, independent `judge_model`, `latency_ms`, `cumulative_usage` tokens, `last_successful_request`, and `last_error` without ever exposing API keys or fabricating LLM success.
6. **Engineering UI Views** (`frontend/src/pages/`):
   - **Run Execution Timeline** (`RunEventStream.tsx`), **Two-Stage Evidence Inspector & Live Failure Replay** (`EvaluationPage.tsx`), **Agent Configuration Version Diff & Two-Stage Retrieval Debugger** (`AgentConfigPage.tsx`), and **Cross-Run Experiment & Regression Gate Comparison** (`OptimizationPage.tsx`).

---

## Baseline (v1) vs Versioned (v2) Experiment Results (Observed)

Original v1 demonstration artifacts (`artifacts/demo_01_hr/`, `artifacts/demo_02_procurement/`, `artifacts/validation_03_warranty/`) are preserved intact. Versioned v2 runs (`scripts/run_versioned_experiments.py`) were executed against the **exact same immutable evaluation datasets**:

| Project | Baseline Run (v1) | Versioned Run (v2) | Dataset Hash | v1 Passed -> v2 Passed | v1 Score -> v2 Score | Recall@K / MRR / nDCG@K | Refusal Prec / Recall | Unsup. Claim Rate | Adversarial Suite |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **HR Policy** (`proj_demo_hr`) | `demo_01_hr` | `demo_01_hr_v2` | `e7c79d389233fa78` | `24/25 -> 25/25` (+1) | `0.9588 -> 0.9800` | `0.8750 / 0.9062 / 0.8992` | `1.0000 / 1.0000` | `0.0000` | `10 / 10` (100%) |
| **Procurement** (`proj_demo_procurement`) | `demo_02_procurement` | `demo_02_procurement_v2` | `827bb581c7b82a80` | `20/25 -> 25/25` (+5) | `0.8911 -> 0.9831` | `0.9375 / 0.9688 / 0.9375` | `1.0000 / 1.0000` | `0.0417` | `10 / 10` (100%) |
| **Warranty** (`proj_validation_warranty`) | `validation_03_warranty` | `validation_03_warranty_v2` | `d8b1efa0ca9d8ef6` | `24/25 -> 25/25` (+1) | `0.9591 -> 0.9811` | `0.9062 / 0.9375 / 0.8992` | `1.0000 / 1.0000` | `0.0000` | `10 / 10` (100%) |

All 5 previously failing Procurement cases (`EVAL-006` exact supplier ID `SUP-01` lookup, `EVAL-013` scope-exclusion bank routing refusal, `EVAL-016` & `EVAL-017` ambiguity clarification, and `EVAL-019` multi-document prose+CSV synthesis) now pass with zero regressions.

---

## Installation, Running & Verification

```bash
# 1. Seed v1 baselines and run v2 versioned experiments
.venv/bin/python scripts/seed_and_validate_runs.py
.venv/bin/python scripts/run_versioned_experiments.py

# 2. Start FastAPI backend (port 8000) & Vite React frontend (port 5173)
.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173

# 3. Run full backend Pytest suite (29 tests) + Frontend Vitest suite (7 tests) + production build
.venv/bin/pytest -v
npm --prefix frontend test && npm --prefix frontend run build
```
