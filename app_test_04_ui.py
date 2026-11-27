r"""Lightweight UI for test_04: enter a Jira ticket ID, run the 4-agent crew,
and see the requirements, test plan, test cases and Playwright scripts.

Start it with:
    .\.venv\Scripts\streamlit.exe run app_test_04_ui.py
"""
import json
import os
import queue
import re
import threading
import time

import streamlit as st

import test04_CrewAI_ConnectJIRAMCP as crew_module

# One entry per task, in the order the crew runs them.
STEPS = [
    ("🎫", "Fetch ticket", "Jira Analyst"),
    ("📋", "Requirements", "Jira Analyst"),
    ("🗺️", "Test plan", "Test Plan Writer"),
    ("✅", "Test cases", "Test Case Writer"),
    ("🎭", "Playwright", "Playwright Coder"),
]
KEY_PATTERN = r"[A-Za-z][A-Za-z0-9_]*-\d+"

st.set_page_config(page_title="Jira → Test Suite Generator", page_icon="🧪", layout="wide")


# Only one crew run at a time: the crew reads the ticket ID from the process environment.
@st.cache_resource
def run_lock():
    return threading.Lock()


def saved_runs():
    """Ticket IDs that already have a saved result, newest first."""
    files = sorted(crew_module.RESULTS_DIR.glob("test_04_*-*.json"),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    return [f.stem.removeprefix("test_04_") for f in files]


def load_run(issue_key):
    path = crew_module.ticket_results_file(issue_key)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


# ---------------- Sidebar: configuration + past runs ----------------
with st.sidebar:
    st.header("⚙️ Configuration")
    st.caption("Read from `.env`. Edit that file to change these values.")
    st.text_input("Jira site", os.getenv("JIRA_BASE_URL", ""), disabled=True)
    st.text_input("Jira user", os.getenv("JIRA_EMAIL", ""), disabled=True)
    st.text_input("LLM model (DeepSeek)", os.getenv("DEEPSEEK_MODEL", ""), disabled=True)
    required = ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN", "DEEPSEEK_API_KEY", "DEEPSEEK_MODEL")
    missing = [k for k in required if not os.getenv(k)]
    if missing:
        st.error("Missing in .env: " + ", ".join(missing))

    st.divider()
    st.header("🗂️ Previous runs")
    history = saved_runs()
    viewed = st.selectbox("Open a saved result", history, index=None,
                          placeholder="Pick a ticket" if history else "No saved runs yet")

# ---------------- Header + ticket input ----------------
st.title("🧪 Jira → Test Suite Generator")
st.write("Enter a Jira ticket ID. Four AI agents fetch it and write the requirements, "
         "a test plan, test cases and Playwright scripts, **one after another**.")

with st.form("run_form", border=True):
    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    ticket = c1.text_input("Jira ticket ID", value=os.getenv("JIRA_ISSUE_KEY", ""), placeholder="e.g. KAN-3")
    run_clicked = c2.form_submit_button("▶ Generate", type="primary", width="stretch", disabled=bool(missing))
    st.caption("A run usually takes 3–10 minutes: the later steps write long documents.")

ticket = ticket.strip().upper()
if run_clicked and not re.fullmatch(KEY_PATTERN, ticket):
    st.error("Ticket ID must look like **KAN-3**.")
    run_clicked = False

# ---------------- Pipeline status ----------------
status_boxes = []
for col, (icon, title, agent) in zip(st.columns(len(STEPS)), STEPS):
    with col, st.container(border=True):
        st.markdown(f"**{icon} {title}**")
        st.caption(agent)
        status_boxes.append(st.empty())


def show_status(statuses):
    labels = {"waiting": "⏳ Waiting", "running": "🔄 Running…", "done": "✅ Done",
              "failed": "❌ Failed", "idle": "–"}
    for box, s in zip(status_boxes, statuses):
        box.markdown(labels[s])


# ---------------- Run the crew (background thread, UI polls a queue) ----------------
data = None
if run_clicked:
    lock = run_lock()
    if not lock.acquire(blocking=False):
        st.warning("Another run is in progress. Wait for it to finish.")
        st.stop()

    events = queue.Queue()

    def worker():
        try:
            result = crew_module.run_crew(issue_key=ticket, on_step_done=lambda i: events.put(("step", i)))
            events.put(("done", result))
        except Exception as exc:
            events.put(("error", f"{type(exc).__name__}: {exc}"))
        finally:
            lock.release()

    statuses = ["running"] + ["waiting"] * (len(STEPS) - 1)
    show_status(statuses)
    started = time.time()
    timer = st.empty()
    threading.Thread(target=worker, daemon=True).start()

    while True:
        try:
            kind, payload = events.get(timeout=0.5)
        except queue.Empty:
            secs = int(time.time() - started)
            timer.info(f"Working on **{ticket}**… {secs // 60} min {secs % 60:02d} s")
            continue
        if kind == "step":
            statuses[payload] = "done"
            if payload + 1 < len(statuses):
                statuses[payload + 1] = "running"
            show_status(statuses)
        elif kind == "done":
            secs = int(time.time() - started)
            timer.success(f"Finished **{ticket}** in {secs // 60} min {secs % 60:02d} s")
            data = payload
            break
        else:
            show_status([("failed" if s == "running" else s) for s in statuses])
            timer.error(f"Run failed: {payload}")
            st.stop()
else:
    data = load_run(viewed or ticket) if (viewed or ticket) else None
    show_status(["done"] * len(STEPS) if data else ["idle"] * len(STEPS))

if not data:
    st.info("No results for this ticket yet. Click **▶ Generate**, or open a previous run in the sidebar.")
    st.stop()

# ---------------- Results ----------------
jira = data.get("jira", {})
key = jira.get("key", "?")
m1, m2, m3, m4 = st.columns(4)
m1.metric("Ticket", key)
m2.metric("Fetched via", jira.get("source", "–"))
m3.metric("Model", data.get("model") or "–")
m4.metric("Generated", data.get("started", "–").replace("T", " "))
if jira.get("url"):
    st.caption(f"[Open {key} in Jira]({jira['url']})")
if jira.get("truncated"):
    st.warning("The ticket was longer than the limit, so the agents saw a shortened version.")

tabs = st.tabs(["🎫 Ticket", "📋 Requirements", "🗺️ Test plan", "✅ Test cases", "🎭 Playwright", "🧾 Raw data"])


def markdown_section(tab, text, filename, label):
    with tab:
        st.download_button(f"⬇ Download {label} (.md)", text or "", file_name=filename,
                           disabled=not text, key=f"dl_{filename}")
        st.markdown(text or "_No output._")


with tabs[0]:
    st.caption("The ticket exactly as fetched from Jira.")
    try:
        st.json(json.loads(jira.get("ticket", "")))
    except (ValueError, TypeError):
        st.code(jira.get("ticket") or "No ticket text saved.", language="markdown")

markdown_section(tabs[1], data.get("requirements"), f"{key}_requirements.md", "requirements")
markdown_section(tabs[2], data.get("test_plan"), f"{key}_test_plan.md", "test plan")
markdown_section(tabs[3], data.get("test_cases"), f"{key}_test_cases.md", "test cases")

with tabs[4]:
    code = data.get("playwright_code")
    if code:
        st.download_button("⬇ Download script (.py)", code, file_name=f"test_{key.replace('-', '_').lower()}.py")
        st.caption("Run it with: `pip install pytest-playwright` · `playwright install` · set "
                   "`BASE_URL`, `TEST_USER`, `TEST_PASSWORD` · `pytest test_<ticket>.py`")
    else:
        st.warning("The agent did not return a ```python block, so there is no script file to download.")
    with st.expander("Full Playwright agent output (setup notes, script, not-automated list)", expanded=not code):
        st.markdown(data.get("playwright") or "_No output._")
    if code:
        st.code(code, language="python")

with tabs[5]:
    st.caption(f"Saved at `{crew_module.ticket_results_file(key)}`")
    st.json(data)
