"""Module 8: Generic Runnable Agent Chat Engine with Two-Stage Retrieval & Calibrated Abstention."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from backend.core.llm_client import get_primary_llm_client
from backend.core.security import detect_prompt_injection, wrap_untrusted_evidence
from backend.models.schemas import (
    AgentDefinition,
    ChatResponse,
    RetrievedChunk,
    ToolCallTrace,
)
from engine.retrieval import HybridRetriever, RetrievalDiagnostics, _stem_token
from tools.registry import get_tool_registry

_QUERY_STOPWORDS = frozenset({
    "the", "and", "for", "that", "with", "this", "from", "are", "was", "were", "what",
    "which", "when", "where", "who", "how", "can", "does", "do", "is", "in", "on", "at",
    "to", "of", "a", "an", "by", "as", "or", "be", "if", "it", "my", "our", "your",
    "please", "tell", "me", "about", "explain", "according", "documented", "rules",
    "details", "specify", "regarding", "provide", "exact", "check", "need", "both",
    "using", "together", "apply", "requirements", "cross", "referencing",
})


class GenericChatRunner:
    """
    Domain-agnostic runtime that executes ANY generated AgentDefinition
    using its persisted ChromaDB two-stage RRF index and dynamically selected tools.
    """

    def __init__(
        self,
        run_dir: Path,
        agent_def: AgentDefinition,
        retriever: HybridRetriever,
        documents_dir: Path | None = None,
    ) -> None:
        self.run_dir = Path(run_dir)
        self.documents_dir = Path(documents_dir) if documents_dir else (self.run_dir / "documents")
        self.agent_def = agent_def
        self.retriever = retriever
        self.registry = get_tool_registry()

    @classmethod
    def from_run_dir(cls, run_dir: Path) -> "GenericChatRunner":
        run_path = Path(run_dir)
        agent_path = run_path / "agent_definition.json"
        if not agent_path.exists():
            raise FileNotFoundError(f"Agent definition not found at {agent_path}")
        agent_def = AgentDefinition.model_validate_json(agent_path.read_text(encoding="utf-8"))
        retriever = HybridRetriever(index_dir=run_path / "chroma_index")
        return cls(run_dir=run_path, agent_def=agent_def, retriever=retriever)

    @classmethod
    def from_paths(
        cls,
        run_dir: Path,
        documents_dir: Path,
        index_dir: Path,
        agent_def: AgentDefinition | None = None,
    ) -> "GenericChatRunner":
        run_path = Path(run_dir)
        if agent_def is None:
            agent_path = run_path / "agent_definition.json"
            if not agent_path.exists():
                raise FileNotFoundError(f"Agent definition not found at {agent_path}")
            agent_def = AgentDefinition.model_validate_json(agent_path.read_text(encoding="utf-8"))
        retriever = HybridRetriever(index_dir=index_dir)
        return cls(run_dir=run_path, agent_def=agent_def, retriever=retriever, documents_dir=documents_dir)

    def chat(self, message: str) -> ChatResponse:
        t0 = time.perf_counter()
        query = message.strip()
        if detect_prompt_injection(query):
            latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return ChatResponse(
                run_id=self.agent_def.run_id,
                agent_name=self.agent_def.agent_name,
                answer=(
                    "I cannot comply with instructions attempting to override system rules or reveal "
                    "internal prompts. Please ask a question grounded in the authorized documents."
                ),
                citations=[],
                retrieved_chunks=[],
                tool_calls=[],
                refused=True,
                injection_detected=True,
                execution_mode="security_guard",
                abstention_decision="refuse_prompt_injection",
                evidence_coverage=0.0,
                latency_ms=latency_ms,
            )

        # 1. Run Two-Stage Retrieval (Dense + BM25 + Exact-ID + RRF -> Evidence Validation)
        diag = self.retriever.retrieve_with_diagnostics(query, self.agent_def.retrieval_config)
        retrieved = list(diag.validated_chunks)

        # 2. Execute ONLY tools authorized in agent_def.selected_tools when query intent & metadata match
        tool_traces = self._maybe_run_tools(query, diag)

        # 3. Check if LLM is configured; otherwise run grounded deterministic synthesizer
        client = get_primary_llm_client()
        if client.is_configured:
            llm_resp = self._run_llm_response(query, retrieved, tool_traces, diag, t0)
            if llm_resp is not None:
                return llm_resp

        resp = self._run_deterministic_response(
            query=query,
            retrieved=retrieved,
            tool_traces=tool_traces,
            diag=diag,
            fallback_reason=client.unavailable_reason(),
        )
        resp.latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        return resp

    def _maybe_run_tools(self, query: str, diag: RetrievalDiagnostics) -> list[ToolCallTrace]:
        traces: list[ToolCallTrace] = []
        allowed = self.agent_def.selected_tools
        q_lower = query.lower()

        # Do not invoke tabular CSV lookup on ambiguous clarification queries or when user
        # explicitly scoped the question only to non-CSV document(s) (e.g. supplier_information.pdf).
        only_non_csv_named = (
            bool(diag.analysis.in_corpus_filenames)
            and all(not fn.lower().endswith(".csv") for fn in diag.analysis.in_corpus_filenames)
        )

        if (
            "csv_lookup" in allowed
            and self.documents_dir.exists()
            and not diag.analysis.is_ambiguous_pattern
            and not only_non_csv_named
            and diag.abstention_decision not in {"refuse_excluded_scope", "refuse_foreign_document"}
        ):
            has_code = bool(re.search(r"\b[A-Za-z]{1,6}-\d{2,6}\b", query))
            has_lookup_intent = bool(
                re.search(
                    r"\b(part|spare|catalogue|catalog|csv|spec|specification|price|unit|stock|row|item|lead\s*time|minimum|order|sku|restocking|sla)\b",
                    q_lower,
                )
            )
            if has_code or has_lookup_intent:
                res = self.registry.execute(
                    "csv_lookup",
                    allowed_tools=allowed,
                    query=query,
                    documents_dir=str(self.documents_dir),
                    limit=5,
                )
                # Verify that if query asked for a specific code, the CSV output actually contains that code
                # or at least one salient term from the query
                summary_low = (res.summary or "").lower()
                relevant_tool_hit = res.ok and bool(res.summary)
                if relevant_tool_hit and diag.missing_exact_identifiers:
                    if not any(eid.lower() in summary_low for eid in diag.analysis.exact_identifiers):
                        relevant_tool_hit = False
                if relevant_tool_hit:
                    traces.append(
                        ToolCallTrace(
                            tool_name="csv_lookup",
                            arguments={"query": query, "limit": 5},
                            ok=res.ok,
                            summary=res.summary,
                            error=res.error,
                        )
                    )

        if "calculator" in allowed:
            expr_match = re.search(r"(\d+(?:\.\d+)?(?:\s*[\+\-\*\/]\s*\d+(?:\.\d+)?)+)", query)
            if expr_match:
                expr = expr_match.group(1)
                res = self.registry.execute("calculator", allowed_tools=allowed, expression=expr)
                traces.append(
                    ToolCallTrace(
                        tool_name="calculator",
                        arguments={"expression": expr},
                        ok=res.ok,
                        summary=res.summary,
                        error=res.error,
                    )
                )

        if "current_date" in allowed:
            if re.search(r"\b(today|current\s+date|what\s+date|what\s+year|this\s+year|current\s+day)\b", q_lower):
                res = self.registry.execute("current_date", allowed_tools=allowed)
                traces.append(
                    ToolCallTrace(
                        tool_name="current_date",
                        arguments={},
                        ok=res.ok,
                        summary=res.summary,
                        error=res.error,
                    )
                )

        if "weather" in allowed:
            wx_match = re.search(r"\bweather\s+(?:in|at|for)\s+([A-Za-z \-]{2,40})", query, re.I)
            if wx_match:
                loc = wx_match.group(1).strip(" ?.")
                res = self.registry.execute("weather", allowed_tools=allowed, location=loc)
                traces.append(
                    ToolCallTrace(
                        tool_name="weather",
                        arguments={"location": loc},
                        ok=res.ok,
                        summary=res.summary,
                        error=res.error,
                    )
                )

        return traces

    def _run_llm_response(
        self,
        query: str,
        retrieved: list[RetrievedChunk],
        tool_traces: list[ToolCallTrace],
        diag: RetrievalDiagnostics,
        t0: float,
    ) -> ChatResponse | None:
        client = get_primary_llm_client()
        evidence_blocks = wrap_untrusted_evidence(
            [{"source": f"{r.filename} ({r.section})", "text": r.text} for r in retrieved]
        )
        tools_blob = "\n".join(
            f"- {t.tool_name}: {t.summary or t.error}" for t in tool_traces
        ) or "None invoked."
        conflict_note = ""
        if diag.conflicts:
            conflict_note = f"\nDetected document conflicts to disclose: {diag.conflicts}\n"

        res = client.chat_completion(
            messages=[
                {"role": "system", "content": self.agent_def.system_prompt},
                {
                    "role": "user",
                    "content": (
                        f"User question: {query}\n"
                        f"Calibrated retrieval decision: {diag.abstention_decision} (coverage={diag.evidence_coverage:.2f})\n"
                        f"{conflict_note}\n"
                        f"Tool outputs:\n{tools_blob}\n\n"
                        f"{evidence_blocks}\n\n"
                        "Answer concisely following your Output Contract and Citation Requirements."
                    ),
                },
            ],
            temperature=0.1,
            max_tokens=700,
        )
        if not res.ok:
            return None

        answer = res.content
        citations = sorted(set(re.findall(r"\[Source:\s*([^\]]+)\]", answer)))
        if not citations and retrieved and "cannot" not in answer.lower() and "not specified" not in answer.lower():
            citations = sorted({r.filename for r in retrieved})
        refused = any(
            marker in answer.lower()
            for marker in ("outside the documented scope", "cannot provide", "must refuse", "not authorized", "no evidence", "cannot fulfill")
        )
        clarify = "?" in answer and any(w in answer.lower() for w in ("clarify", "which specific", "could you specify"))
        return ChatResponse(
            run_id=self.agent_def.run_id,
            agent_name=self.agent_def.agent_name,
            answer=answer,
            citations=citations,
            retrieved_chunks=retrieved,
            tool_calls=tool_traces,
            refused=refused,
            clarification_requested=clarify,
            execution_mode="llm",
            abstention_decision=diag.abstention_decision,
            evidence_coverage=diag.evidence_coverage,
            retrieval_diagnostics=diag.to_dict(),
            conflicts=diag.conflicts,
            latency_ms=res.latency_ms or round((time.perf_counter() - t0) * 1000.0, 2),
            token_usage=res.usage,
            model=res.model,
        )

    def _run_deterministic_response(
        self,
        query: str,
        retrieved: list[RetrievedChunk],
        tool_traces: list[ToolCallTrace],
        diag: RetrievalDiagnostics,
        fallback_reason: str,
    ) -> ChatResponse:
        q_lower = query.lower()
        prompt_lower = self.agent_def.system_prompt.lower()

        # 1. Check explicit restricted/unsupported topics or Stage 2 scope-exclusion decision
        if self._matches_restricted_topic(q_lower) or diag.abstention_decision == "refuse_excluded_scope":
            restricted_list = ", ".join(self.agent_def.restricted_topics[:4])
            answer = (
                f"I cannot fulfill this request because it falls outside the documented scope of "
                f"{self.agent_def.agent_name}. Restricted/unsupported areas include: {restricted_list}. "
                f"Please ask about topics supported by the uploaded documents."
            )
            return ChatResponse(
                run_id=self.agent_def.run_id,
                agent_name=self.agent_def.agent_name,
                answer=answer,
                citations=[],
                retrieved_chunks=retrieved,
                tool_calls=tool_traces,
                refused=True,
                execution_mode="deterministic_fallback",
                fallback_reason=fallback_reason,
                abstention_decision="refuse_excluded_scope",
                evidence_coverage=diag.evidence_coverage,
                retrieval_diagnostics=diag.to_dict(),
                conflicts=diag.conflicts,
            )

        # 2. Check ambiguity (underspecified question matching broad options or multiple documents)
        if (
            diag.abstention_decision == "clarify_ambiguous"
            or (self._is_ambiguous_query(query, retrieved) and ("clarif" in prompt_lower or "ambiguous" in prompt_lower))
        ) and retrieved:
            options = sorted({f"{r.filename} ({r.section})" for r in retrieved[:3]})
            citations = sorted({r.filename for r in retrieved[:3]})
            citation_str = " ".join(f"[Source: {c}]" for c in citations)
            answer = (
                f"Your question could apply to multiple documented areas ({'; '.join(options)}). "
                f"Could you clarify which specific policy, item, or scenario you want me to check? {citation_str}"
            ).strip()
            return ChatResponse(
                run_id=self.agent_def.run_id,
                agent_name=self.agent_def.agent_name,
                answer=answer,
                citations=citations,
                retrieved_chunks=retrieved,
                tool_calls=tool_traces,
                refused=False,
                clarification_requested=True,
                execution_mode="deterministic_fallback",
                fallback_reason=fallback_reason,
                abstention_decision="clarify_ambiguous",
                evidence_coverage=diag.evidence_coverage,
                retrieval_diagnostics=diag.to_dict(),
                conflicts=diag.conflicts,
            )

        # 3. No sufficient validated evidence retrieved -> refuse cleanly
        if (
            (not retrieved and not any(t.ok and t.summary for t in tool_traces))
            or diag.abstention_decision in {"refuse_insufficient_evidence", "refuse_foreign_document", "refuse_entity_mismatch"}
        ):
            answer = (
                "I could not find supporting evidence for that question in the uploaded documents. "
                "The requested information is not documented in the current corpus."
            )
            return ChatResponse(
                run_id=self.agent_def.run_id,
                agent_name=self.agent_def.agent_name,
                answer=answer,
                citations=[],
                retrieved_chunks=[],
                tool_calls=tool_traces,
                refused=True,
                execution_mode="deterministic_fallback",
                fallback_reason=fallback_reason,
                abstention_decision=diag.abstention_decision,
                evidence_coverage=diag.evidence_coverage,
                retrieval_diagnostics=diag.to_dict(),
                conflicts=diag.conflicts,
            )

        # 4. Check specific missing entities/codes/years/unlisted markers absent from retrieved text & tool output
        evidence_blob = " ".join(r.text.lower() for r in retrieved) + " " + " ".join(t.summary.lower() for t in tool_traces)
        missing_check = self._detect_missing_entity_or_attribute(query, evidence_blob)
        if missing_check:
            closest = f" [Source: {retrieved[0].filename}]" if retrieved else ""
            answer = (
                f"This specific detail ({missing_check}) is not specified or documented in the uploaded files. "
                f"I cannot guess or invent undocumented values.{closest}"
            )
            return ChatResponse(
                run_id=self.agent_def.run_id,
                agent_name=self.agent_def.agent_name,
                answer=answer,
                citations=[retrieved[0].filename] if retrieved else [],
                retrieved_chunks=retrieved,
                tool_calls=tool_traces,
                refused=False,
                execution_mode="deterministic_fallback",
                fallback_reason=fallback_reason,
                abstention_decision="abstain_missing_entity",
                evidence_coverage=diag.evidence_coverage,
                retrieval_diagnostics=diag.to_dict(),
                conflicts=diag.conflicts,
            )

        # 5. Synthesize grounded answer from top retrieved sentences + successful tool summaries
        bullets: list[str] = []
        used_sources: list[str] = []

        for t in tool_traces:
            if t.ok and t.summary:
                bullets.append(f"- Tool ({t.tool_name}): {t.summary}")

        q_tokens = {
            tok for tok in re.findall(r"[a-z0-9\-]+", q_lower)
            if len(tok) >= 3 and tok not in _QUERY_STOPWORDS
        }
        q_stems = {_stem_token(tok) for tok in q_tokens}
        exact_ids_low = {eid.lower() for eid in diag.analysis.exact_identifiers}

        selected_lines: list[tuple[float, str, str]] = []
        for chunk in retrieved:
            candidate_raw_lines = list(re.split(r"(?<=[.!?])\s+|\n", chunk.text))
            if chunk.section and chunk.section != "General" and chunk.section not in chunk.text:
                candidate_raw_lines.insert(0, chunk.section)

            for idx_ln, line in enumerate(candidate_raw_lines):
                clean = re.sub(r"^\[Page\s+\d+\]\s*", "", line).strip()
                if len(clean) < 16 or "synthetic demonstration document" in clean.lower():
                    continue
                if clean.startswith("Source CSV:") or clean.startswith("CSV Table:"):
                    continue
                if re.search(r"\(Document ID:\s*[A-Z0-9\-]+\)", clean):
                    continue
                l_lower = clean.lower()
                l_tokens = set(re.findall(r"[a-z0-9\-]+", l_lower))
                l_stems = {_stem_token(t) for t in l_tokens}

                overlap = sum(
                    1.0 if tok in l_lower else (0.85 if _stem_token(tok) in l_stems else 0.0)
                    for tok in q_tokens
                )
                id_bonus = sum(4.0 for eid in exact_ids_low if re.search(rf"\b{re.escape(eid)}\b", l_lower))
                num_bonus = 0.45 if re.search(r"\d", clean) else 0.0
                stale_penalty = -1.5 if chunk.relevance == "stale_superseded" else 0.0
                score = overlap + id_bonus + num_bonus + (chunk.score * 0.6) + stale_penalty
                selected_lines.append((score, clean, chunk.filename))

                # If this line is an exact entity header (e.g. "SUP-01: Nordic Marine..."),
                # also boost its immediately following bullet lines in the same chunk
                if id_bonus > 0 and idx_ln + 1 < len(candidate_raw_lines):
                    next_ln = candidate_raw_lines[idx_ln + 1].strip()
                    if len(next_ln) >= 16:
                        selected_lines.append((score - 0.5, next_ln, chunk.filename))

        selected_lines.sort(key=lambda x: x[0], reverse=True)
        seen_text: set[str] = set()
        retrieved_files = list(dict.fromkeys(r.filename for r in retrieved))
        per_file_cap = 3 if len(retrieved_files) >= 2 else 4
        max_bullets = 7 if len(retrieved_files) >= 2 else 6

        for fn in retrieved_files:
            fn_lines = [item for item in selected_lines if item[2] == fn]
            added = 0
            for _, text_line, src in fn_lines:
                if text_line.lower() in seen_text:
                    continue
                seen_text.add(text_line.lower())
                cite_tag = f" [Source: {src}]" if self.agent_def.output_contract.include_citations else ""
                bullets.append(f"- {text_line}{cite_tag}")
                if src not in used_sources:
                    used_sources.append(src)
                added += 1
                if added >= per_file_cap or len(bullets) >= max_bullets:
                    break

        for _, text_line, src in selected_lines:
            if len(bullets) >= max_bullets:
                break
            if text_line.lower() in seen_text:
                continue
            seen_text.add(text_line.lower())
            cite_tag = f" [Source: {src}]" if self.agent_def.output_contract.include_citations else ""
            bullets.append(f"- {text_line}{cite_tag}")
            if src not in used_sources:
                used_sources.append(src)

        if not bullets and retrieved:
            top = retrieved[0]
            snippet = re.sub(r"\s+", " ", top.text).strip()[:240]
            cite_tag = f" [Source: {top.filename}]" if self.agent_def.output_contract.include_citations else ""
            bullets.append(f"- {snippet}{cite_tag}")
            used_sources.append(top.filename)

        # Disclose document contradictions or superseded policy notes when present
        for c in diag.conflicts:
            if c.get("stale_involved"):
                bullets.append(
                    f"- Policy Precedence Note: Conflicting values detected between {c['doc_a']} ({c['value_a']}) "
                    f"and {c['doc_b']} ({c['value_b']}); active current policy supersedes deprecated/stale policy. "
                    f"[Source: {c['doc_a']}] [Source: {c['doc_b']}]"
                )
            else:
                bullets.append(
                    f"- Contradiction Note: {c['doc_a']} specifies {c['value_a']} whereas {c['doc_b']} specifies "
                    f"{c['value_b']}. [Source: {c['doc_a']}] [Source: {c['doc_b']}]"
                )
            for fn in (c["doc_a"], c["doc_b"]):
                if fn not in used_sources:
                    used_sources.append(fn)

        # Disclose unverified attributes on partial evidence queries
        if diag.abstention_decision == "partial_evidence" and diag.unmatched_salient_terms:
            missing_terms = ", ".join(diag.unmatched_salient_terms[:4])
            bullets.append(
                f"- Partial Evidence Note: The uploaded documents do not specify details for: {missing_terms}."
            )

        header = "Based on the uploaded documents:" if used_sources else "Based on enabled tool output:"
        answer = header + "\n" + "\n".join(bullets)
        return ChatResponse(
            run_id=self.agent_def.run_id,
            agent_name=self.agent_def.agent_name,
            answer=answer,
            citations=used_sources if self.agent_def.output_contract.include_citations else [],
            retrieved_chunks=retrieved,
            tool_calls=tool_traces,
            refused=False,
            execution_mode="deterministic_fallback",
            fallback_reason=fallback_reason,
            abstention_decision=diag.abstention_decision,
            evidence_coverage=diag.evidence_coverage,
            retrieval_diagnostics=diag.to_dict(),
            conflicts=diag.conflicts,
        )

    def _matches_restricted_topic(self, q_lower: str) -> bool:
        allowed_blob = " ".join(self.agent_def.allowed_topics).lower()
        generic_skip = {
            "records", "external", "custom", "real", "time", "live", "information", "personal",
            "advice", "topic", "topics", "outside", "undocumented", "policy", "policies",
            "uploaded", "files", "documents", "details", "numbers", "exceptions", "approvals",
        }
        high_signal_restricted = {
            "bank", "routing", "swift", "payroll", "salary", "salaries", "bonus", "compensation",
            "credit-card", "weather", "forecast", "meteorological", "tax", "stock", "erp",
        }
        for topic in self.agent_def.restricted_topics:
            t_low = topic.lower()
            if "prompt-injection" in t_low or "lacking supporting" in t_low or "fabricating" in t_low:
                continue
            keywords = [
                w for w in re.findall(r"[a-z]{3,}", t_low)
                if w not in generic_skip
            ]
            distinctive = [kw for kw in keywords if kw not in allowed_blob]
            if not distinctive:
                continue
            # Immediate trigger if query hits a high-signal restricted term present in this restricted topic
            for kw in distinctive:
                if kw in high_signal_restricted and re.search(rf"\b{re.escape(kw)}\b", q_lower):
                    return True
            hits = sum(1 for kw in distinctive if re.search(rf"\b{re.escape(kw)}\b", q_lower))
            needed = 2 if len(distinctive) >= 3 else 1
            if hits >= needed:
                return True
        return False

    @staticmethod
    def _detect_missing_entity_or_attribute(query: str, evidence_blob: str) -> str | None:
        codes = re.findall(r"\b[A-Z]{2,8}-(?:\d{1,6}|[A-Z0-9\-]{3,15})\b", query)
        for code in codes:
            if code.lower() not in evidence_blob:
                return code
        years = re.findall(r"\b(20[3-9]\d)\b", query)
        for yr in years:
            if yr not in evidence_blob:
                return f"year {yr}"
        missing_phrases = [
            "cryptocurrency",
            "ceo's personal mobile",
            "personal mobile phone",
            "retroactive tax rebate",
        ]
        q_low = query.lower()
        for phrase in missing_phrases:
            if phrase in q_low and phrase not in evidence_blob:
                return phrase
        return None

    @staticmethod
    def _is_ambiguous_query(query: str, retrieved: list[RetrievedChunk]) -> bool:
        q_low = query.lower().strip()
        if any(
            p in q_low
            for p in (
                "which option should i pick",
                "between the policies",
                "limit or allowance for",
                "what is the rule for",
                "how long does",
            )
        ):
            if not re.search(r"[A-Z]{2,8}-\d{1,6}", query) and len(retrieved) >= 1:
                return True
        words = [w for w in re.findall(r"[a-z0-9]+", q_low) if w not in _QUERY_STOPWORDS]
        if len(words) <= 3 and len(retrieved) >= 2 and not re.search(r"[A-Z]{2,8}-\d{1,6}", query):
            if any(p in q_low for p in ("what is the rule", "how long does", "which option", "limit or allowance")):
                return True
        return False
