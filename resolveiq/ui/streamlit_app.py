"""Streamlit analyst UI. Talks to the backend ONLY through the HTTP API.

Owner: Venkatesh.

Run: python -m streamlit run resolveiq/ui/streamlit_app.py   (API must be running)

Security notes:
* The role is decided by the backend from the X-API-Key header. The sidebar asks for
  the demo key; it never just claims a role.
* Only content returned by the API is displayed (Restricted tickets are filtered server-side).
* Ticket text is untrusted: rendered as plain text (st.text / st.write without unsafe HTML).
"""

from __future__ import annotations

import os

import httpx
import pandas as pd
import streamlit as st

API_URL = os.getenv("RESOLVEIQ_API_URL", "http://localhost:8000").rstrip("/")
PAGES = ["Analyse ticket", "Search tickets", "MTTR", "Audit"]
ENVIRONMENTS = ["", "Production", "UAT", "Development", "End-user device"]
STATUSES = ["Open", "In Progress", "Resolved", "Closed"]
ACTION_STYLE = {"RECOMMEND": st.success, "RECOMMEND_WITH_CAUTION": st.warning, "REVIEW_ALTERNATIVES": st.warning,
                "REQUEST_INFO": st.info, "ESCALATE": st.error}


# ------------------------------------------------------------------ API helpers
def _headers() -> dict[str, str]:
    key = st.session_state.get("api_key", "").strip()
    return {"X-API-Key": key} if key else {}


def api(method: str, path: str, **kwargs):
    """Call the backend. Returns parsed JSON or None (and shows the error)."""
    try:
        r = httpx.request(method, f"{API_URL}{path}", headers=_headers(), timeout=180, **kwargs)
    except httpx.HTTPError as exc:
        st.error(f"API not reachable: {exc}")
        return None
    if r.status_code >= 400:
        try:
            detail = r.json()
        except ValueError:
            detail = r.text
        st.error(f"API error {r.status_code}: {detail}")
        return None
    return r.json()


@st.cache_data(ttl=10)
def api_health() -> dict | None:
    try:
        return httpx.get(f"{API_URL}/health", timeout=3).json()
    except (httpx.HTTPError, ValueError):
        return None


@st.cache_data(ttl=3600)
def taxonomy() -> dict:
    from resolveiq.core.settings import get_settings   # read-only config, same source of truth as the API

    tx = get_settings().taxonomy
    return {"categories": {c.name: [s.name for s in c.subcategories] for c in tx.categories},
            "services": list(tx.services)}


# ------------------------------------------------------------------ analyse page
def page_analyse() -> None:
    tx = taxonomy()
    with st.form("ticket"):
        title = st.text_input("Title", max_chars=200)
        description = st.text_area("Description", height=120, max_chars=5000)
        c1, c2 = st.columns(2)
        service = c1.selectbox("Affected service (optional)", [""] + tx["services"])
        environment = c2.selectbox("Environment (optional)", ENVIRONMENTS)
        symptoms = st.text_area("Symptoms (optional, one per line)", height=70)
        submitted = st.form_submit_button("Analyse ticket", type="primary")
    if submitted:
        if not title.strip() or not description.strip():
            st.warning("Title and description are required.")
        else:
            ticket = {"title": title, "description": description,
                      "symptoms": [s.strip() for s in symptoms.splitlines() if s.strip()],
                      "affected_service": service or None, "environment": environment or None}
            with st.spinner("Classifying, retrieving similar tickets and building a grounded recommendation..."):
                result = api("POST", "/api/tickets/analyze", json={"ticket": ticket})
            if result:
                st.session_state["analysis"] = result
                st.session_state.pop("resolved", None)
    if "analysis" in st.session_state:
        show_analysis(st.session_state["analysis"])


def show_analysis(a: dict) -> None:
    d = a["decision"]
    st.divider()
    st.caption(f"Ticket {a['ticket_id']} · analysis {a['analysis_id']} · "
               f"{a['latency_ms'].get('total_ms', 0) / 1000:.1f} s · model {a['versions']['llm_model']}")
    ACTION_STYLE.get(d["action"], st.info)(
        f"**Decision: {d['action'].replace('_', ' ')}**"
        + (f" · MANDATORY ESCALATION to {d['escalation_group']}" if d["mandatory_escalation"] else "")
        + (" · degraded mode (fallback used)" if d["degraded_mode"] else ""))
    for reason in d["reasons"]:
        st.write(f"- {reason}")
    for w in a.get("warnings", []):
        st.caption(f"⚠ {w}")

    cls, conf, prio = a.get("classification"), a.get("classification_confidence"), a["priority"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Category", cls["category"] if cls else "—")
    c2.metric("Subcategory", cls["subcategory"] if cls else "—")
    c3.metric("Priority", f"{prio['priority']} {prio['label']}" if prio.get("priority") else "Pending triage")
    c4.metric("Classification confidence", conf["band"] if conf else "—")
    with st.expander("Why this classification and priority?"):
        if cls:
            st.write(f"Source: {cls['source']} · impact **{cls['impact']}** ({cls['impact_rationale']}) · "
                     f"urgency **{cls['urgency']}** ({cls['urgency_rationale']})")
            if cls.get("is_ambiguous"):
                st.write(f"Ambiguous; alternative: {cls.get('alternative_category')}")
            if cls.get("missing_information"):
                st.write("Missing information: " + "; ".join(cls["missing_information"]))
        if conf:
            st.write("Confidence: " + " ".join(conf["reasons"]))
        st.write(f"Priority matrix: {prio.get('matrix_priority')} → final {prio.get('priority')}; overrides: "
                 f"{', '.join(prio.get('overrides_applied') or []) or 'none'}. {prio.get('pending_reason') or ''}")
        st.write(f"Input completeness: {a['completeness']} — " + " ".join(a.get("completeness_reasons") or []))

    if a.get("duplicates"):
        st.subheader("Potential duplicates (open tickets)")
        st.dataframe(pd.DataFrame([{"ticket": x["ticket_id"], "status": x["status"], "title": x["title"],
                                    "similarity": round(x["similarity"], 3), "hours apart": x["hours_apart"]}
                                   for x in a["duplicates"]]), hide_index=True, use_container_width=True)

    rec = a.get("recommendation")
    st.subheader("Recommended resolution")
    if not rec or not rec["resolution_paths"]:
        st.info("No recommendation: " + ("the evidence gate was not passed." if not rec else "no valid cited path."))
    else:
        if rec["fallback"] == "extractive":
            st.warning("EXTRACTIVE FALLBACK: steps below are copied verbatim from historical tickets "
                       "(not generated or adapted by the LLM).")
        else:
            st.caption("Generated by the LLM from the cited historical tickets only; citations validated against "
                       "the evidence. Recommendations only: nothing is executed.")
        if rec.get("issue_summary"):
            st.write(rec["issue_summary"])
        for i, p in enumerate(rec["resolution_paths"]):
            with st.container(border=True):
                st.markdown(f"**Path {i + 1}: {p['title']}**")
                st.write(p["suspected_root_cause"])
                for n, step in enumerate(p["steps"], 1):
                    st.write(f"{n}. {step}")
                st.caption("Why: " + p["why_supported"])
                for w in p.get("warnings_or_prerequisites", []):
                    st.caption(f"⚠ {w}")
                for f in p.get("risk_flags", []):
                    st.error(f)
                with st.expander(f"Sources: {', '.join(p['supporting_ticket_ids'])}"):
                    for c in p["citations"]:
                        st.markdown(f"**{c['ticket_id']}** · similarity {c['similarity']:.2f} · resolved "
                                    f"{(c.get('resolved_at') or '')[:10]}")
                        st.text(f"Root cause: {c.get('root_cause')}\n"
                                + "\n".join(f"  {k}. {s}" for k, s in enumerate(c["resolution_steps"], 1)))
        if rec.get("clarifying_questions"):
            st.write("**Clarifying questions:** " + " / ".join(rec["clarifying_questions"]))
        if rec.get("citation_violations"):
            st.caption(f"Removed invalid citations: {', '.join(rec['citation_violations'])}")

    ev, retrieval = a.get("evidence"), a.get("retrieval")
    if retrieval and retrieval["matches"]:
        st.subheader("Similar resolved incidents")
        evidence_ids = {m["ticket"]["ticket_id"] for m in (ev or {}).get("evidence", [])}
        st.dataframe(pd.DataFrame([{
            "rank": m["rank"], "ticket": m["ticket"]["ticket_id"], "similarity": round(m["similarity"], 3),
            "used as evidence": m["ticket"]["ticket_id"] in evidence_ids, "title": m["ticket"]["title"],
            "service": m["ticket"]["affected_service"], "root cause code": m["ticket"]["root_cause_code"],
            "resolved": (m["ticket"]["resolved_at"] or "")[:10]} for m in retrieval["matches"]]),
            hide_index=True, use_container_width=True)
    if ev:
        st.caption(f"Evidence: strength **{ev['strength']}**, agreement **{ev['agreement']}**, recurrence "
                   f"{ev['recurrence_count']}. " + " ".join(ev.get("reasons", [])))

    feedback_and_resolve(a)


def feedback_and_resolve(a: dict) -> None:
    st.subheader("Analyst review")
    c1, c2 = st.columns(2)
    with c1.form("feedback"):
        verdict = st.radio("Was the recommendation useful?", ["useful", "incorrect", "unresolved"], horizontal=True)
        comment = st.text_input("Comment (optional)", max_chars=1000)
        if st.form_submit_button("Submit feedback"):
            body = {"analysis_id": a["analysis_id"], "target_type": "recommendation", "verdict": verdict,
                    "comment": comment or None}
            if api("POST", f"/api/tickets/{a['ticket_id']}/feedback", json=body):
                st.success("Feedback saved.")
    with c2.form("resolve"):
        notes = st.text_input("Resolution notes (optional)", max_chars=2000)
        accepted = st.checkbox("Recommendation was followed", value=True)
        if st.form_submit_button("Confirm resolved now"):
            body = {"analysis_id": a["analysis_id"], "resolution_notes": notes or None,
                    "recommendation_accepted": accepted}
            r = api("POST", f"/api/tickets/{a['ticket_id']}/resolve", json=body)
            if r:
                st.session_state["resolved"] = r
        if st.session_state.get("resolved"):
            r = st.session_state["resolved"]
            st.success(f"Resolution recorded: {r['resolution_hours']:.2f} h after creation. {r['note']}")


# ------------------------------------------------------------------ other pages
def page_search() -> None:
    tx = taxonomy()
    q = st.text_input("Free-text search (leave empty to browse newest first)")
    c1, c2, c3, c4 = st.columns(4)
    category = c1.selectbox("Category", [""] + list(tx["categories"]))
    subcategory = c2.selectbox("Subcategory", [""] + (tx["categories"].get(category, []) if category else []))
    service = c3.selectbox("Service", [""] + tx["services"])
    status = c4.multiselect("Status", STATUSES)
    limit = st.slider("Max results", 5, 100, 20)
    if st.button("Search", type="primary"):
        params = [("limit", limit)] + [(k, v) for k, v in (("q", q), ("category", category),
                                                           ("subcategory", subcategory), ("affected_service", service)) if v]
        params += [("status", s) for s in status]
        res = api("GET", "/api/tickets/search", params=params)
        if res:
            st.caption(f"{res['total']} matching ticket(s)" + (" (semantic search)" if res.get("query") else ""))
            st.dataframe(pd.DataFrame([{
                "ticket": h["ticket"]["ticket_id"], "similarity": None if h["similarity"] is None else round(h["similarity"], 3),
                "status": h["ticket"]["status"], "priority": h["ticket"]["priority"], "category": h["ticket"]["category"],
                "subcategory": h["ticket"]["subcategory"], "service": h["ticket"]["affected_service"],
                "title": h["ticket"]["title"], "created": h["ticket"]["created_at"][:10],
                "root cause code": h["ticket"]["root_cause_code"]} for h in res["hits"]]),
                hide_index=True, use_container_width=True)
    ticket_id = st.text_input("Open a historical ticket by ID (e.g. INC-100001)")
    if ticket_id:
        t = api("GET", f"/api/tickets/{ticket_id.strip()}")
        if t:
            st.json(t)


def page_mttr() -> None:
    m = api("GET", "/api/analytics/mttr")
    if not m:
        return
    b, s, lat = m["baseline"], m["assistant_supported"], m["recommendation_latency"]
    c1, c2, c3 = st.columns(3)
    c1.metric("Baseline MTTR (synthetic, simulated)", f"{b['mean_hours']} h" if b["mean_hours"] is not None else "—",
              help=f"n={b['ticket_count']}, median {b['median_hours']} h")
    c2.metric("Assistant-supported MTTR (recorded)", f"{s['mean_hours']} h" if s["mean_hours"] is not None else "—",
              help=f"n={s['ticket_count']}")
    c3.metric("Recommendation latency p50 / p95",
              f"{(lat['p50_ms'] or 0) / 1000:.1f} s / {(lat['p95_ms'] or 0) / 1000:.1f} s", help=f"n={lat['count']}")
    for note in m["notes"]:
        st.caption(f"ℹ {note}")
    st.write("Baseline MTTR by priority (hours, synthetic)")
    st.bar_chart(pd.Series(b["by_priority"], name="hours"))
    if s["by_priority"]:
        st.write("Assistant-supported MTTR by priority (hours)")
        st.dataframe(pd.Series(s["by_priority"], name="hours"))


def page_audit() -> None:
    default = st.session_state.get("analysis", {}).get("analysis_id", "")
    analysis_id = st.text_input("Analysis ID", value=default)
    if analysis_id and st.button("Load audit record"):
        rec = api("GET", f"/api/audit/{analysis_id.strip()}")
        if rec:
            a = rec["analysis"]
            st.write(f"Ticket {a['ticket_id']} · requested {a['requested_at']} · decision {a['decision']['action']} "
                     f"· resolved {rec.get('resolved_at') or 'not yet'} · feedback entries {len(rec['feedback'])}")
            st.json(rec, expanded=False)


def main() -> None:
    st.set_page_config(page_title="ResolveIQ", layout="wide")
    st.title("ResolveIQ")
    st.caption("Intelligent IT Ticket Analysis and Resolution Assistant: recommends, never executes.")
    with st.sidebar:
        page = st.radio("Page", PAGES)
        st.text_input("Demo access key (optional)", type="password", key="api_key",
                      help="No key = analyst access to Normal tickets only. The security-analyst key "
                           "(RESOLVEIQ_SECURITY_ANALYST_KEY) unlocks Restricted security tickets.")
        health = api_health()
        if health:
            st.success(f"API online · thresholds {health['thresholds_version']}"
                       + ("" if health["thresholds_calibrated"] else " (partly uncalibrated)"))
        else:
            st.error(f"API not reachable at {API_URL}")
    {"Analyse ticket": page_analyse, "Search tickets": page_search, "MTTR": page_mttr, "Audit": page_audit}[page]()


if __name__ == "__main__":  # Streamlit executes the script as __main__
    main()
