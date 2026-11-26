"""Generic document ingestion, validation, topic extraction, and chunking."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

import pymupdf as fitz  # PyMuPDF
import pandas as pd

from backend.core.security import sanitize_untrusted_document_text, validate_uploaded_file
from backend.models.schemas import DocumentChunk, DocumentMetadata, ProcessedDocument

_STOPWORDS = frozenset({
    "the", "and", "for", "that", "with", "this", "from", "are", "was", "were", "have",
    "has", "had", "not", "but", "all", "can", "will", "may", "must", "shall", "should",
    "any", "each", "their", "they", "them", "its", "into", "such", "when", "where",
    "which", "who", "what", "how", "more", "than", "other", "also", "only", "upon",
    "per", "via", "use", "used", "using", "between", "within", "under", "over", "after",
    "before", "during", "including", "synthetic", "demonstration", "document", "policy",
    "section", "page", "table", "file", "data", "information", "details", "note",
})


def _extract_key_topics(text: str, headings: list[str], columns: list[str], top_n: int = 12) -> list[str]:
    candidates: list[str] = []
    seen: set[str] = set()

    for col in columns:
        clean_col = col.replace("_", " ").strip()
        if clean_col and clean_col.lower() not in seen:
            seen.add(clean_col.lower())
            candidates.append(clean_col)

    for h in headings:
        clean_h = re.sub(r"^\d+[\.\)]\s*", "", h).strip(" :-#")
        if 3 <= len(clean_h) <= 70 and clean_h.lower() not in seen:
            seen.add(clean_h.lower())
            candidates.append(clean_h)

    tokens = re.findall(r"[A-Za-z][A-Za-z\-]{2,}", text.lower())
    freq: dict[str, int] = {}
    for tok in tokens:
        if tok in _STOPWORDS or len(tok) < 4:
            continue
        freq[tok] = freq.get(tok, 0) + 1

    for tok, _ in sorted(freq.items(), key=lambda x: x[1], reverse=True):
        if tok not in seen and len(candidates) < top_n:
            seen.add(tok)
            candidates.append(tok)

    return candidates[:top_n]


def _extract_headings(text: str) -> list[str]:
    headings: list[str] = []
    for line in text.splitlines():
        s = line.strip()
        if not s or len(s) > 85:
            continue
        if s.startswith("#"):
            headings.append(s.lstrip("# ").strip())
        elif re.match(r"^(?:\d+(?:\.\d+)?[\.\)]\s+)?[A-Z][A-Za-z0-9 &/\-]{2,65}$", s) and not s.endswith("."):
            headings.append(s)
        elif s.endswith(":") and len(s) <= 60 and len(s.split()) <= 7:
            headings.append(s.rstrip(":"))
    # Deduplicate preserving order
    deduped: list[str] = []
    seen: set[str] = set()
    for h in headings:
        key = h.lower()
        if key not in seen:
            seen.add(key)
            deduped.append(h)
    return deduped[:25]


def _extract_factual_sentences(text: str, max_sentences: int = 40) -> list[str]:
    raw_lines = [
        ln.strip()
        for ln in text.splitlines()
        if ln.strip()
        and "synthetic demonstration document" not in ln.lower()
        and "forgeai demo" not in ln.lower()
        and not re.search(r"\(Document ID:\s*[A-Z0-9\-]+\)", ln)
        and not re.search(r"\(Page\s+\d+\)$", ln.strip())
        and not set(ln.strip()).issubset({"=", "-", "_"})
        and not re.match(r"^\[Page\s+\d+\]$", ln.strip())
    ]
    joined = " ".join(raw_lines)
    # Split on sentence boundaries
    candidates = re.split(r"(?<=[.!?])\s+", joined)
    factual: list[str] = []
    seen: set[str] = set()
    for sent in candidates:
        s = re.sub(r"\s+", " ", sent).strip()
        if len(s) < 30 or len(s) > 360:
            continue
        if "synthetic demonstration document" in s.lower():
            continue
        # Prefer sentences containing numbers, policy modals, or structured colons
        has_signal = bool(
            re.search(r"\d", s)
            or re.search(r"\b(must|shall|requires|allowed|maximum|minimum|eligible|approved|within|days|hours|usd|eur|lead|warranty)\b", s, re.I)
            or ":" in s
        )
        key = s.lower()
        if has_signal and key not in seen:
            seen.add(key)
            factual.append(s)
        if len(factual) >= max_sentences:
            break
    if len(factual) < 8:
        for sent in candidates:
            s = re.sub(r"\s+", " ", sent).strip()
            if 25 <= len(s) <= 320 and s.lower() not in seen and "synthetic demonstration" not in s.lower():
                seen.add(s.lower())
                factual.append(s)
            if len(factual) >= max_sentences:
                break
    return factual


def process_document_file(file_path: Path) -> ProcessedDocument:
    """Parse and validate a single document file (PDF, CSV, TXT, MD, JSON)."""
    content_bytes = file_path.read_bytes()
    val = validate_uploaded_file(file_path.name, content_bytes)
    doc_id = hashlib.sha256(f"{val.safe_filename}:{len(content_bytes)}".encode("utf-8")).hexdigest()[:12]

    ext = val.extension
    page_count = 1
    row_count = 0
    columns: list[str] = []
    structured_records: list[dict[str, Any]] = []
    warnings: list[str] = []

    if ext == ".pdf":
        pages_text: list[str] = []
        with fitz.open(stream=content_bytes, filetype="pdf") as pdf:
            page_count = len(pdf)
            for idx, page in enumerate(pdf, start=1):
                page_txt = page.get_text("text").strip()
                cleaned_page, hits = sanitize_untrusted_document_text(page_txt)
                if hits:
                    warnings.extend([f"Page {idx}: {h}" for h in hits])
                if cleaned_page:
                    pages_text.append(f"[Page {idx}]\n{cleaned_page}")
        raw_text = "\n\n".join(pages_text)
    elif ext == ".csv":
        df = pd.read_csv(file_path, dtype=str).fillna("")
        row_count = len(df)
        columns = [str(c) for c in df.columns.tolist()]
        lines: list[str] = [f"CSV Table: {val.safe_filename}", f"Columns: {', '.join(columns)}"]
        for r_idx, (_, row) in enumerate(df.iterrows(), start=1):
            rec = {str(k): str(v) for k, v in row.to_dict().items()}
            structured_records.append(rec)
            row_str = "; ".join(f"{k}: {v}" for k, v in rec.items())
            cleaned_row, hits = sanitize_untrusted_document_text(row_str)
            if hits:
                warnings.extend([f"Row {r_idx}: {h}" for h in hits])
            lines.append(f"[Row {r_idx}] {cleaned_row}")
        raw_text = "\n".join(lines)
    elif ext == ".json":
        parsed = json.loads(content_bytes.decode("utf-8-sig"))
        pretty = json.dumps(parsed, indent=2, ensure_ascii=False)
        raw_text, hits = sanitize_untrusted_document_text(pretty)
        warnings.extend(hits)
        if isinstance(parsed, list):
            row_count = len(parsed)
            structured_records = [item for item in parsed if isinstance(item, dict)][:200]
    else:
        text = content_bytes.decode("utf-8-sig")
        raw_text, hits = sanitize_untrusted_document_text(text)
        warnings.extend(hits)

    headings = _extract_headings(raw_text)
    key_topics = _extract_key_topics(raw_text, headings, columns)
    factual_sentences = _extract_factual_sentences(raw_text)
    is_synthetic = "synthetic demonstration document" in raw_text.lower() or "synthetic" in val.safe_filename.lower()

    meta = DocumentMetadata(
        doc_id=doc_id,
        filename=val.safe_filename,
        extension=ext,
        mime_type=val.detected_mime,
        size_bytes=val.size_bytes,
        page_count=page_count,
        row_count=row_count,
        columns=columns,
        headings=headings,
        key_topics=key_topics,
        is_synthetic=is_synthetic,
        injection_warnings=sorted(set(warnings)),
        char_count=len(raw_text),
    )
    return ProcessedDocument(
        metadata=meta,
        raw_text=raw_text,
        factual_sentences=factual_sentences,
        structured_records=structured_records,
    )


def process_documents_dir(documents_dir: Path) -> list[ProcessedDocument]:
    """Process all valid documents in a directory in deterministic order."""
    if not documents_dir.exists():
        return []
    docs: list[ProcessedDocument] = []
    for path in sorted(documents_dir.iterdir()):
        if path.is_file() and not path.name.startswith("."):
            docs.append(process_document_file(path))
    return docs


def chunk_documents(
    docs: list[ProcessedDocument],
    chunk_size: int = 550,
    chunk_overlap: int = 100,
) -> list[DocumentChunk]:
    """Split processed documents into overlapping chunks while preserving provenance."""
    safe_size = max(200, min(int(chunk_size), 2000))
    safe_overlap = max(0, min(int(chunk_overlap), safe_size // 2))
    all_chunks: list[DocumentChunk] = []

    for doc in docs:
        meta = doc.metadata
        if meta.extension == ".csv" and doc.structured_records:
            doc_chunks = _chunk_csv_records(doc, safe_size)
        else:
            doc_chunks = _chunk_prose(doc, safe_size, safe_overlap)
        meta.chunk_count = len(doc_chunks)
        all_chunks.extend(doc_chunks)

    return all_chunks


def _chunk_csv_records(doc: ProcessedDocument, target_chars: int) -> list[DocumentChunk]:
    chunks: list[DocumentChunk] = []
    header_prefix = f"Source CSV: {doc.metadata.filename} | Columns: {', '.join(doc.metadata.columns)}\n"
    buffer: list[str] = []
    start_row = 1
    current_len = len(header_prefix)

    for idx, rec in enumerate(doc.structured_records, start=1):
        line = f"Row {idx}: " + " | ".join(f"{k}={v}" for k, v in rec.items())
        if buffer and current_len + len(line) + 1 > target_chars:
            text = header_prefix + "\n".join(buffer)
            chunks.append(
                DocumentChunk(
                    chunk_id=f"{doc.metadata.doc_id}_c{len(chunks) + 1:03d}",
                    doc_id=doc.metadata.doc_id,
                    filename=doc.metadata.filename,
                    section="Tabular Records",
                    page_or_row=f"rows {start_row}-{idx - 1}",
                    text=text,
                    token_count=len(text.split()),
                    metadata=_extract_chunk_metadata(
                        doc,
                        "Tabular Records",
                        f"rows {start_row}-{idx - 1}",
                        text,
                        {"start_row": start_row, "end_row": idx - 1},
                    ),
                )
            )
            buffer = [line]
            start_row = idx
            current_len = len(header_prefix) + len(line)
        else:
            buffer.append(line)
            current_len += len(line) + 1

    if buffer:
        text = header_prefix + "\n".join(buffer)
        chunks.append(
            DocumentChunk(
                chunk_id=f"{doc.metadata.doc_id}_c{len(chunks) + 1:03d}",
                doc_id=doc.metadata.doc_id,
                filename=doc.metadata.filename,
                section="Tabular Records",
                page_or_row=f"rows {start_row}-{len(doc.structured_records)}",
                text=text,
                token_count=len(text.split()),
                metadata=_extract_chunk_metadata(
                    doc,
                    "Tabular Records",
                    f"rows {start_row}-{len(doc.structured_records)}",
                    text,
                    {"start_row": start_row, "end_row": len(doc.structured_records)},
                ),
            )
        )
    return chunks


def _unwrap_prose_text(raw_text: str, headings: list[str]) -> str:
    """
    Unwrap hard visual line breaks inside PDF/text paragraphs while preserving
    page markers, section headings, bullet items, numbered rules, and entity headers.
    """
    heading_set = {h.strip().lower() for h in headings if h.strip()}
    lines = raw_text.splitlines()
    out_blocks: list[str] = []
    current_line = ""

    def flush_line() -> None:
        nonlocal current_line
        if current_line.strip():
            out_blocks.append(current_line.strip())
        current_line = ""

    for raw_ln in lines:
        s = raw_ln.strip()
        if not s:
            flush_line()
            out_blocks.append("")
            continue
        if set(s).issubset({"=", "-", "_"}):
            flush_line()
            continue
        if "synthetic demonstration document" in s.lower() or "forgeai demo" in s.lower():
            flush_line()
            continue
        if re.search(r"\(Document ID:\s*[A-Z0-9\-]+\)\s*\(Page\s+\d+\)$", s):
            flush_line()
            continue

        is_page = bool(re.match(r"^\[Page\s+\d+\]$", s))
        is_heading = (
            s.lower() in heading_set
            or s.startswith("#")
            or bool(re.match(r"^\d+(?:\.\d+)?[\.\)]\s+[A-Z][A-Za-z0-9 &/\-()]{2,70}$", s) and not s.endswith("."))
        )
        is_bullet_or_entity = (
            bool(re.match(r"^[-*•]\s+", s))
            or bool(re.match(r"^[A-Z]{2,8}-\d{1,6}\s*[:\-—]", s))
            or bool(re.match(r"^(?:Effective|Version|Status|Superseded|Policy\s+ID)\s*:", s, re.I))
        )

        if is_page or is_heading:
            flush_line()
            out_blocks.append("")
            out_blocks.append(s)
            out_blocks.append("")
        elif is_bullet_or_entity:
            flush_line()
            current_line = s
        else:
            if current_line:
                current_line = f"{current_line} {s}"
            else:
                current_line = s

    flush_line()
    # Collapse 3+ newlines into double newline
    joined = "\n".join(out_blocks)
    return re.sub(r"\n{3,}", "\n\n", joined).strip()


def _extract_chunk_metadata(
    doc: ProcessedDocument,
    section: str,
    page_or_row: str,
    chunk_text: str,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    combined = f"{doc.metadata.filename} {section} {chunk_text}"
    entity_ids = sorted(set(re.findall(r"\b[A-Z]{2,8}-\d{1,6}(?:-[A-Z0-9]+)?\b", combined)))
    is_exclusion = bool(
        re.search(
            r"\b(scope\s+exclusion|excluded\s+information|does\s+not\s+authorize\s+sharing|does\s+not\s+contain\s+employee\s+salary)\b",
            combined,
            re.I,
        )
    )
    is_stale = bool(
        re.search(
            r"\b(superseded|deprecated|obsolete|archived|expired\s+policy|voided|do\s+not\s+use)\b",
            f"{doc.metadata.filename} {section} {chunk_text[:260]}",
            re.I,
        )
    )
    years = [int(y) for y in re.findall(r"\b(20[1-3]\d)\b", chunk_text)]
    effective_year = max(years) if years else None
    meta: dict[str, Any] = {
        "doc_id": doc.metadata.doc_id,
        "filename": doc.metadata.filename,
        "extension": doc.metadata.extension,
        "section": section,
        "page_or_row": page_or_row,
        "entity_ids": entity_ids,
        "is_exclusion_section": is_exclusion,
        "is_stale": is_stale,
        "effective_year": effective_year,
    }
    if extra:
        meta.update(extra)
    return meta


def _chunk_prose(doc: ProcessedDocument, chunk_size: int, chunk_overlap: int) -> list[DocumentChunk]:
    raw_text = doc.raw_text.strip()
    if not raw_text:
        return []

    text = _unwrap_prose_text(raw_text, doc.metadata.headings)
    if not text:
        text = raw_text

    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    chunks: list[DocumentChunk] = []
    current_parts: list[str] = []
    current_len = 0
    current_section = doc.metadata.headings[0] if doc.metadata.headings else "General"
    current_page = "1"

    def flush_chunk() -> None:
        nonlocal current_parts, current_len
        if not current_parts:
            return
        chunk_text = "\n\n".join(current_parts).strip()
        chunks.append(
            DocumentChunk(
                chunk_id=f"{doc.metadata.doc_id}_c{len(chunks) + 1:03d}",
                doc_id=doc.metadata.doc_id,
                filename=doc.metadata.filename,
                section=current_section,
                page_or_row=current_page,
                text=chunk_text,
                token_count=len(chunk_text.split()),
                metadata=_extract_chunk_metadata(doc, current_section, current_page, chunk_text),
            )
        )
        if chunk_overlap > 0 and len(current_parts) > 1:
            tail = current_parts[-1]
            if len(tail) <= chunk_overlap * 2:
                current_parts = [tail]
                current_len = len(tail)
                return
        current_parts = []
        current_len = 0

    for para in paragraphs:
        page_match = re.match(r"^\[Page\s+(\d+)\]", para)
        if page_match:
            current_page = page_match.group(1)
            para = re.sub(r"^\[Page\s+\d+\]\s*", "", para).strip()
            if not para:
                continue

        first_line = para.splitlines()[0].strip()
        if len(first_line) <= 80 and not first_line.endswith("."):
            for h in doc.metadata.headings:
                if h.lower() in first_line.lower():
                    current_section = h
                    break
            else:
                if re.match(r"^[A-Z]{2,8}-\d{1,6}\s*:", first_line):
                    current_section = first_line[:75]

        if len(para) > chunk_size:
            if current_parts:
                flush_chunk()
            # Split oversized paragraph along logical lines / sentences so words are never cut mid-token
            units = [u.strip() for u in re.split(r"\n|(?<=[.!?])\s+", para) if u.strip()]
            buf: list[str] = []
            buf_len = 0
            for unit in units:
                if buf and buf_len + len(unit) + 1 > chunk_size:
                    piece = "\n".join(buf).strip()
                    chunks.append(
                        DocumentChunk(
                            chunk_id=f"{doc.metadata.doc_id}_c{len(chunks) + 1:03d}",
                            doc_id=doc.metadata.doc_id,
                            filename=doc.metadata.filename,
                            section=current_section,
                            page_or_row=current_page,
                            text=piece,
                            token_count=len(piece.split()),
                            metadata=_extract_chunk_metadata(doc, current_section, current_page, piece),
                        )
                    )
                    buf = [buf[-1], unit] if chunk_overlap > 0 and len(buf[-1]) <= chunk_overlap * 2 else [unit]
                    buf_len = sum(len(x) + 1 for x in buf)
                else:
                    buf.append(unit)
                    buf_len += len(unit) + 1
            if buf:
                piece = "\n".join(buf).strip()
                chunks.append(
                    DocumentChunk(
                        chunk_id=f"{doc.metadata.doc_id}_c{len(chunks) + 1:03d}",
                        doc_id=doc.metadata.doc_id,
                        filename=doc.metadata.filename,
                        section=current_section,
                        page_or_row=current_page,
                        text=piece,
                        token_count=len(piece.split()),
                        metadata=_extract_chunk_metadata(doc, current_section, current_page, piece),
                    )
                )
            current_parts = []
            current_len = 0
            continue

        if current_parts and current_len + len(para) + 2 > chunk_size:
            flush_chunk()

        current_parts.append(para)
        current_len += len(para) + 2

    flush_chunk()
    return chunks
