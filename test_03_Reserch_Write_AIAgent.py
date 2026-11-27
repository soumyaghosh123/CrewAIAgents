#QA Login Tester      -> opens APP_URL and logs in (browser)
#QA Reserch Analyst
#QA Documentation Writer
#
# Run directly:   .\.venv\Scripts\python.exe test_03_Reserch_Write_AIAgent.py
#                 (runs the crew, then opens the results UI in the browser;
#                  add --no-ui to skip the UI)
# Or from the UI: .\.venv\Scripts\streamlit.exe run app_test_03_ui.py
import json
import os
from datetime import datetime
from pathlib import Path

from crewai import Agent,Task, Crew,Process
from crewai import LLM
from dotenv import load_dotenv

from tools import LoginTool
from tools import login_tool

load_dotenv()  # reads the .env file in this folder (incl. APP_URL / APP_USERNAME / APP_PASSWORD)

RESULTS_FILE = Path(__file__).resolve().parent / "results" / "test_03_last_run.json"
STEP_NAMES = ["login", "research", "checklist"]


def build_crew(task_callback=None):
    """Create fresh agents, tasks and crew (fresh objects for every run)."""
    groq_llm = LLM(
        model=f"openai/{os.getenv('GROQ_MODEL')}",
        api_key=os.getenv("GROQ_API_KEY"),
        base_url=os.getenv("GROQ_BASE_URL"),
    )

    # The tool reads the URL and credentials from .env itself,
    # so the password is never sent to the LLM.
    login_agent = Agent(
        role="QA Login Tester",
        goal="Log in to the web application and report exactly what happened.",
        backstory="You are a QA engineer who verifies that users can log in. "
        "You always use the web_app_login tool and report its result factually.",
        tools=[LoginTool()],
        llm=groq_llm,
        verbose=True,
    )

    login_task = Task(
        description="""Use the web_app_login tool once to log in to the web
        application. Do not invent results: report only what the tool returned.""",
        expected_output="""Whether the login succeeded or failed, the final URL,
        the page title, the screenshot path, and a short summary of the page
        shown after login.""",
        agent=login_agent,
    )

    researcher_agent = Agent(
        role="QA Research Analyst",
        goal="Identify the most common bug categories across ALL layers of a {app_type}",
        backstory="You are a QA researcher who has analyzed thousands of bug reports "
              "across UI, API, database, performance, security and integration layers. "
              "You never fixate on a single feature area.",
        llm=groq_llm,
        verbose=True,
    )

    researcher_task = Task(
        description="""Research the top 5 most common bug categories in a {app_type}.

    Rules:
    - Each category must come from a DIFFERENT area, chosen from: UI/layout,
      functional/business logic, input validation, API/integration, performance,
      security, data/database, cross-browser/compatibility, accessibility.
    - At most ONE category may relate to authentication/login.
    - Examples must be specific to a {app_type}, not generic login examples.

    For each category give: name, area, estimated frequency (%), a concrete example,
    and impact level (High/Medium/Low).""",
    expected_output="A ranked table of 5 bug categories from 5 different areas, "
                    "with name, area, frequency, example and impact.",
    agent=researcher_agent,
    context=[login_task],
    )

    writer_agent = Agent(
        role="QA Documentation Writer",
        goal="Create clear, actionable bug prevention guidelines",
        backstory="""You are a technical writer specializing in QA
        documentation. You turn complex bug data into simple,
        actionable checklists that developers can follow.""",
        llm=groq_llm,
        verbose=True
    )

    writing_task = Task(
        description="""Based on the research provided, create a
        'Bug Prevention Checklist' that developers can use before
        submitting a pull request. Make it practical and actionable.""",
        expected_output="""A formatted checklist with 5-10 items
        that developers can quickly review before code submission.""",
        agent=writer_agent
    )

    return Crew(
        agents= [login_agent,researcher_agent,writer_agent],
        tasks=[login_task,researcher_task,writing_task],
        process=Process.sequential,
        verbose=True,
        task_callback=task_callback,
    )


def run_crew(on_step_done=None):
    """Run the crew, save the results to RESULTS_FILE and return them as a dict.

    on_step_done(index, step_name, agent_role, text) is called after each task.
    """
    outputs = []

    def task_callback(task_output):
        i = len(outputs)
        outputs.append({
            "step": STEP_NAMES[i] if i < len(STEP_NAMES) else f"step_{i + 1}",
            "agent": str(task_output.agent),
            "output": task_output.raw,
        })
        if on_step_done:
            on_step_done(i, outputs[-1]["step"], outputs[-1]["agent"], task_output.raw)

    started = datetime.now()
    result = build_crew(task_callback).kickoff(
        inputs={"app_type": os.getenv("APP_TYPE", "online trading web application")}
    )

    data = {
        "started": started.isoformat(timespec="seconds"),
        "finished": datetime.now().isoformat(timespec="seconds"),
        "model": os.getenv("GROQ_MODEL"),
        "app_url": os.getenv("APP_URL"),
        "login": dict(login_tool.LAST_RESULT),  # raw tool facts, no password
        "steps": outputs,
        "final": result.raw,
    }
    RESULTS_FILE.parent.mkdir(exist_ok=True)
    RESULTS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


def open_ui():
    """Start the Streamlit UI; it opens in the browser and shows the last saved run."""
    import subprocess
    import sys

    ui_script = Path(__file__).resolve().parent / "app_test_03_ui.py"
    print(f"\nOpening the results UI ({ui_script.name}). Press Ctrl+C here to stop it.")
    try:
        subprocess.run([sys.executable, "-m", "streamlit", "run", str(ui_script)])
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    import sys

    data = run_crew()
    print(data["final"])
    print(f"\nResults saved to {RESULTS_FILE}")

    # Show the results in the UI, unless started with --no-ui
    if "--no-ui" not in sys.argv:
        open_ui()
