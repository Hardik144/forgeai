"""CSV Lookup tool for structured tabular search across uploaded CSV documents."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pandas as pd

from tools.base import BaseTool, ToolResult


class CSVLookupTool(BaseTool):
    """Searches CSV files in a run's document directory and returns structured records."""

    name = "csv_lookup"
    description = (
        "Search structured CSV tables or catalogues by keyword, part/item code, or column filter "
        "and return matching rows with source filename."
    )
    parameters_schema = {
        "query": "Free-text search string or ID/part code to match across CSV columns",
        "documents_dir": "Path to the run's documents directory",
        "filename": "Optional specific CSV filename to restrict search",
        "filters": "Optional dict of {column_name: value} substring filters",
        "limit": "Max rows to return (default 8, max 25)",
    }

    def run(
        self,
        query: str = "",
        documents_dir: str | Path | None = None,
        filename: str | None = None,
        filters: dict[str, Any] | None = None,
        limit: int = 8,
        **_: Any,
    ) -> ToolResult:
        if not documents_dir:
            return ToolResult(
                tool_name=self.name,
                ok=False,
                error="documents_dir is required for csv_lookup.",
            )

        base_dir = Path(documents_dir)
        if not base_dir.exists() or not base_dir.is_dir():
            return ToolResult(
                tool_name=self.name,
                ok=False,
                error=f"Documents directory does not exist: {base_dir}",
            )

        csv_files = sorted(p for p in base_dir.iterdir() if p.is_file() and p.suffix.lower() == ".csv")
        if filename:
            safe_name = Path(filename).name
            csv_files = [p for p in csv_files if p.name == safe_name]

        if not csv_files:
            return ToolResult(
                tool_name=self.name,
                ok=False,
                error="No matching CSV files found in this run's document collection.",
            )

        clamped_limit = max(1, min(int(limit), 25))
        terms = [t for t in re.findall(r"[A-Za-z0-9\-_]+", query.lower()) if len(t) >= 2]
        scored_records: list[tuple[float, dict[str, Any], str]] = []

        for csv_path in csv_files:
            try:
                df = pd.read_csv(csv_path, dtype=str).fillna("")
            except Exception as exc:
                return ToolResult(
                    tool_name=self.name,
                    ok=False,
                    error=f"Failed to read CSV {csv_path.name}: {exc}",
                )

            if filters:
                for col, val in filters.items():
                    if col in df.columns:
                        df = df[df[col].str.lower().str.contains(str(val).lower(), regex=False, na=False)]

            for _, row in df.iterrows():
                row_dict = {str(k): str(v) for k, v in row.to_dict().items()}
                row_blob = " ".join(row_dict.values()).lower()
                if not terms:
                    score = 1.0
                else:
                    exact_hits = sum(1 for t in terms if t in row_blob)
                    if exact_hits == 0:
                        continue
                    # Boost exact ID / hyphenated code matches
                    code_boost = sum(
                        1.5
                        for t in terms
                        if ("-" in t or any(c.isdigit() for c in t)) and t in row_blob
                    )
                    score = exact_hits / len(terms) + code_boost
                scored_records.append((score, row_dict, csv_path.name))

        scored_records.sort(key=lambda item: item[0], reverse=True)
        top_records = scored_records[:clamped_limit]

        if not top_records:
            return ToolResult(
                tool_name=self.name,
                ok=True,
                data={"matches": [], "total_matches": 0},
                summary=f"No CSV records matched query '{query}'.",
                source=", ".join(p.name for p in csv_files),
            )

        matches = [{"source_file": src, "score": round(sc, 3), "record": rec} for sc, rec, src in top_records]
        sources = sorted({m["source_file"] for m in matches})
        summary_lines = [
            f"{m['source_file']}: " + ", ".join(f"{k}={v}" for k, v in list(m["record"].items())[:6])
            for m in matches[:5]
        ]
        return ToolResult(
            tool_name=self.name,
            ok=True,
            data={"matches": matches, "total_matches": len(scored_records)},
            summary=" | ".join(summary_lines),
            source=", ".join(sources),
        )
