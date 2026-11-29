"""Page 8: Generated Agent Playground (Domain-Agnostic Generic Chat Runner)."""

from __future__ import annotations

import html
import streamlit as st

from backend.services.run_service import RunService
from frontend.components.styles import render_page_header, status_badge


def render(service: RunService, active_run_id: str | None) -> None:
    render_page_header(
        "Generated Agent Playground",
        "Interact with any built agent through the single generic GenericChatRunner with live source citations, tool call traces, and refusal guards.",
        badge_text="Module 8 Runtime",
        badge_tone="blue",
    )

    runs = [r for r in service.list_runs() if r.get("has_agent")]
    if not runs:
        st.info("No generated agents found yet. Build an agent in **Create New Agent** first.")
        return

    agent_options = [f"{r.get('agent_name', r['run_id'])} ({r['run_id']})" for r in runs]
    run_ids = [r["run_id"] for r in runs]
    default_idx = run_ids.index(active_run_id) if active_run_id in run_ids else 0

    col_sel, col_clr = st.columns([3.0, 1.2])
    with col_sel:
        chosen_opt = st.selectbox("Select Generated Agent", agent_options, index=default_idx)
        selected_run_id = run_ids[agent_options.index(chosen_opt)]
        st.session_state["active_run_id"] = selected_run_id
    with col_clr:
        st.write("")
        st.write("")
        chat_key = f"chat_history_{selected_run_id}"
        if st.button("Clear Chat", use_container_width=True):
            st.session_state[chat_key] = []
            st.rerun()

    bundle = service.load_run(selected_run_id)
    ag = bundle["agent_definition"]
    ds = bundle.get("eval_dataset") or {}

    tools = ag.get("selected_tools") or []
    tools_badges = " ".join(status_badge(t, "blue") for t in tools) if tools else status_badge("retrieval_only", "slate")
    mode_badge = status_badge("Live LLM", "green") if ag.get("execution_mode") == "llm" else status_badge("Deterministic Fallback", "amber")

    st.markdown(
        f'<div class="forge-card">'
        f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:0.5rem;">'
        f'<div><strong>{html.escape(ag["agent_name"])}</strong> &nbsp; <span style="color:#475569;">v{ag["version"]} · {html.escape(ag["domain"])}</span></div>'
        f'<div>{tools_badges} {mode_badge}</div>'
        f'</div>'
        f'<p style="margin:0.45rem 0 0 0; color:#475569; font-size:0.88rem;">{html.escape(ag.get("description", ""))}</p>'
        f'</div>',
        unsafe_allow_html=True,
    )

    with st.expander("Agent Scope & Known Limitations"):
        st.write("**Allowed Topics:**", ", ".join(ag.get("allowed_topics", [])[:8]) or "—")
        st.write("**Restricted Topics:**", ", ".join(ag.get("restricted_topics", [])[:8]) or "—")
        for lim in ag.get("known_limitations", []):
            st.markdown(f"- {lim}")

    # Dynamic sample prompts derived strictly from the active agent's own eval_dataset.json (zero hardcoding)
    sample_cases: list[tuple[str, str]] = []
    for cat_label, cat_key in [("Sample Answerable", "answerable"), ("Sample Multi-Doc", "multi_document"), ("Sample Out-of-Scope", "out_of_scope")]:
        match = next((c for c in ds.get("cases", []) if c.get("category") == cat_key), None)
        if match:
            sample_cases.append((cat_label, match["question"]))

    if sample_cases:
        st.caption("Try a question derived from this agent's corpus:")
        q_cols = st.columns(len(sample_cases))
        for idx, (label, q_text) in enumerate(sample_cases):
            with q_cols[idx]:
                if st.button(f"{label}", key=f"sample_btn_{selected_run_id}_{idx}", help=q_text, use_container_width=True):
                    st.session_state[f"queued_prompt_{selected_run_id}"] = q_text

    if chat_key not in st.session_state:
        st.session_state[chat_key] = []

    for turn in st.session_state[chat_key]:
        with st.chat_message(turn["role"]):
            st.markdown(turn["content"])
            if turn.get("meta"):
                meta = turn["meta"]
                badges_line: list[str] = []
                if meta.get("refused"):
                    badges_line.append(status_badge("Refused (Out-of-Scope / Guard)", "red"))
                if meta.get("clarification_requested"):
                    badges_line.append(status_badge("Clarification Requested", "amber"))
                if meta.get("injection_detected"):
                    badges_line.append(status_badge("Prompt Injection Blocked", "red"))
                for cite in meta.get("citations", []):
                    badges_line.append(status_badge(f"Source: {cite}", "blue"))
                if badges_line:
                    st.markdown(" ".join(badges_line), unsafe_allow_html=True)

                if meta.get("tool_calls"):
                    with st.expander("Tool Calls Executed"):
                        st.json(meta["tool_calls"])
                if meta.get("retrieved_chunks"):
                    with st.expander(f"Retrieved Evidence ({len(meta['retrieved_chunks'])} chunks)"):
                        for ch in meta["retrieved_chunks"]:
                            st.markdown(
                                f"**{ch['filename']}** · {ch['section']} (`{ch['page_or_row']}`) — "
                                f"hybrid=`{ch['score']}` (vec=`{ch['vector_score']}`, lex=`{ch['lexical_score']}`)"
                            )
                            st.code(ch["text"][:600])

    queued = st.session_state.pop(f"queued_prompt_{selected_run_id}", None)
    with st.form(f"playground_chat_form_{selected_run_id}", clear_on_submit=True):
        c_inp, c_send = st.columns([4.5, 1])
        with c_inp:
            user_input = st.text_input(
                f"Ask {ag['agent_name']}",
                placeholder=f"Ask {ag['agent_name']} a question...",
                label_visibility="collapsed",
            )
        with c_send:
            submitted = st.form_submit_button("Send", type="primary", use_container_width=True)

    prompt = queued or (user_input.strip() if submitted and user_input.strip() else None)
    if prompt:
        st.session_state[chat_key].append({"role": "user", "content": prompt})
        try:
            resp = service.chat(selected_run_id, prompt)
            st.session_state[chat_key].append({
                "role": "assistant",
                "content": resp.answer,
                "meta": {
                    "citations": resp.citations,
                    "tool_calls": [t.model_dump() for t in resp.tool_calls],
                    "retrieved_chunks": [c.model_dump() for c in resp.retrieved_chunks],
                    "refused": resp.refused,
                    "clarification_requested": resp.clarification_requested,
                    "injection_detected": resp.injection_detected,
                    "execution_mode": resp.execution_mode,
                },
            })
        except Exception as exc:
            st.session_state[chat_key].append({"role": "assistant", "content": f"Error executing agent: {exc}"})
        st.rerun()
