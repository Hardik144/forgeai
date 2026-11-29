"""ForgeAI — The Agent That Builds Agents (Streamlit Native Multipage SaaS App)."""

from __future__ import annotations

import streamlit as st

st.set_page_config(
    page_title="ForgeAI — Agent Factory",
    page_icon="⚒️",
    layout="wide",
    initial_sidebar_state="expanded",
)

PAGE_SPECS = [
    ("Overview Dashboard", "📊", "overview", "frontend/nav_pages/01_overview.py", True),
    ("Create New Agent", "✨", "create_agent", "frontend/nav_pages/02_create_agent.py", False),
    ("Document Upload", "📄", "document_upload", "frontend/nav_pages/03_document_upload.py", False),
    ("Requirements & Groundability", "🛡️", "requirements_groundability", "frontend/nav_pages/04_requirements_review.py", False),
    ("Agent Configuration", "⚙️", "agent_config", "frontend/nav_pages/05_agent_config.py", False),
    ("Evaluation Dashboard", "🧪", "evaluation_dashboard", "frontend/nav_pages/06_evaluation_dashboard.py", False),
    ("Optimization History", "🔁", "optimization_history", "frontend/nav_pages/07_optimization_history.py", False),
    ("Generated Agent Playground", "💬", "agent_playground", "frontend/nav_pages/08_agent_chat.py", False),
    ("Run Reports & Exports", "📦", "run_reports", "frontend/nav_pages/09_run_reports.py", False),
]


def main() -> None:
    pages_by_label: dict[str, st.Page] = {}
    st_pages: list[st.Page] = []

    for title, icon, slug, script_path, is_default in PAGE_SPECS:
        page_obj = st.Page(
            script_path,
            title=title,
            icon=icon,
            url_path=slug,
            default=is_default,
        )
        st_pages.append(page_obj)
        pages_by_label[f"{icon} {title}"] = page_obj
        pages_by_label[title] = page_obj

    nav_target = st.session_state.pop("nav_target", None)
    if nav_target and nav_target in pages_by_label:
        st.switch_page(pages_by_label[nav_target])

    current_page = st.navigation(st_pages, position="sidebar")
    current_page.run()


if __name__ == "__main__":
    main()
