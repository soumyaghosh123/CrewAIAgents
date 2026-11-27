r"""Small UI for test_03: run the 3-agent crew and see each agent's result.

Start it with:
    .\.venv\Scripts\streamlit.exe run app_test_03_ui.py
"""
import json
import os
import queue
import threading
import time
from pathlib import Path

import streamlit as st

import test_03_Reserch_Write_AIAgent as crew_module

STEPS = [
    ("login", "🔐 QA Login Tester", "Opens the app in a real browser and logs in", "REAL: done in the browser"),
    ("research", "🔎 QA Research Analyst", "Lists top 5 bug categories for this kind of app", "LLM knowledge, not tested on your app"),
    ("checklist", "📝 QA Documentation Writer", "Turns the research into a prevention checklist", "LLM-written from step 2"),
]

st.set_page_config(page_title="Test 03 – QA Agent Crew", page_icon="🤖", layout="wide")


def load_last_run():
    if crew_module.RESULTS_FILE.exists():
        return json.loads(crew_module.RESULTS_FILE.read_text(encoding="utf-8"))
    return None


def step_output(data, name):
    for s in (data or {}).get("steps", []):
        if s["step"] == name:
            return s["output"]
    return None


# ---------------- Sidebar: configuration + run ----------------
with st.sidebar:
    st.header("⚙️ Configuration")
    st.caption("Read from `.env`. Edit that file to change these values.")
    st.text_input("App URL", os.getenv("APP_URL", ""), disabled=True)
    st.text_input("Username", os.getenv("APP_USERNAME", ""), disabled=True)
    st.text_input("Password", "••••••••" if os.getenv("APP_PASSWORD") else "(not set)", disabled=True)
    st.text_input("LLM model (Groq)", os.getenv("GROQ_MODEL", ""), disabled=True)

    missing = [k for k in ("GROQ_API_KEY", "GROQ_MODEL", "APP_URL", "APP_USERNAME", "APP_PASSWORD") if not os.getenv(k)]
    if missing:
        st.error("Missing in .env: " + ", ".join(missing))

    show_browser = st.toggle("Show the browser window", value=os.getenv("HEADLESS", "false").lower() != "true")
    run_clicked = st.button("▶ Run crew", type="primary", width="stretch", disabled=bool(missing))
    st.caption("A run takes about 1–2 minutes.")

# ---------------- Header + pipeline ----------------
st.title("🤖 Test 03: QA Agent Crew")
st.write("Three agents work **one after another**. Each one passes its result to the next.")

pipeline_cols = st.columns(len(STEPS))
status_boxes = []
for col, (_, title, what, nature) in zip(pipeline_cols, STEPS):
    with col:
        with st.container(border=True):
            st.markdown(f"**{title}**")
            st.caption(what)
            st.caption(f"_{nature}_")
            status_boxes.append(st.empty())


def show_status(statuses):
    labels = {"waiting": "⏳ Waiting", "running": "🔄 Running…", "done": "✅ Done", "idle": "–"}
    for box, s in zip(status_boxes, statuses):
        box.markdown(labels[s])


# ---------------- Run the crew (background thread, UI polls a queue) ----------------
if run_clicked:
    os.environ["HEADLESS"] = "false" if show_browser else "true"
    events = queue.Queue()

    def worker():
        try:
            data = crew_module.run_crew(on_step_done=lambda i, *_: events.put(("step", i)))
            events.put(("done", data))
        except Exception as exc:
            events.put(("error", f"{type(exc).__name__}: {exc}"))

    statuses = ["running", "waiting", "waiting"]
    show_status(statuses)
    started = time.time()
    timer = st.empty()
    threading.Thread(target=worker, daemon=True).start()

    finished = False
    while not finished:
        try:
            kind, payload = events.get(timeout=0.5)
        except queue.Empty:
            timer.caption(f"Running… {int(time.time() - started)} s")
            continue
        if kind == "step":
            statuses[payload] = "done"
            if payload + 1 < len(statuses):
                statuses[payload + 1] = "running"
            show_status(statuses)
        elif kind == "done":
            timer.success(f"Finished in {int(time.time() - started)} s")
            finished = True
        else:
            timer.error(f"Run failed: {payload}")
            finished = True

data = load_last_run()
if not run_clicked:
    show_status(["done"] * 3 if data else ["idle"] * 3)

if not data:
    st.info("No results yet. Click **▶ Run crew** in the sidebar.")
    st.stop()

st.caption(f"Showing run from **{data['started']}** · model `{data.get('model')}` · app `{data.get('app_url')}`")

# ---------------- Results ----------------
tab_login, tab_research, tab_check, tab_raw = st.tabs(
    ["1️⃣ Login result", "2️⃣ Research report", "3️⃣ Prevention checklist", "🧾 Raw data"]
)

with tab_login:
    login = data.get("login") or {}
    status = login.get("status", "UNKNOWN")
    c1, c2, c3 = st.columns(3)
    c1.metric("Login", {"SUCCEEDED": "✅ Passed", "FAILED": "❌ Failed", "ERROR": "⚠️ Error"}.get(status, status))
    c2.metric("Page title", login.get("title") or "–")
    c3.metric("Landed on", (login.get("final_url") or "–").split("/", 3)[-1] or "/")
    st.write(f"**Start URL:** {login.get('start_url', '–')}  \n**Final URL:** {login.get('final_url', '–')}")
    if login.get("error"):
        st.error(login["error"])
    shot = login.get("screenshot")
    if shot and Path(shot).exists():
        st.image(shot, caption="Screenshot taken by the browser after login", width="stretch")
    with st.expander("What the Login Tester agent reported"):
        st.markdown(step_output(data, "login") or "_no output_")

with tab_research:
    st.warning("These bug categories and percentages come from the LLM's general knowledge. "
               "They were **not** found by testing your app.")
    st.markdown(step_output(data, "research") or "_no output_")

with tab_check:
    checklist = step_output(data, "checklist") or data.get("final", "")
    st.markdown(checklist)
    st.download_button("⬇ Download checklist (.md)", checklist, file_name="bug_prevention_checklist.md")

with tab_raw:
    st.caption(f"Saved at `{crew_module.RESULTS_FILE}`")
    st.json(data)
