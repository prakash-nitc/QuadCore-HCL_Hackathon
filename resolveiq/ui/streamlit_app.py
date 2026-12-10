"""Streamlit UI skeleton. Talks to the backend ONLY through the HTTP API.

Owner: Venky.

Run: python -m streamlit run resolveiq/ui/streamlit_app.py

Security notes for the implementation:
* The role is decided by the backend from the X-API-Key header. A role picker
  here must ask for the matching demo key; it must never just claim a role.
* Never display Restricted content that the API did not return.
* Ticket text is untrusted: render it as plain text (no unsafe HTML).
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

import streamlit as st

API_URL = os.getenv("RESOLVEIQ_API_URL", "http://localhost:8000").rstrip("/")
PAGES = ["Analyse ticket", "Search tickets", "MTTR", "Audit"]


def api_health() -> dict | None:
    try:
        with urllib.request.urlopen(f"{API_URL}/health", timeout=3) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None


def main() -> None:
    st.set_page_config(page_title="ResolveIQ", layout="wide")
    st.title("ResolveIQ")
    st.caption("Intelligent IT Ticket Analysis and Resolution Assistant: recommends, never executes.")

    with st.sidebar:
        page = st.radio("Page", PAGES)
        st.text_input("Demo access key (optional)", type="password", key="api_key",
                      help="No key = analyst access to Normal tickets only.")
        health = api_health()
        if health:
            st.success(f"API online · thresholds {health['thresholds_version']}"
                       + ("" if health["thresholds_calibrated"] else " (uncalibrated)"))
        else:
            st.error(f"API not reachable at {API_URL}")

    st.subheader(page)
    st.info(f"'{page}' is not implemented yet (owner: Venky).")


if __name__ == "__main__":  # Streamlit executes the script as __main__
    main()
