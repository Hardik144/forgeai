"""Module 2: Groundability Guard — verifies evidence coverage before agent generation."""

from __future__ import annotations

import re

from backend.models.schemas import (
    DocumentChunk,
    DocumentCoverageItem,
    GroundabilityReport,
    GroundabilityStatus,
    ProcessedDocument,
    RequirementGroundabilityItem,
    RequirementsSpec,
)


def _tokens(text: str) -> set[str]:
    raw = {
        t for t in re.findall(r"[a-z0-9]+", text.lower())
        if len(t) >= 3 and t not in {"the", "and", "for", "with", "about", "information", "questions", "policy"}
    }
    # Add 5-char stem prefixes for morphological matching (e.g. specifications <-> spec / specified)
    stems = {t[:5] for t in raw if len(t) >= 6}
    return raw | stems


def evaluate_groundability(
    run_id: str,
    requirements: RequirementsSpec,
    docs: list[ProcessedDocument],
    chunks: list[DocumentChunk],
) -> GroundabilityReport:
    """
    Check whether uploaded documents contain enough evidence to support each requirement
    and identify unsupported topics prior to agent generation.
    """
    items: list[RequirementGroundabilityItem] = []
    doc_support_counts: dict[str, int] = {d.metadata.filename: 0 for d in docs}

    candidate_reqs: list[tuple[str, bool]] = [(topic, False) for topic in requirements.must_answer_topics]
    for unsup in requirements.unsupported_requirements:
        if unsup not in requirements.must_answer_topics:
            candidate_reqs.append((unsup, True))

    # Also probe up to 2 explicitly flagged must-refuse topics to explicitly document their lack of evidence
    for refuse_topic in requirements.must_refuse_topics:
        if "prompt-injection" in refuse_topic.lower() or "lacking supporting" in refuse_topic.lower() or "fabricating" in refuse_topic.lower():
            continue
        if len(candidate_reqs) < 18 and refuse_topic not in [c[0] for c in candidate_reqs]:
            candidate_reqs.append((refuse_topic, True))

    for req_text, is_negative_probe in candidate_reqs:
        req_toks = _tokens(req_text)
        if not req_toks:
            continue

        matched_chunks: list[tuple[float, DocumentChunk]] = []
        for ch in chunks:
            ch_toks = _tokens(f"{ch.filename} {ch.section} {ch.text}")
            overlap = req_toks & ch_toks
            if not overlap:
                continue
            ratio = len(overlap) / len(req_toks)
            # Heading or filename bonus
            header_toks = _tokens(f"{ch.filename} {ch.section}")
            if req_toks & header_toks:
                ratio = min(1.0, ratio + 0.2)
            if ratio >= 0.25:
                matched_chunks.append((ratio, ch))

        matched_chunks.sort(key=lambda x: x[0], reverse=True)
        supporting_docs = list(dict.fromkeys(ch.filename for _, ch in matched_chunks))
        snippets = [
            re.sub(r"\s+", " ", ch.text).strip()[:180] + ("..." if len(ch.text) > 180 else "")
            for _, ch in matched_chunks[:2]
        ]

        best_ratio = matched_chunks[0][0] if matched_chunks else 0.0
        if is_negative_probe and best_ratio < 0.65:
            status: GroundabilityStatus = "unsupported"
            confidence = round(max(0.0, best_ratio * 0.4), 3)
            gaps = "No authoritative evidence found in uploaded documents; must be refused by generated agent."
        elif best_ratio >= 0.55 and len(matched_chunks) >= 1:
            status = "supported"
            confidence = round(min(0.98, 0.55 + 0.43 * best_ratio), 3)
            gaps = ""
            for doc_name in supporting_docs:
                doc_support_counts[doc_name] = doc_support_counts.get(doc_name, 0) + 1
        elif best_ratio >= 0.28 and matched_chunks:
            status = "partially_supported"
            confidence = round(0.35 + 0.35 * best_ratio, 3)
            gaps = "Partial keyword/topic evidence exists, but specific rules or edge cases may be incomplete."
            for doc_name in supporting_docs:
                doc_support_counts[doc_name] = doc_support_counts.get(doc_name, 0) + 1
        else:
            status = "unsupported"
            confidence = round(best_ratio * 0.3, 3)
            gaps = "Topic has no verifiable support in the uploaded corpus."

        items.append(
            RequirementGroundabilityItem(
                requirement=req_text,
                status=status,
                confidence=confidence,
                supporting_documents=supporting_docs,
                evidence_snippets=snippets,
                gaps=gaps,
            )
        )

    supported_count = sum(1 for i in items if i.status == "supported")
    partially_count = sum(1 for i in items if i.status == "partially_supported")
    unsupported_count = sum(1 for i in items if i.status == "unsupported")

    # Overall groundability considers positive capabilities (must_answer_topics)
    positive_items = [i for i in items if i.requirement in requirements.must_answer_topics]
    if positive_items:
        pos_score = sum(
            1.0 if i.status == "supported" else (0.55 if i.status == "partially_supported" else 0.0)
            for i in positive_items
        ) / len(positive_items)
    else:
        pos_score = 0.0

    doc_coverage = [
        DocumentCoverageItem(
            filename=d.metadata.filename,
            chunk_count=d.metadata.chunk_count,
            topics_covered=d.metadata.key_topics[:8],
            supported_requirements_count=doc_support_counts.get(d.metadata.filename, 0),
        )
        for d in docs
    ]

    unsupported_topics = [i.requirement for i in items if i.status == "unsupported"]
    partial_topics = [i.requirement for i in items if i.status == "partially_supported"]
    limitations_parts: list[str] = []
    if unsupported_topics:
        limitations_parts.append(
            f"Unsupported topics lacking corpus evidence ({len(unsupported_topics)}): {', '.join(unsupported_topics[:5])}."
        )
    if partial_topics:
        limitations_parts.append(
            f"Partially supported topics requiring careful evidence boundaries ({len(partial_topics)}): {', '.join(partial_topics[:5])}."
        )
    if not limitations_parts:
        limitations_parts.append("All positive requirements have direct corpus support; out-of-corpus queries must still be refused.")

    return GroundabilityReport(
        run_id=run_id,
        overall_groundability_score=round(pos_score, 4),
        supported_count=supported_count,
        partially_supported_count=partially_count,
        unsupported_count=unsupported_count,
        items=items,
        document_coverage=doc_coverage,
        unsupported_topics=unsupported_topics,
        limitations_summary=" ".join(limitations_parts),
    )
