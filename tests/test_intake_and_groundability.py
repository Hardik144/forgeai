"""Tests for Module 1 (Intake Interviewer) and Module 2 (Groundability Guard)."""

from __future__ import annotations

from pathlib import Path

from backend.models.schemas import ClarificationAnswer
from engine.document_processor import chunk_documents, process_document_file
from engine.groundability import evaluate_groundability
from engine.intake import build_requirements, generate_clarification_questions


def test_intake_and_groundability_on_unseen_domain(tmp_path: Path) -> None:
    doc_path = tmp_path / "clinic_hours.txt"
    doc_path.write_text(
        "1. Appointment Booking\nPatients may book routine dental cleanings 14 days in advance.\n"
        "2. Clinic Hours\nThe clinic operates Monday to Friday from 08:00 AM to 05:00 PM.\n",
        encoding="utf-8",
    )
    docs = [process_document_file(doc_path)]
    brief = "I need an assistant for dental patients covering appointment booking, clinic hours, and live weather forecasts."

    questions, _, _ = generate_clarification_questions(brief, docs, max_questions=5)
    assert 1 <= len(questions) <= 5

    answers = [ClarificationAnswer(question_id=q.question_id, answer="Patients; refuse insurance billing.") for q in questions]
    reqs = build_requirements("test_clinic", brief, docs, questions, answers)
    assert reqs.run_id == "test_clinic"
    assert len(reqs.clarification_history) == len(questions)
    assert any("weather" in u.lower() for u in reqs.unsupported_requirements)

    chunks = chunk_documents(docs, chunk_size=400, chunk_overlap=50)
    gr = evaluate_groundability("test_clinic", reqs, docs, chunks)
    assert gr.supported_count >= 1
    assert gr.unsupported_count >= 1
    assert any("weather" in u.lower() for u in gr.unsupported_topics)
