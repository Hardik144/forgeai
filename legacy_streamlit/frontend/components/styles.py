"""Polished AI SaaS CSS theme and reusable UI components for ForgeAI."""

from __future__ import annotations

import html
from typing import Iterable

import streamlit as st


def inject_custom_css() -> None:
    """Inject clean off-white content canvas + dark navy sidebar + blue/purple SaaS styling."""
    st.markdown(
        """<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');

:root {
    --bg-canvas: #F8FAFC;
    --bg-card: #FFFFFF;
    --bg-sidebar: #0F172A;
    --bg-sidebar-card: #1E293B;
    --border-sidebar: #334155;
    --text-navy: #0F172A;
    --text-slate: #475569;
    --text-sidebar: #F1F5F9;
    --text-sidebar-muted: #94A3B8;
    --border-subtle: #E2E8F0;
    --accent-blue: #2563EB;
    --accent-purple: #7C3AED;
}

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
}

/* Off-white content area & bottom chat bar */
.stApp,
[data-testid="stAppViewContainer"],
[data-testid="stHeader"],
[data-testid="stBottom"],
[data-testid="stBottom"] > div {
    background-color: var(--bg-canvas) !important;
    color: var(--text-navy);
}

[data-testid="stMainBlockContainer"] .block-container {
    padding: 1.35rem 1.85rem 2.5rem 1.85rem;
    max-width: 1440px;
}

/* Main content typography (explicitly exclude alerts, buttons, badges, code blocks) */
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] h1,
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] h2,
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] h3,
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] h4,
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] p,
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] li,
[data-testid="stMainBlockContainer"] [data-testid="stWidgetLabel"] p,
[data-testid="stMainBlockContainer"] label p {
    color: var(--text-navy) !important;
}

/* Inline code in main area */
[data-testid="stMainBlockContainer"] [data-testid="stMarkdownContainer"] code,
.forge-table code,
.forge-card code {
    background-color: #EFF6FF !important;
    color: #1E3A8A !important;
    padding: 0.12rem 0.38rem;
    border-radius: 5px;
    font-size: 0.82em;
    font-family: 'JetBrains Mono', monospace !important;
}

/* Immediately hide transitioning stale elements from previous page renders */
[data-stale="true"] {
    display: none !important;
}

/* Light theme override for Streamlit inputs, selectboxes, expanders, tabs */
[data-testid="stMainBlockContainer"] [data-baseweb="select"],
[data-testid="stMainBlockContainer"] [data-baseweb="select"] > div,
[data-testid="stMainBlockContainer"] [data-baseweb="select"] > div > div,
[data-testid="stMainBlockContainer"] div[data-testid="stSelectbox"] [data-baseweb="select"] > div,
[data-testid="stMainBlockContainer"] [data-baseweb="input"],
[data-testid="stMainBlockContainer"] [data-baseweb="input"] > div,
[data-testid="stMainBlockContainer"] [data-baseweb="base-input"],
[data-testid="stMainBlockContainer"] [data-baseweb="base-input"] > input,
[data-testid="stMainBlockContainer"] div[data-testid="stTextInput"] div[data-baseweb="base-input"],
[data-testid="stMainBlockContainer"] div[data-testid="stTextInput"] input,
[data-testid="stMainBlockContainer"] [data-baseweb="textarea"],
[data-testid="stMainBlockContainer"] [data-baseweb="textarea"] > div,
[data-testid="stMainBlockContainer"] [data-testid="stTextInputRootElement"] div,
[data-testid="stMainBlockContainer"] [data-testid="stTextArea"] div,
[data-testid="stMainBlockContainer"] input,
[data-testid="stMainBlockContainer"] textarea {
    background-color: #FFFFFF !important;
    background: #FFFFFF !important;
    color: #0F172A !important;
}

[data-testid="stMainBlockContainer"] [data-baseweb="select"] > div,
[data-testid="stMainBlockContainer"] [data-baseweb="base-input"],
[data-testid="stMainBlockContainer"] [data-baseweb="textarea"] > div {
    border: 1px solid #CBD5E1 !important;
    border-radius: 8px !important;
}

[data-testid="stMainBlockContainer"] input,
[data-testid="stMainBlockContainer"] textarea,
[data-testid="stMainBlockContainer"] [data-baseweb="select"] span,
[data-testid="stMainBlockContainer"] [data-baseweb="select"] div {
    color: #0F172A !important;
    -webkit-text-fill-color: #0F172A !important;
}

[data-testid="stMainBlockContainer"] textarea::placeholder,
[data-testid="stMainBlockContainer"] input::placeholder {
    color: #64748B !important;
    -webkit-text-fill-color: #64748B !important;
}

[data-testid="stMainBlockContainer"] [data-baseweb="select"] svg {
    fill: #334155 !important;
}

[data-testid="stExpander"] {
    background-color: #FFFFFF !important;
    border: 1px solid var(--border-subtle) !important;
    border-radius: 10px !important;
}

[data-testid="stExpander"] summary p {
    color: #0F172A !important;
    font-weight: 600 !important;
}

/* Alert boxes (st.info, st.warning, st.success, st.error) — crisp light contrast */
[data-testid="stAlert"],
[data-testid="stAlertContainer"],
[data-testid="stAlert"] > div,
div[role="alert"] {
    background-color: #EFF6FF !important;
    background: #EFF6FF !important;
    border: 1px solid #BFDBFE !important;
    border-radius: 10px !important;
    color: #0F172A !important;
}
[data-testid="stAlert"] p,
[data-testid="stAlert"] span,
[data-testid="stAlert"] strong,
div[role="alert"] p,
div[role="alert"] span {
    color: #0F172A !important;
}
[data-testid="stAlert"] code,
div[role="alert"] code {
    background-color: #DBEAFE !important;
    color: #1E3A8A !important;
}

/* Buttons: primary = crisp blue with white text; secondary/download/uploader = crisp white with navy text */
.stButton > button[kind="primary"],
[data-testid="baseButton-primary"],
[data-testid="stBaseButton-primary"] {
    background-color: var(--accent-blue) !important;
    background: var(--accent-blue) !important;
    color: #FFFFFF !important;
    border: 1px solid var(--accent-blue) !important;
    border-radius: 8px !important;
    font-weight: 600 !important;
}
.stButton > button[kind="primary"] p,
[data-testid="baseButton-primary"] p,
[data-testid="stBaseButton-primary"] p {
    color: #FFFFFF !important;
}

.stButton > button[kind="secondary"],
[data-testid="baseButton-secondary"],
[data-testid="stBaseButton-secondary"],
[data-testid="stMainBlockContainer"] button:not([kind="primary"]):not([data-testid="stBaseButton-primary"]),
[data-testid="stDownloadButton"] button,
[data-testid="stFileUploaderDropzone"] button {
    background-color: #FFFFFF !important;
    background: #FFFFFF !important;
    color: #0F172A !important;
    border: 1px solid #CBD5E1 !important;
    border-radius: 8px !important;
    font-weight: 600 !important;
}
.stButton > button[kind="secondary"] p,
[data-testid="baseButton-secondary"] p,
[data-testid="stBaseButton-secondary"] p,
[data-testid="stMainBlockContainer"] button:not([kind="primary"]):not([data-testid="stBaseButton-primary"]) p,
[data-testid="stDownloadButton"] button p,
[data-testid="stFileUploaderDropzone"] button p {
    color: #0F172A !important;
}
.stButton > button[kind="secondary"]:hover,
[data-testid="stBaseButton-secondary"]:hover,
[data-testid="stDownloadButton"] button:hover {
    background-color: #F1F5F9 !important;
    border-color: #94A3B8 !important;
}

/* Custom SaaS Callout Banner (never affected by OS dark mode) */
.forge-callout {
    border-radius: 10px;
    padding: 0.85rem 1.1rem;
    margin-bottom: 1rem;
    font-size: 0.88rem;
    line-height: 1.5;
    color: #0F172A !important;
    border: 1px solid #BFDBFE;
    background-color: #EFF6FF;
}
.forge-callout-warning {
    border-color: #FDE68A;
    background-color: #FFFBEB;
}
.forge-callout-success {
    border-color: #A7F3D0;
    background-color: #ECFDF5;
}
.forge-callout-error {
    border-color: #FECACA;
    background-color: #FEF2F2;
}
.forge-callout code {
    background-color: rgba(15, 23, 42, 0.08) !important;
    color: #0F172A !important;
    padding: 0.1rem 0.35rem;
    border-radius: 4px;
}

[data-testid="stFileUploaderDropzone"] {
    background-color: #FFFFFF !important;
    border: 1px dashed #94A3B8 !important;
    border-radius: 10px !important;
    color: #0F172A !important;
}
[data-testid="stFileUploaderDropzone"] span,
[data-testid="stFileUploaderDropzone"] small {
    color: #475569 !important;
}

/* Dark Navy Sidebar */
section[data-testid="stSidebar"] {
    background-color: var(--bg-sidebar) !important;
    border-right: 1px solid #1E293B !important;
}

section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h1,
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h2,
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] h3,
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] p,
section[data-testid="stSidebar"] .stRadio label p {
    color: var(--text-sidebar) !important;
}

section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {
    color: #CBD5E1 !important;
    font-size: 0.80rem !important;
}

section[data-testid="stSidebar"] hr {
    border-color: var(--border-sidebar) !important;
    margin: 0.7rem 0 !important;
}

section[data-testid="stSidebar"] .stRadio > div {
    gap: 0.18rem;
}

section[data-testid="stSidebar"] .stRadio label {
    padding: 0.34rem 0.6rem;
    border-radius: 8px;
    transition: background-color 0.15s ease;
}

section[data-testid="stSidebar"] .stRadio label:hover {
    background-color: #1E293B;
}

/* Native st.navigation sidebar links */
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a,
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] span {
    color: #E2E8F0 !important;
    font-weight: 500 !important;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a:hover {
    background-color: #1E293B !important;
    border-radius: 8px;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a[aria-current="page"] {
    background-color: #1E3A8A !important;
    border-radius: 8px;
}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] a[aria-current="page"] span {
    color: #FFFFFF !important;
    font-weight: 600 !important;
}

section[data-testid="stSidebar"] [data-baseweb="select"] > div {
    background-color: var(--bg-sidebar-card) !important;
    border: 1px solid var(--border-sidebar) !important;
    border-radius: 8px !important;
    color: #F8FAFC !important;
}

section[data-testid="stSidebar"] [data-baseweb="select"] span,
section[data-testid="stSidebar"] [data-baseweb="select"] div {
    color: #F8FAFC !important;
    -webkit-text-fill-color: #F8FAFC !important;
}

section[data-testid="stSidebar"] [data-baseweb="select"] svg {
    fill: #CBD5E1 !important;
}

/* Sidebar telemetry card */
.sidebar-telemetry {
    background-color: var(--bg-sidebar-card);
    border: 1px solid var(--border-sidebar);
    border-radius: 10px;
    padding: 0.85rem 0.95rem;
    margin-top: 0.55rem;
    font-size: 0.78rem;
    line-height: 1.5;
    color: #E2E8F0;
}

.sidebar-telemetry .st-row {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
    margin-bottom: 0.3rem;
}

.sidebar-telemetry .st-key {
    color: #94A3B8;
}

.sidebar-telemetry .st-val {
    color: #F8FAFC;
    font-weight: 600;
    text-align: right;
}

/* Clean Flat Page Header */
.forge-header {
    background-color: #FFFFFF;
    border: 1px solid var(--border-subtle);
    border-left: 4px solid var(--accent-blue);
    border-radius: 12px;
    padding: 1.1rem 1.4rem;
    margin-bottom: 1.1rem;
    box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
}

.forge-header-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    flex-wrap: wrap;
}

.forge-header h1 {
    margin: 0 !important;
    font-size: 1.45rem !important;
    font-weight: 700 !important;
    color: var(--text-navy) !important;
    letter-spacing: -0.02em;
}

.forge-header p {
    margin: 0.3rem 0 0 0 !important;
    color: var(--text-slate) !important;
    font-size: 0.90rem !important;
}

/* Responsive CSS-Grid KPI Cards */
.kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
    gap: 0.85rem;
    margin-bottom: 1.15rem;
}

.kpi-card {
    background-color: #FFFFFF;
    border: 1px solid var(--border-subtle);
    border-top: 3px solid var(--accent-blue);
    border-radius: 10px;
    padding: 0.85rem 1rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}

.kpi-card.purple-accent {
    border-top-color: var(--accent-purple);
}

.kpi-label {
    font-size: 0.72rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    color: var(--text-slate);
    margin-bottom: 0.32rem;
}

.kpi-value {
    font-size: 1.5rem;
    font-weight: 700;
    color: var(--text-navy);
    line-height: 1.15;
    white-space: nowrap;
}

.kpi-sub {
    font-size: 0.75rem;
    color: var(--accent-blue);
    margin-top: 0.22rem;
}

/* Clean Surface Cards */
.forge-card {
    background-color: #FFFFFF;
    border: 1px solid var(--border-subtle);
    border-radius: 10px;
    padding: 1rem 1.15rem;
    margin-bottom: 0.85rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
    color: var(--text-navy);
}

/* Clean Responsive HTML Tables */
.forge-table-wrap {
    background-color: #FFFFFF;
    border: 1px solid var(--border-subtle);
    border-radius: 10px;
    overflow-x: auto;
    margin-bottom: 1rem;
    box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}

table.forge-table {
    width: 100%;
    border-collapse: collapse;
    font-size: 0.82rem;
    text-align: left;
}

table.forge-table thead th {
    background-color: #F1F5F9;
    color: #0F172A;
    font-weight: 600;
    font-size: 0.73rem;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    padding: 0.62rem 0.72rem;
    border-bottom: 1px solid var(--border-subtle);
    white-space: normal;
}

table.forge-table tbody td {
    padding: 0.58rem 0.72rem;
    color: #1E293B;
    border-bottom: 1px solid #F1F5F9;
    vertical-align: top;
}

.forge-table .badge {
    white-space: normal;
    text-align: center;
    line-height: 1.25;
}

table.forge-table tbody tr:last-child td {
    border-bottom: none;
}

table.forge-table tbody tr:hover {
    background-color: #F8FAFC;
}

/* Pipeline Stepper */
.pipeline-stepper {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(145px, 1fr));
    gap: 0.5rem;
    margin-bottom: 1rem;
}

.step-pill {
    background: #FFFFFF;
    border: 1px solid var(--border-subtle);
    border-radius: 8px;
    padding: 0.52rem 0.7rem;
    font-size: 0.76rem;
    font-weight: 600;
    color: var(--text-slate);
    display: flex;
    align-items: center;
    gap: 0.4rem;
}

.step-pill.done {
    background: #ECFDF5;
    border-color: #A7F3D0;
    color: #047857;
}

.step-pill.active {
    background: #EFF6FF;
    border-color: #93C5FD;
    color: #1D4ED8;
}

.step-pill.error {
    background: #FEF2F2;
    border-color: #FECACA;
    color: #B91C1C;
}

/* Badges (!important ensures dark sidebar rules never override pill text color) */
.badge {
    display: inline-block;
    padding: 0.16rem 0.55rem;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 600;
    white-space: nowrap;
}

.badge-blue { background: #EFF6FF !important; color: #1D4ED8 !important; border: 1px solid #BFDBFE !important; }
.badge-purple { background: #F5F3FF !important; color: #6D28D9 !important; border: 1px solid #DDD6FE !important; }
.badge-green { background: #ECFDF5 !important; color: #047857 !important; border: 1px solid #A7F3D0 !important; }
.badge-amber { background: #FFFBEB !important; color: #92400E !important; border: 1px solid #FDE68A !important; }
.badge-red { background: #FEF2F2 !important; color: #B91C1C !important; border: 1px solid #FECACA !important; }
.badge-slate { background: #F1F5F9 !important; color: #334155 !important; border: 1px solid #CBD5E1 !important; }

code, pre {
    font-family: 'JetBrains Mono', monospace !important;
}
</style>""",
        unsafe_allow_html=True,
    )


def status_badge(text: str, tone: str = "blue") -> str:
    return f'<span class="badge badge-{tone}">{html.escape(text)}</span>'


def render_page_header(title: str, subtitle: str, badge_text: str = "", badge_tone: str = "blue") -> None:
    badge_html = status_badge(badge_text, badge_tone) if badge_text else ""
    html_str = (
        f'<div class="forge-header">'
        f'<div class="forge-header-top">'
        f'<h1>{html.escape(title)}</h1>'
        f'<div>{badge_html}</div>'
        f'</div>'
        f'<p>{html.escape(subtitle)}</p>'
        f'</div>'
    )
    st.markdown(html_str, unsafe_allow_html=True)


def render_kpi_row(items: list[tuple[str, str, str]]) -> None:
    cards: list[str] = []
    for idx, (label, value, sub) in enumerate(items):
        accent_cls = " purple-accent" if idx % 2 == 1 else ""
        cards.append(
            f'<div class="kpi-card{accent_cls}">'
            f'<div class="kpi-label">{html.escape(label)}</div>'
            f'<div class="kpi-value">{html.escape(value)}</div>'
            f'<div class="kpi-sub">{html.escape(sub)}</div>'
            f'</div>'
        )
    st.markdown(f'<div class="kpi-grid">{"".join(cards)}</div>', unsafe_allow_html=True)


def render_html_table(headers: list[str], rows: Iterable[list[str]], raw_html_cols: set[int] | None = None) -> None:
    """Render a clean, responsive HTML table without clipping or Markdown code-block indentation bugs."""
    raw_cols = raw_html_cols or set()
    th_html = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
    tr_html_list: list[str] = []
    for row in rows:
        tds: list[str] = []
        for idx, cell in enumerate(row):
            content = str(cell) if idx in raw_cols else html.escape(str(cell))
            tds.append(f"<td>{content}</td>")
        tr_html_list.append(f"<tr>{''.join(tds)}</tr>")
    body = "".join(tr_html_list) if tr_html_list else f'<tr><td colspan="{len(headers)}">No records found.</td></tr>'
    table_html = (
        f'<div class="forge-table-wrap">'
        f'<table class="forge-table"><thead><tr>{th_html}</tr></thead><tbody>{body}</tbody></table>'
        f'</div>'
    )
    st.markdown(table_html, unsafe_allow_html=True)


def render_pipeline_stepper(steps: list[tuple[str, str]]) -> None:
    """Render horizontal workflow progress pills. Status in {done, active, pending, error}."""
    icon_map = {"done": "✓", "active": "●", "pending": "○", "error": "!"}
    pills = [
        f'<div class="step-pill {html.escape(state)}"><span>{icon_map.get(state, "○")}</span><span>{html.escape(label)}</span></div>'
        for label, state in steps
    ]
    st.markdown(f'<div class="pipeline-stepper">{"".join(pills)}</div>', unsafe_allow_html=True)


def render_callout(title: str, body: str, tone: str = "info") -> None:
    """Render a light-surface SaaS callout banner (immune to browser dark-mode overrides)."""
    cls = f"forge-callout forge-callout-{tone}" if tone in {"warning", "success", "error"} else "forge-callout"
    st.markdown(
        f'<div class="{cls}"><strong>{html.escape(title)}:</strong> {html.escape(body)}</div>',
        unsafe_allow_html=True,
    )
