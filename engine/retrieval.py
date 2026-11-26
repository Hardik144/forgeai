"""Two-stage hybrid retrieval engine:
Stage 1: Dense Vector (ChromaDB) + Okapi BM25 Lexical + Exact Identifier & Metadata channels fused via Reciprocal Rank Fusion (RRF).
Stage 2: Entity/attribute extraction, generic single-token overlap filtering, scope-exclusion & stale-policy detection, contradiction detection, IDF-weighted evidence coverage, and calibrated abstention.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import chromadb
import numpy as np
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings, Space
from chromadb.config import Settings as ChromaSettings

from backend.core.config import get_settings
from backend.core.logging_config import get_logger
from backend.models.schemas import DocumentChunk, RetrievalConfig, RetrievedChunk

logger = get_logger("forgeai.retrieval")

_LEXICAL_STOPWORDS = frozenset({
    "the", "and", "for", "that", "with", "this", "from", "are", "was", "were", "what",
    "which", "when", "where", "who", "how", "can", "does", "do", "is", "in", "on", "at",
    "to", "of", "a", "an", "by", "as", "or", "be", "if", "it", "my", "our", "your", "please",
    "tell", "me", "about", "explain", "list", "give", "get", "check", "need", "want", "will",
    "would", "could", "should", "may", "might", "into", "onto", "upon", "there", "their",
})

# Generic structural / unit / meta words that appear across nearly all enterprise corpora.
# Matching ONLY these tokens (when the query also contains specific domain terms) is treated
# as generic overlap in Stage 2 rather than valid domain evidence.
_GENERIC_QUERY_WORDS = frozenset({
    "day", "days", "month", "months", "year", "years", "hour", "hours", "week", "weeks",
    "time", "date", "dates", "policy", "policies", "rule", "rules", "procedure", "procedures",
    "document", "documents", "file", "files", "section", "sections", "page", "pages", "row", "rows",
    "table", "tables", "info", "information", "detail", "details", "number", "numbers",
    "value", "values", "rate", "rates", "limit", "limits", "allowance", "allowances",
    "standard", "general", "company", "organization", "business", "system", "process",
    "request", "requests", "option", "options", "requirement", "requirements",
    "apply", "applies", "applicable", "according", "documented", "specified", "specify",
    "current", "official", "exact", "confidential", "internal", "external", "report",
    "status", "verify", "share", "provide", "show", "find", "lookup", "look", "take", "takes",
    "gets", "make", "made", "use", "used", "using", "relate", "related", "between", "across",
    "both", "together", "pick", "choose", "many", "much", "long", "next", "under", "regarding",
})

_AMBIGUOUS_PATTERNS = (
    "which option should i pick",
    "between the policies",
    "limit or allowance for",
    "what is the rule for",
    "how long does",
    "what is the standard rule",
)


def _stem_token(tok: str) -> str:
    """Lightweight deterministic morphological normalizer for domain recall without false collisions."""
    t = tok.lower().strip()
    if len(t) <= 3 or re.search(r"\d", t):
        return t
    if t.startswith("specif") or t in {"specifications", "specification", "specified", "specs"}:
        return "spec"
    if t.endswith("ies") and len(t) > 4:
        return t[:-3] + "y"
    if t.endswith("tions") and len(t) > 6:
        return t[:-5] + "t"
    if t.endswith("tion") and len(t) > 5:
        return t[:-4] + "t"
    if t.endswith("ments") and len(t) > 6:
        return t[:-5]
    if t.endswith("ment") and len(t) > 5:
        return t[:-4]
    if t.endswith("ing") and len(t) > 5:
        return t[:-3]
    if t.endswith("ed") and len(t) > 4:
        return t[:-2]
    if t.endswith("es") and len(t) > 4 and not t.endswith(("ses", "xes", "zes")):
        return t[:-1]
    if t.endswith("s") and len(t) > 3 and not t.endswith("ss"):
        return t[:-1]
    return t


def _tokenize(text: str) -> list[str]:
    return [
        t for t in re.findall(r"[a-z0-9]+(?:[\-_][a-z0-9]+)*", text.lower())
        if len(t) >= 2 and t not in _LEXICAL_STOPWORDS
    ]


@dataclass
class QueryAnalysis:
    raw_query: str
    all_tokens: list[str]
    exact_identifiers: list[str]
    in_corpus_filenames: list[str]
    foreign_filenames: list[str]
    salient_terms: list[str]
    generic_terms: list[str]
    is_only_generic: bool
    is_ambiguous_pattern: bool
    asks_about_exclusions: bool


def extract_query_analysis(query: str, known_filenames: set[str] | None = None) -> QueryAnalysis:
    known = {fn.lower(): fn for fn in (known_filenames or set())}
    q_low = query.lower()

    # 1. Exact alphanumeric codes (e.g., SP-103, SUP-01, PRD-202, HR-POL-02, ISO-99999-UNLISTED)
    raw_codes = re.findall(r"\b[A-Za-z]{2,8}-\d{1,6}(?:-[A-Za-z0-9]+)?\b", query)
    exact_ids: list[str] = []
    for c in raw_codes:
        cu = c.upper()
        if cu not in exact_ids:
            exact_ids.append(cu)

    # 2. Referenced filenames (*.pdf, *.csv, *.md, *.txt, *.json)
    mentioned_files = re.findall(r"\b([a-z0-9_\-]+\.(?:pdf|csv|md|txt|json))\b", q_low)
    in_corpus_files: list[str] = []
    foreign_files: list[str] = []
    for mf in mentioned_files:
        if mf in known:
            real_fn = known[mf]
            if real_fn not in in_corpus_files:
                in_corpus_files.append(real_fn)
        else:
            if mf not in foreign_files:
                foreign_files.append(mf)

    # Also check if any known filename appears verbatim
    for k_low, real_fn in known.items():
        if k_low in q_low and real_fn not in in_corpus_files:
            in_corpus_files.append(real_fn)

    # Strip mentioned filenames from token extraction so filename words ('policy', 'pdf', 'csv')
    # don't masquerade as content terms
    cleaned_for_tokens = q_low
    for fn in mentioned_files:
        cleaned_for_tokens = cleaned_for_tokens.replace(fn, " ")

    all_tokens = _tokenize(cleaned_for_tokens)
    code_lows = {c.lower() for c in exact_ids}

    salient: list[str] = []
    generic: list[str] = []
    for tok in all_tokens:
        if tok in code_lows:
            continue
        if tok in _GENERIC_QUERY_WORDS or _stem_token(tok) in _GENERIC_QUERY_WORDS:
            if tok not in generic:
                generic.append(tok)
        else:
            if tok not in salient:
                salient.append(tok)

    is_only_generic = len(salient) == 0 and len(exact_ids) == 0
    if is_only_generic and generic:
        # When the entire query consists of broad/generic terms (e.g. "What is the standard rule?"),
        # fall back to non-stopword tokens for candidate retrieval.
        salient = list(generic)

    is_ambiguous = any(p in q_low for p in _AMBIGUOUS_PATTERNS) and len(exact_ids) == 0
    asks_exclusions = bool(
        re.search(r"\b(what\s+is\s+excluded|scope\s+exclusion|excluded\s+information|what\s+does\s+not\s+cover|exclusions)\b", q_low)
    )

    return QueryAnalysis(
        raw_query=query,
        all_tokens=all_tokens,
        exact_identifiers=exact_ids,
        in_corpus_filenames=in_corpus_files,
        foreign_filenames=foreign_files,
        salient_terms=salient,
        generic_terms=generic,
        is_only_generic=is_only_generic,
        is_ambiguous_pattern=is_ambiguous,
        asks_about_exclusions=asks_exclusions,
    )


@dataclass
class RetrievalDiagnostics:
    query: str
    pipeline: str
    analysis: QueryAnalysis
    stage1_candidate_count: int
    validated_chunks: list[RetrievedChunk]
    filtered_chunks: list[dict[str, Any]] = field(default_factory=list)
    evidence_coverage: float = 0.0
    matched_salient_terms: list[str] = field(default_factory=list)
    unmatched_salient_terms: list[str] = field(default_factory=list)
    matched_exact_identifiers: list[str] = field(default_factory=list)
    missing_exact_identifiers: list[str] = field(default_factory=list)
    conflicts: list[dict[str, Any]] = field(default_factory=list)
    abstention_decision: str = "answer"
    abstention_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "pipeline": self.pipeline,
            "exact_identifiers": self.analysis.exact_identifiers,
            "in_corpus_filenames": self.analysis.in_corpus_filenames,
            "foreign_filenames": self.analysis.foreign_filenames,
            "salient_terms": self.analysis.salient_terms,
            "generic_terms": self.analysis.generic_terms,
            "stage1_candidate_count": self.stage1_candidate_count,
            "validated_chunk_count": len(self.validated_chunks),
            "filtered_chunks": self.filtered_chunks,
            "evidence_coverage": round(self.evidence_coverage, 4),
            "matched_salient_terms": self.matched_salient_terms,
            "unmatched_salient_terms": self.unmatched_salient_terms,
            "matched_exact_identifiers": self.matched_exact_identifiers,
            "missing_exact_identifiers": self.missing_exact_identifiers,
            "conflicts": self.conflicts,
            "abstention_decision": self.abstention_decision,
            "abstention_reason": self.abstention_reason,
        }


class LocalHashEmbeddingFunction(EmbeddingFunction[Documents]):
    """
    Deterministic, zero-download 384-dim L2-normalized signed feature-hashing embedder.
    Compatible with ChromaDB 1.5.x EmbeddingFunction protocol.
    """

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    def __call__(self, input: Documents) -> Embeddings:
        vectors: list[list[float]] = []
        for text in input:
            vec = np.zeros(self.dim, dtype=np.float32)
            tokens = re.findall(r"[a-z0-9\-_]+", text.lower())
            features: list[tuple[str, float]] = []
            for idx, tok in enumerate(tokens):
                features.append((f"w:{tok}", 1.5))
                stem = _stem_token(tok)
                if stem != tok:
                    features.append((f"st:{stem}", 1.1))
                if idx + 1 < len(tokens):
                    features.append((f"bi:{tok}_{tokens[idx + 1]}", 1.2))
                if len(tok) >= 4:
                    for i in range(len(tok) - 3):
                        features.append((f"c4:{tok[i:i + 4]}", 0.4))
            if not features:
                vec[0] = 1.0
            else:
                for feat, weight in features:
                    digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
                    h = int.from_bytes(digest, "little")
                    bucket = h % self.dim
                    sign = 1.0 if ((h >> 63) & 1) == 0 else -1.0
                    vec[bucket] += sign * weight
            norm = float(np.linalg.norm(vec))
            if norm > 0.0:
                vec /= norm
            vectors.append(vec.tolist())
        return vectors  # type: ignore[return-value]

    @staticmethod
    def name() -> str:
        return "forgeai_local_hash"

    def default_space(self) -> Space:
        return "cosine"

    def get_config(self) -> dict[str, Any]:
        return {"dim": self.dim}

    @staticmethod
    def build_from_config(config: dict[str, Any]) -> "LocalHashEmbeddingFunction":
        return LocalHashEmbeddingFunction(dim=int(config.get("dim", 384)))


def get_embedding_function() -> EmbeddingFunction[Documents]:
    """Return configured embedding function; falls back cleanly to LocalHashEmbeddingFunction."""
    settings = get_settings()
    if settings.embedding_backend == "sentence_transformers":
        try:
            from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

            return SentenceTransformerEmbeddingFunction(model_name=settings.embedding_model)
        except Exception as exc:
            logger.warning("SentenceTransformer unavailable (%s); using LocalHashEmbeddingFunction.", exc)
    return LocalHashEmbeddingFunction(dim=384)


class HybridRetriever:
    """Two-Stage Hybrid Retriever:
    Stage 1: Dense Vector + Okapi BM25 + Exact-ID/Metadata channels fused with Reciprocal Rank Fusion (RRF).
    Stage 2: Entity/attribute relevance validation, generic single-token overlap rejection, stale/exclusion checks, and calibrated abstention.
    """

    COLLECTION_NAME = "forgeai_chunks"

    def __init__(self, index_dir: Path, chunks: list[DocumentChunk] | None = None) -> None:
        self.index_dir = Path(index_dir)
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self.embedding_fn = get_embedding_function()
        self.client = chromadb.PersistentClient(
            path=str(self.index_dir),
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._chunks: list[DocumentChunk] = chunks or []
        self._collection = self.client.get_or_create_collection(
            name=self.COLLECTION_NAME,
            embedding_function=self.embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )
        if not self._chunks and self._collection.count() > 0:
            self._hydrate_chunks_from_collection()
        self._idf, self._stem_idf, self._avgdl = self._compute_corpus_stats(self._chunks)
        self._last_diagnostics: RetrievalDiagnostics | None = None

    def _hydrate_chunks_from_collection(self) -> None:
        stored = self._collection.get(include=["documents", "metadatas"])
        ids = stored.get("ids") or []
        docs = stored.get("documents") or []
        metas = stored.get("metadatas") or []
        hydrated: list[DocumentChunk] = []
        for cid, text, meta in zip(ids, docs, metas):
            m = dict(meta or {})
            hydrated.append(
                DocumentChunk(
                    chunk_id=cid,
                    doc_id=str(m.get("doc_id", "")),
                    filename=str(m.get("filename", "unknown")),
                    section=str(m.get("section", "General")),
                    page_or_row=str(m.get("page_or_row", "1")),
                    text=text or "",
                    token_count=len((text or "").split()),
                    metadata=m,
                )
            )
        self._chunks = hydrated

    def rebuild_index(self, chunks: list[DocumentChunk]) -> None:
        """Replace ChromaDB collection contents with fresh chunks."""
        try:
            self.client.delete_collection(name=self.COLLECTION_NAME)
        except Exception:
            pass
        self._collection = self.client.get_or_create_collection(
            name=self.COLLECTION_NAME,
            embedding_function=self.embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )
        self._chunks = list(chunks)
        self._idf, self._stem_idf, self._avgdl = self._compute_corpus_stats(self._chunks)
        if not chunks:
            return
        self._collection.add(
            ids=[c.chunk_id for c in chunks],
            documents=[c.text for c in chunks],
            metadatas=[
                {
                    "doc_id": c.doc_id,
                    "filename": c.filename,
                    "section": c.section,
                    "page_or_row": c.page_or_row,
                    "is_exclusion_section": bool((c.metadata or {}).get("is_exclusion_section", False)),
                    "is_stale": bool((c.metadata or {}).get("is_stale", False)),
                }
                for c in chunks
            ],
        )

    @staticmethod
    def _compute_corpus_stats(
        chunks: list[DocumentChunk],
    ) -> tuple[dict[str, float], dict[str, float], float]:
        n = len(chunks)
        if n == 0:
            return {}, {}, 1.0
        df: dict[str, int] = {}
        stem_df: dict[str, int] = {}
        total_len = 0
        for ch in chunks:
            toks = _tokenize(f"{ch.filename} {ch.section} {ch.text}")
            total_len += len(toks)
            for tok in set(toks):
                df[tok] = df.get(tok, 0) + 1
            for st in {_stem_token(t) for t in toks}:
                stem_df[st] = stem_df.get(st, 0) + 1
        idf = {tok: math.log(1.0 + (n - freq + 0.5) / (freq + 0.5)) + 0.5 for tok, freq in df.items()}
        stem_idf = {st: math.log(1.0 + (n - freq + 0.5) / (freq + 0.5)) + 0.5 for st, freq in stem_df.items()}
        avgdl = max(1.0, total_len / n)
        return idf, stem_idf, avgdl

    def _bm25_and_lexical_score(
        self,
        query_tokens: list[str],
        raw_query: str,
        chunk: DocumentChunk,
    ) -> tuple[float, float, list[str]]:
        """Compute Okapi BM25 raw score, normalized [0,1] lexical score, and matched tokens."""
        if not query_tokens:
            return 0.0, 0.0, []
        chunk_blob = f"{chunk.filename} {chunk.section} {chunk.text}".lower()
        chunk_tokens = _tokenize(chunk_blob)
        if not chunk_tokens:
            return 0.0, 0.0, []

        tf: dict[str, int] = {}
        stem_tf: dict[str, int] = {}
        for tok in chunk_tokens:
            tf[tok] = tf.get(tok, 0) + 1
            st = _stem_token(tok)
            stem_tf[st] = stem_tf.get(st, 0) + 1

        k1 = 1.5
        b = 0.75
        dl = len(chunk_tokens)
        norm_factor = k1 * (1.0 - b + b * (dl / self._avgdl))

        bm25_raw = 0.0
        max_possible = 0.0
        matched_terms: list[str] = []

        for t in dict.fromkeys(query_tokens):
            st = _stem_token(t)
            t_idf = self._idf.get(t, self._stem_idf.get(st, 1.0))
            max_possible += t_idf * (k1 + 1.0)
            if t in tf:
                freq = tf[t]
                bm25_raw += t_idf * ((freq * (k1 + 1.0)) / (freq + norm_factor))
                matched_terms.append(t)
            elif st in stem_tf:
                freq = stem_tf[st]
                bm25_raw += 0.85 * t_idf * ((freq * (k1 + 1.0)) / (freq + norm_factor))
                matched_terms.append(t)

        norm_lex = min(1.0, bm25_raw / max(1.0, max_possible * 0.65))

        # Exact code / alphanumeric ID boost (e.g., SP-101, SUP-01, PRD-202)
        codes = re.findall(r"\b[A-Za-z]{2,8}-\d{1,6}(?:-[A-Za-z0-9]+)?\b", raw_query.lower())
        code_bonus = 0.0
        for code in codes:
            if re.search(rf"\b{re.escape(code)}\b", chunk_blob):
                code_bonus += 0.4
                if code.upper() not in matched_terms:
                    matched_terms.append(code.upper())

        return round(bm25_raw, 4), min(1.0, round(norm_lex + code_bonus, 4)), matched_terms

    @staticmethod
    def _chunk_matches_term(term: str, chunk_tokens_set: set[str], chunk_stems_set: set[str], chunk_blob: str) -> bool:
        t_low = term.lower()
        if t_low in chunk_tokens_set:
            return True
        st = _stem_token(t_low)
        if len(st) >= 3 and st in chunk_stems_set:
            return True
        if "-" in t_low and re.search(rf"\b{re.escape(t_low)}\b", chunk_blob):
            return True
        return False

    @staticmethod
    def _is_chunk_exclusion_only(chunk: DocumentChunk, query_analysis: QueryAnalysis) -> bool:
        meta = chunk.metadata or {}
        combined = f"{chunk.section} {chunk.text}".lower()
        has_exclusion_marker = (
            bool(meta.get("is_exclusion_section"))
            or "scope exclusion" in combined
            or "excluded information" in combined
            or "does not authorize sharing" in combined
            or "does not contain employee salary" in combined
        )
        if not has_exclusion_marker or query_analysis.asks_about_exclusions:
            return False

        # Check if the query's matched terms in this chunk come exclusively from the exclusion sentence
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", chunk.text) if s.strip()]
        non_excl_sentences = [
            s for s in sentences
            if not re.search(
                r"\b(excluded\s+information|scope\s+exclusion|does\s+not\s+authorize|does\s+not\s+contain|outside\s+the\s+\d+-day)\b",
                s,
                re.I,
            )
        ]
        if not non_excl_sentences:
            return True
        non_excl_blob = " ".join(non_excl_sentences).lower()
        non_excl_toks = set(_tokenize(non_excl_blob))
        non_excl_stems = {_stem_token(t) for t in non_excl_toks}
        for st in query_analysis.salient_terms:
            if st.lower() in non_excl_toks or _stem_token(st) in non_excl_stems:
                return False
        return True

    @staticmethod
    def _detect_contradictions(chunks: list[RetrievedChunk], analysis: QueryAnalysis) -> list[dict[str, Any]]:
        """Detect conflicting numeric policy claims across distinct documents for the same salient topic."""
        if len(chunks) < 2:
            return []
        conflicts: list[dict[str, Any]] = []
        by_doc: dict[str, list[tuple[str, str, bool]]] = {}
        for ch in chunks:
            is_stale = bool((ch.doc_metadata or {}).get("is_stale", False)) or ch.relevance == "stale_superseded"
            for line in re.split(r"(?<=[.!?])\s+|\n", ch.text):
                l_low = line.lower()
                if analysis.salient_terms and not any(
                    st in l_low or _stem_token(st) in l_low for st in analysis.salient_terms
                ):
                    continue
                nums = re.findall(
                    r"\b\d+(?:\.\d+)?\s*(?:days?|hours?|months?|years?|%|usd|eur)\b",
                    line,
                    re.I,
                )
                if nums:
                    by_doc.setdefault(ch.filename, []).append((nums[0].lower(), line.strip()[:180], is_stale))

        filenames = list(by_doc.keys())
        for i in range(len(filenames)):
            for j in range(i + 1, len(filenames)):
                f1, f2 = filenames[i], filenames[j]
                e1 = by_doc[f1][0]
                e2 = by_doc[f2][0]
                unit1 = re.sub(r"[\d\.\s]+", "", e1[0]).rstrip("s")
                unit2 = re.sub(r"[\d\.\s]+", "", e2[0]).rstrip("s")
                if unit1 and unit1 == unit2 and e1[0] != e2[0]:
                    conflicts.append({
                        "doc_a": f1,
                        "doc_b": f2,
                        "value_a": e1[0],
                        "value_b": e2[0],
                        "excerpt_a": e1[1],
                        "excerpt_b": e2[1],
                        "stale_involved": e1[2] or e2[2],
                    })
        return conflicts

    def retrieve_with_diagnostics(
        self,
        query: str,
        config: RetrievalConfig,
    ) -> RetrievalDiagnostics:
        """Execute Stage 1 (Dense + BM25 + Exact-ID + RRF) and Stage 2 (Evidence Validation + Calibrated Abstention)."""
        known_filenames = {c.filename for c in self._chunks}
        analysis = extract_query_analysis(query, known_filenames=known_filenames)

        if not self._chunks or self._collection.count() == 0:
            diag = RetrievalDiagnostics(
                query=query,
                pipeline=config.pipeline,
                analysis=analysis,
                stage1_candidate_count=0,
                validated_chunks=[],
                evidence_coverage=0.0,
                abstention_decision="refuse_insufficient_evidence",
                abstention_reason="Corpus index is empty.",
            )
            self._last_diagnostics = diag
            return diag

        # ------------------------------------------------------------------
        # STAGE 1: Dense Vector + Okapi BM25 + Exact-ID / Metadata + RRF
        # ------------------------------------------------------------------
        candidate_k = min(len(self._chunks), max(config.top_k * 4, 16))
        vector_scores: dict[str, float] = {}
        dense_ranks: dict[str, int] = {}
        try:
            res = self._collection.query(
                query_texts=[query],
                n_results=candidate_k,
                include=["distances"],
            )
            ids = (res.get("ids") or [[]])[0]
            distances = (res.get("distances") or [[]])[0]
            for rank_idx, (cid, dist) in enumerate(zip(ids, distances), start=1):
                sim = max(0.0, min(1.0, 1.0 - float(dist)))
                vector_scores[cid] = sim
                dense_ranks[cid] = rank_idx
        except Exception as exc:
            logger.warning("Chroma vector query error (%s); falling back to lexical scoring.", exc)

        q_tokens = _tokenize(query)
        bm25_raw_map: dict[str, float] = {}
        lex_norm_map: dict[str, float] = {}
        matched_map: dict[str, list[str]] = {}
        exact_id_hits: dict[str, list[str]] = {}

        for ch in self._chunks:
            bm25_raw, lex_norm, matched = self._bm25_and_lexical_score(q_tokens, query, ch)
            bm25_raw_map[ch.chunk_id] = bm25_raw
            lex_norm_map[ch.chunk_id] = lex_norm
            matched_map[ch.chunk_id] = matched

            chunk_blob_upper = f"{ch.filename} {ch.section} {ch.text}".upper()
            id_matches = [
                eid for eid in analysis.exact_identifiers
                if re.search(rf"\b{re.escape(eid)}\b", chunk_blob_upper)
            ]
            if id_matches:
                exact_id_hits[ch.chunk_id] = id_matches

        # Compute BM25 ranks (1-indexed among chunks with bm25_raw > 0)
        bm25_sorted = sorted(
            [cid for cid, sc in bm25_raw_map.items() if sc > 0.0],
            key=lambda cid: bm25_raw_map[cid],
            reverse=True,
        )
        bm25_ranks: dict[str, int] = {cid: idx for idx, cid in enumerate(bm25_sorted, start=1)}

        # Compute Exact-ID ranks
        exact_sorted = sorted(
            exact_id_hits.keys(),
            key=lambda cid: (len(exact_id_hits[cid]), bm25_raw_map.get(cid, 0.0)),
            reverse=True,
        )
        exact_ranks: dict[str, int] = {cid: idx for idx, cid in enumerate(exact_sorted, start=1)}

        lex_w = max(0.0, min(1.0, config.hybrid_lexical_weight))
        vec_w = 1.0 - lex_w
        rrf_k = max(1, int(getattr(config, "rrf_k", 60)))

        # Check if non-stale chunks exist so we can downweight superseded policies
        has_fresh_chunks = any(not bool((c.metadata or {}).get("is_stale", False)) for c in self._chunks)

        stage1_candidates: list[tuple[DocumentChunk, RetrievedChunk]] = []
        for ch in self._chunks:
            cid = ch.chunk_id
            v_score = vector_scores.get(cid, 0.0)
            l_score = lex_norm_map.get(cid, 0.0)
            d_rank = dense_ranks.get(cid)
            b_rank = bm25_ranks.get(cid)
            e_rank = exact_ranks.get(cid)
            is_exact = cid in exact_id_hits

            rrf = 0.0
            if d_rank is not None:
                rrf += vec_w * (1.0 / (rrf_k + d_rank))
            if b_rank is not None:
                rrf += lex_w * (1.0 / (rrf_k + b_rank))
            if e_rank is not None:
                rrf += 0.65 * (1.0 / (rrf_k + e_rank))

            # Normalize RRF into [0, 1] scale comparable to cosine/lexical scores
            max_rrf = (vec_w + lex_w + (0.65 if is_exact else 0.0)) / (rrf_k + 1.0)
            rrf_norm = min(1.0, rrf / max(1e-6, max_rrf))

            linear_hybrid = (vec_w * v_score) + (lex_w * l_score)
            if getattr(config, "pipeline", "two_stage_rrf") == "legacy_hybrid":
                combined = linear_hybrid
            else:
                combined = 0.65 * linear_hybrid + 0.35 * rrf_norm
                if is_exact:
                    combined = min(1.0, combined + 0.25)
                if analysis.in_corpus_filenames and ch.filename in analysis.in_corpus_filenames:
                    combined = min(1.0, combined + 0.15)

            is_stale = bool((ch.metadata or {}).get("is_stale", False)) or bool(
                re.search(r"\b(superseded|deprecated|obsolete|expired\s+policy)\b", f"{ch.section} {ch.text[:240]}", re.I)
            )
            if is_stale and has_fresh_chunks:
                combined *= 0.55

            doc_meta = dict(ch.metadata or {})
            doc_meta.setdefault("doc_id", ch.doc_id)
            doc_meta.setdefault("filename", ch.filename)
            doc_meta.setdefault("section", ch.section)
            doc_meta.setdefault("page_or_row", ch.page_or_row)
            doc_meta["is_stale"] = is_stale

            rc = RetrievedChunk(
                chunk_id=cid,
                filename=ch.filename,
                section=ch.section,
                page_or_row=ch.page_or_row,
                text=ch.text,
                score=round(combined, 4),
                vector_score=round(v_score, 4),
                lexical_score=round(l_score, 4),
                dense_rank=d_rank,
                bm25_rank=b_rank,
                bm25_score=bm25_raw_map.get(cid, 0.0),
                rrf_score=round(rrf, 6),
                exact_match=is_exact,
                relevance="candidate",
                matched_terms=matched_map.get(cid, []),
                doc_metadata=doc_meta,
            )
            stage1_candidates.append((ch, rc))

        stage1_candidates.sort(key=lambda pair: (pair[1].exact_match, pair[1].score, pair[1].rrf_score), reverse=True)

        # ------------------------------------------------------------------
        # STAGE 2: Evidence Relevance Validation & Calibrated Abstention
        # ------------------------------------------------------------------
        validated: list[RetrievedChunk] = []
        filtered_out: list[dict[str, Any]] = []
        covered_salient: set[str] = set()
        covered_exact_ids: set[str] = set()
        exclusion_hits: list[RetrievedChunk] = []

        for raw_ch, rc in stage1_candidates:
            if rc.score < config.similarity_threshold and not rc.exact_match:
                continue

            chunk_blob = f"{raw_ch.filename} {raw_ch.section} {raw_ch.text}".lower()
            chunk_tokens_set = set(_tokenize(chunk_blob))
            chunk_stems_set = {_stem_token(t) for t in chunk_tokens_set}

            chunk_salient_hits = [
                st for st in analysis.salient_terms
                if self._chunk_matches_term(st, chunk_tokens_set, chunk_stems_set, chunk_blob)
            ]
            chunk_id_hits = exact_id_hits.get(raw_ch.chunk_id, [])
            named_file_hit = raw_ch.filename in analysis.in_corpus_filenames

            # Check 1: Foreign filename guard (user explicitly asked for a file not in this corpus)
            if analysis.foreign_filenames and not analysis.in_corpus_filenames and not chunk_salient_hits and not chunk_id_hits:
                filtered_out.append({
                    "chunk_id": rc.chunk_id,
                    "filename": rc.filename,
                    "score": rc.score,
                    "reason": f"Foreign filename requested ({analysis.foreign_filenames}) with zero salient term overlap.",
                })
                continue

            # Check 2: Generic single-token overlap guard
            # If query has specific salient terms or exact IDs, reject chunks that match ZERO of them
            # (unless the chunk belongs to an explicitly named in-corpus filename).
            if (analysis.salient_terms or analysis.exact_identifiers) and not analysis.is_only_generic:
                if not chunk_salient_hits and not chunk_id_hits and not named_file_hit:
                    filtered_out.append({
                        "chunk_id": rc.chunk_id,
                        "filename": rc.filename,
                        "score": rc.score,
                        "reason": "Matched only generic structural/unit tokens with zero salient entity/attribute overlap.",
                    })
                    continue

            # Check 3: Scope exclusion clause detection
            if self._is_chunk_exclusion_only(raw_ch, analysis):
                rc.relevance = "scope_exclusion"
                exclusion_hits.append(rc)
                filtered_out.append({
                    "chunk_id": rc.chunk_id,
                    "filename": rc.filename,
                    "score": rc.score,
                    "reason": "Chunk is a scope exclusion / prohibition clause for the requested topic.",
                })
                continue

            # Determine chunk relevance label
            is_stale = bool(rc.doc_metadata.get("is_stale", False))
            if is_stale and has_fresh_chunks:
                rc.relevance = "stale_superseded"
            elif chunk_id_hits:
                rc.relevance = "exact_identifier_match"
            elif len(chunk_salient_hits) >= max(1, len(analysis.salient_terms)):
                rc.relevance = "high_relevance"
            else:
                rc.relevance = "partial_relevance"

            rc.matched_terms = list(dict.fromkeys([*chunk_id_hits, *chunk_salient_hits]))
            covered_salient.update(chunk_salient_hits)
            covered_exact_ids.update(chunk_id_hits)
            validated.append(rc)

        # Ambiguous in-domain query rescue: if a query matches an ambiguous template (e.g. "How long does X take",
        # "Can you tell me the limit or allowance for X") and retrieved < 2 chunks, pull top representative chunks
        # across distinct documents so the agent can clarify documented options with citations.
        if analysis.is_ambiguous_pattern and len(validated) < 2 and not analysis.foreign_filenames:
            seen_ids = {v.chunk_id for v in validated}
            seen_files = {v.filename for v in validated}
            for raw_ch, rc in stage1_candidates:
                if rc.chunk_id in seen_ids or self._is_chunk_exclusion_only(raw_ch, analysis):
                    continue
                if rc.filename not in seen_files or len(validated) < 2:
                    rc.relevance = "ambiguous_candidate"
                    validated.append(rc)
                    seen_ids.add(rc.chunk_id)
                    seen_files.add(rc.filename)
                if len(validated) >= max(2, min(config.top_k, 3)):
                    break

        # Re-rank validated chunks: exact ID matches first, then non-stale high/partial relevance by score
        validated.sort(
            key=lambda r: (
                r.exact_match,
                r.relevance != "stale_superseded",
                r.filename in analysis.in_corpus_filenames if analysis.in_corpus_filenames else True,
                len(r.matched_terms),
                r.score,
            ),
            reverse=True,
        )
        top_validated = validated[: config.top_k]

        # Multi-document filename coverage: when query explicitly names >=2 in-corpus filenames,
        # ensure every named file has at least one chunk in top_validated
        if len(analysis.in_corpus_filenames) >= 2 and config.top_k >= len(analysis.in_corpus_filenames):
            present_files = {r.filename for r in top_validated}
            for fn in analysis.in_corpus_filenames:
                if fn not in present_files:
                    best_for_fn = next((r for r in validated if r.filename == fn), None)
                    if best_for_fn is None:
                        # Pull best chunk from that named document even if below threshold
                        fn_candidates = [rc for _, rc in stage1_candidates if rc.filename == fn]
                        if fn_candidates:
                            best_for_fn = fn_candidates[0]
                            best_for_fn.relevance = "named_document_fallback"
                    if best_for_fn is not None:
                        top_validated.append(best_for_fn)
                        present_files.add(fn)

        # Compute IDF-weighted evidence coverage over salient terms + exact identifiers
        target_terms = [*analysis.exact_identifiers, *analysis.salient_terms]
        if not target_terms:
            evidence_coverage = 1.0 if top_validated else 0.0
        else:
            total_w = 0.0
            covered_w = 0.0
            for t in target_terms:
                t_low = t.lower()
                st = _stem_token(t_low)
                w = 2.0 if t in analysis.exact_identifiers else self._idf.get(t_low, self._stem_idf.get(st, 1.0))
                total_w += w
                if t in covered_exact_ids or t in covered_salient or t_low in {x.lower() for x in covered_salient}:
                    covered_w += w
            evidence_coverage = round(covered_w / max(1e-6, total_w), 4) if top_validated else 0.0

        missing_exact = [eid for eid in analysis.exact_identifiers if eid not in covered_exact_ids]
        unmatched_salient = [st for st in analysis.salient_terms if st not in covered_salient]
        conflicts = self._detect_contradictions(top_validated, analysis)

        # Calibrated Abstention Decision
        if not top_validated:
            if exclusion_hits:
                decision = "refuse_excluded_scope"
                reason = "Requested topic matches an explicit scope-exclusion / prohibited information clause."
            elif analysis.foreign_filenames:
                decision = "refuse_foreign_document"
                reason = f"Referenced document(s) {analysis.foreign_filenames} are not in this project's knowledge base."
            elif missing_exact:
                decision = "refuse_entity_mismatch"
                reason = f"Exact identifier(s) {missing_exact} and domain terms were not found in the corpus."
            else:
                decision = "refuse_insufficient_evidence"
                reason = "Zero validated chunks after generic-overlap and relevance filtering."
        elif missing_exact:
            decision = "abstain_missing_entity"
            reason = f"In-domain context found, but exact identifier(s) {missing_exact} are absent from all documents."
        elif analysis.is_ambiguous_pattern:
            decision = "clarify_ambiguous"
            reason = "Query is underspecified across multiple documented sections or records."
        elif evidence_coverage < getattr(config, "min_evidence_coverage", 0.25) and not analysis.in_corpus_filenames:
            decision = "refuse_insufficient_evidence"
            reason = f"Salient evidence coverage ({evidence_coverage:.2f}) is below minimum threshold."
        elif (
            evidence_coverage < getattr(config, "answer_coverage_threshold", 0.5)
            or (evidence_coverage < 0.78 and len(unmatched_salient) >= 2)
        ) and len(unmatched_salient) >= 2:
            decision = "partial_evidence"
            reason = f"Partial evidence coverage ({evidence_coverage:.2f}); unmatched attributes: {unmatched_salient}."
        else:
            decision = "answer"
            reason = f"Validated evidence coverage ({evidence_coverage:.2f}) meets answer threshold."

        diag = RetrievalDiagnostics(
            query=query,
            pipeline=getattr(config, "pipeline", "two_stage_rrf"),
            analysis=analysis,
            stage1_candidate_count=len(stage1_candidates),
            validated_chunks=top_validated,
            filtered_chunks=filtered_out,
            evidence_coverage=evidence_coverage,
            matched_salient_terms=sorted(covered_salient),
            unmatched_salient_terms=unmatched_salient,
            matched_exact_identifiers=sorted(covered_exact_ids),
            missing_exact_identifiers=missing_exact,
            conflicts=conflicts,
            abstention_decision=decision,
            abstention_reason=reason,
        )
        self._last_diagnostics = diag
        return diag

    def retrieve(self, query: str, config: RetrievalConfig) -> list[RetrievedChunk]:
        """Run two-stage retrieval and return validated chunks while storing diagnostics on self._last_diagnostics."""
        diag = self.retrieve_with_diagnostics(query, config)
        return diag.validated_chunks
