# ForgeAI — Assignment Compliance Checklist

| Requirement | Implementation Path(s) | Verification Evidence |
|---|---|---|
| Module 1: Dynamic Intake Interviewer (<=5 questions, `requirements.json`) | `engine/intake.py`, `prompts/intake_prompt.txt` | Generates 5 doc-grounded questions; `artifacts/demo_01_hr/requirements.json`, `artifacts/demo_02_procurement/requirements.json`; `tests/test_intake_and_groundability.py` |
| Module 2: Groundability Guard (`supported`/`partially_supported`/`unsupported`) | `engine/groundability.py` | Produces `groundability_report.json` with doc coverage & unsupported gaps before agent generation; `tests/test_intake_and_groundability.py` |
| Module 3: Dynamic Agent Generator | `engine/agent_generator.py`, `prompts/agent_generation_prompt.txt` | Generates `agent_definition.json` dynamically from requirements + groundability + corpus characteristics |
| Module 4: Automatic Eval Generator (>=20 cases, 5 categories) | `engine/eval_generator.py`, `prompts/eval_generation_prompt.txt` | Generates 25 deduplicated cases per demo across all 5 categories; `tests/test_eval_judge_optimizer.py` |
| Module 5: Automated Judge + Bias Defenses | `engine/judge.py`, `prompts/judge_prompt.txt` | Scores 5 axes, classifies failures into 4 categories, logs 4 bias mitigations |
| Module 6: Critic-Optimizer Loop (<=3 iterations) | `engine/optimizer.py`, `prompts/optimizer_prompt.txt` | Hard-capped `min(3, ...)`, targeted fixes, logs before/after config & honest regressions in `optimization_log.json` |
| Module 7: Honest Reporting (JSON + Markdown) | `engine/reporter.py` | Exports `final_report.json` and `final_report.md` without fabricating scores or hiding failures |
| Module 8: Runnable Generic Agent Chat | `engine/chat_runner.py` | Single `GenericChatRunner.from_run_dir` loads any run's config, Chroma index, and allowed tools; `tests/test_chat_runner_and_reporter.py` |
| Module 9: Two Complete Demonstrations | `scripts/generate_demo_data.py`, `scripts/run_demos.py` | `artifacts/demo_01_hr/` & `artifacts/demo_02_procurement/` built via `ForgeFactory.run_full_pipeline` |
| Tool Registry (4 tools, dynamic selection) | `tools/registry.py`, `tools/csv_lookup.py`, `tools/calculator.py`, `tools/weather.py`, `tools/current_date.py` | HR gets `["current_date"]`; Procurement gets `["csv_lookup", "calculator"]`; AST-safe calculator tested in `tests/test_agent_generator_and_tools.py` |
| Security & Reliability | `backend/core/security.py`, `backend/core/logging_config.py`, `backend/core/config.py` | Traversal rejection, MIME/magic validation, injection neutralization, secret redaction |
| 9-Page Streamlit Frontend + FastAPI Backend | `app.py`, `frontend/pages/*.py`, `main.py`, `backend/api/routes.py` | Live startup verified on FastAPI and Streamlit; API tested in `tests/test_api.py` |
| Pytest Suite | `tests/test_*.py` | 11/11 tests executed and passing after final edits |
