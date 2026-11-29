"""Tests for ChromaDB persistence and HybridRetriever."""

from __future__ import annotations

from pathlib import Path

from backend.models.schemas import DocumentChunk, RetrievalConfig
from engine.retrieval import HybridRetriever


def test_hybrid_retrieval_and_rebuild(tmp_path: Path) -> None:
    chunks = [
        DocumentChunk(
            chunk_id="c1",
            doc_id="d1",
            filename="manual.txt",
            section="Fuel System",
            page_or_row="1",
            text="Part SP-777 operates at 350 bar injection pressure with Viton seals.",
        ),
        DocumentChunk(
            chunk_id="c2",
            doc_id="d1",
            filename="manual.txt",
            section="Warranty",
            page_or_row="2",
            text="Standard component warranty is 18 months from commissioning.",
        ),
    ]
    retriever = HybridRetriever(index_dir=tmp_path / "chroma", chunks=chunks)
    retriever.rebuild_index(chunks)

    cfg = RetrievalConfig(top_k=2, similarity_threshold=0.05)
    hits = retriever.retrieve("What pressure does SP-777 operate at?", cfg)
    assert len(hits) >= 1
    assert hits[0].chunk_id == "c1"

    # Reopen from persisted directory without passing chunks in constructor
    reloaded = HybridRetriever(index_dir=tmp_path / "chroma")
    hits2 = reloaded.retrieve("component warranty months", cfg)
    assert len(hits2) >= 1
    assert any(h.chunk_id == "c2" for h in hits2)
