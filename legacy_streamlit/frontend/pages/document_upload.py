"""Page 3: Document Upload & Corpus Inspector."""

from __future__ import annotations

import html
import streamlit as st

from backend.core.security import SecurityValidationError
from backend.services.run_service import RunService
from frontend.components.styles import render_html_table, render_page_header, status_badge


def render(service: RunService, active_run_id: str | None) -> None:
    render_page_header(
        "Document Upload & Corpus Inspector",
        "Validate uploads (extension allowlist, MIME/magic headers, size limits) and inspect parsed schemas, headings, and injection scans.",
        badge_text="Security & Ingestion",
        badge_tone="blue",
    )

    with st.expander("Upload & Validate New Documents into a Run", expanded=not bool(active_run_id)):
        brief = st.text_input(
            "Brief for uploaded documents",
            value="I need an assistant grounded in the uploaded documents.",
        )
        files = st.file_uploader(
            "Select files (PDF, CSV, TXT, MD, JSON — max 15 MB each)",
            type=["pdf", "csv", "txt", "md", "json"],
            accept_multiple_files=True,
            key="doc_page_uploader",
        )
        if st.button("Validate & Ingest Documents", type="primary"):
            if not files:
                st.error("Select at least one file to upload.")
            else:
                try:
                    res = service.create_run(
                        brief=brief.strip(),
                        files=[(f.name, f.getvalue()) for f in files],
                    )
                    st.session_state["active_run_id"] = res["run_id"]
                    st.session_state["wizard_run_id"] = res["run_id"]
                    active_run_id = res["run_id"]
                    st.success(f"Validated and ingested {len(res['documents'])} document(s) into `{active_run_id}`.")
                    st.rerun()
                except (SecurityValidationError, ValueError) as exc:
                    st.error(f"Security/validation check rejected file: {exc}")

    if not active_run_id:
        st.info("Select an active run in the sidebar to inspect its documents.")
        return

    bundle = service.load_run(active_run_id)
    docs = bundle.get("processed_documents") or []
    if not docs:
        st.warning("No processed documents recorded for this run.")
        return

    st.markdown(f"### Document Inventory (`{active_run_id}`)")
    render_html_table(
        headers=["Filename", "Type & Size", "Pages / Rows / Chunks", "Provenance & Scan"],
        rows=[
            [
                html.escape(d["metadata"]["filename"]),
                f"{html.escape(d['metadata']['mime_type'])} · {round(d['metadata']['size_bytes'] / 1024, 1)} KB",
                f"{d['metadata'].get('page_count', 1)} pg / {d['metadata'].get('row_count', 0)} rows / {d['metadata'].get('chunk_count', 0)} chunks",
                (status_badge("Synthetic Demo", "purple") if d["metadata"].get("is_synthetic") else status_badge("User Upload", "blue"))
                + " "
                + (status_badge("Clean", "green") if not d["metadata"].get("injection_warnings") else status_badge(f"{len(d['metadata']['injection_warnings'])} Neutralized", "amber")),
            ]
            for d in docs
        ],
        raw_html_cols={3},
    )

    for d in docs:
        m = d["metadata"]
        with st.expander(f"{m['filename']} — {m['mime_type']} ({m['char_count']:,} chars)"):
            st.write("**Key Topics:**", ", ".join(m.get("key_topics", [])) or "None")
            if m.get("columns"):
                st.write("**CSV Columns:**", ", ".join(m["columns"]))
            if m.get("headings"):
                st.write("**Detected Headings:**", ", ".join(m["headings"][:12]))
            if m.get("injection_warnings"):
                st.warning(f"Prompt-injection patterns neutralized: {m['injection_warnings']}")
            st.text_area(
                "Extracted Content Preview",
                value=d.get("raw_text", "")[:2500],
                height=180,
                disabled=True,
                key=f"prev_{m['doc_id']}",
            )
