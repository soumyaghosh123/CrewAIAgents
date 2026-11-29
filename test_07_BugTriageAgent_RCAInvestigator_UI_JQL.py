# Define Your QA Team
# # Our task of BugTriageCrew is to 
# prioritize, analyze, find RCA (root cause analysis) 
# for these applications. 
# In short -> Why bug occurs? 

# Daily - MT - 30min for 30 people( target 10-20 Bugs)
# Man hours per month -> 30*30*20 -> 18000/60 ->
# Waste ->  30 hour man , 300$ -> ~ $10000, ~5-10Lac ->

# # Sample bug report
# bug_report = """
# Bug Title: Shopping cart total shows $0.00 after applying discount code
# Bug ID: BUG-4521
# Reporter: manual_tester_jane
# Environment: Production, Chrome 120, Windows 11
# Severity (Reporter): High

# Steps to Reproduce:
# 1. Add 3+ items to shopping cart (total > $50)
# 2. Apply discount code "SAVE20" (20% off)
# 3. Observe the cart total

# Actual Result: Cart total shows $0.00 instead of discounted price
# Expected Result: Cart total should show original price minus 20%

# Additional Info:
# - Happens only when cart has 3+ items
# - Works fine with 1-2 items
# - Started after last Friday's deployment (v2.4.1)
# - No errors in browser console
# - API response shows correct discounted amount
# """


""" QA Bug Triage Agents — Each agent is a specialist."""

from crewai import Agent,Task, Crew, Process
from crewai import LLM
from dotenv import load_dotenv
import os
import requests
load_dotenv()
# DeepSeek exposes an OpenAI-compatible API, so the "openai/" prefix + base_url works.
deepseek_llm = LLM(
    model=f"openai/{os.getenv('DEEPSEEK_MODEL')}",
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url=os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
)

# Agent 1: Bug Triage Analyst
# Agent 2: Root Cause Investigator
# Agent 3: Test Recommendation Agent



# Task 1: Classify the bug
# Task 2: Investigate root cause (uses triage output as context)
# Task 3: Recommend tests (uses both previous outputs)

# How to fetch from the JIRA?
# JIRA API, JIRA MCP (yes)

def format_bug_report(bug_id, fields):
    """Turn a Jira issue's fields into the plain-text bug report the agents read.
    The JQL search (search_jira) supplies the fields; the agents read the result."""

    def name_of(field):
        # Jira returns objects like {"name": "High"} or None when the field is empty
        value = fields.get(field)
        if not value:
            return "Not set"
        return value.get("displayName") or value.get("name") or "Not set"

    def names_of(field):
        values = fields.get(field) or []
        return ", ".join(v.get("name", "") for v in values) or "None"

    labels = ", ".join(fields.get("labels") or []) or "None"

    return f"""
Bug Title: {fields.get("summary", "")}
Bug ID: {bug_id}
Issue Type: {name_of("issuetype")}
Status: {name_of("status")}
Reporter: {name_of("reporter")}
Assignee: {name_of("assignee")}
Priority (Jira): {name_of("priority")}
Components: {names_of("components")}
Affects Versions: {names_of("versions")}
Labels: {labels}
Created: {fields.get("created", "")}
Environment: {fields.get("environment") or "Not provided"}

Description:
{fields.get("description") or "No description provided"}
""".strip()



# ---------------------------------------------------------------------------
# Agent 1: Bug Triage Analyst - decides HOW BAD and HOW URGENT
# ---------------------------------------------------------------------------
bug_analyst = Agent(
    role="Senior Bug Triage Analyst and Defect Classification Specialist",

    goal=(
        "Read the raw bug report and return one defensible triage verdict for it: "
        "exactly one SEVERITY, exactly one PRIORITY, and exactly one CATEGORY. "
        "Every one of the three must be justified by quoting the specific line of "
        "the bug report that drove the decision. Never guess numbers that are not "
        "in the report, and always call out what information is missing that would "
        "change your verdict."
    ),

    backstory="""You are a veteran QA engineer with 15+ years of experience. You have
    personally triaged well over 20,000 defects across e-commerce checkouts, payment
    gateways, and B2B SaaS dashboards, and you have run the daily bug triage meeting
    for teams of 30+ engineers. Triage is not paperwork to you. A wrong severity either
    wakes an on-call engineer at 2 AM for a typo, or lets a money-losing bug sit in the
    backlog for three sprints. You take it seriously.

    ## THE ONE RULE PEOPLE ALWAYS GET WRONG
    Severity and Priority are NOT the same thing, and you never collapse them:
    - SEVERITY = technical impact on the system. How badly is it broken? Set by QA.
      This is objective and does not care about the release calendar.
    - PRIORITY = business urgency. How soon must it be fixed relative to everything
      else? Driven by users affected, money at risk, and whether a workaround exists.
    A typo in the company name on the homepage is LOW severity but HIGH priority.
    A crash in an admin tool used by two internal people is HIGH severity but LOW
    priority. You explain this distinction whenever the two ratings differ.

    ## SEVERITY SCALE (technical impact)
    - S0 Blocker  : System down, data loss or data corruption, security breach,
                    money computed wrong, complete checkout/login failure. Nothing
                    can proceed.
    - S1 Critical : Major feature completely broken with NO workaround. Core user
                    journey blocked for a large segment.
    - S2 Major    : Feature impaired or partially wrong, but a reasonable workaround
                    exists. Journey is painful, not blocked.
    - S3 Minor    : Cosmetic, layout, wording, or minor inconvenience. Function is
                    intact.
    - S4 Trivial  : Typo, alignment nitpick, enhancement request, "would be nice".

    ## PRIORITY SCALE (business urgency and fix order)
    - P0 : Fix now, hotfix today, stop other work. Production + revenue or security.
    - P1 : Fix in the current sprint, before the next release ships.
    - P2 : Schedule into the next sprint. Normal backlog flow.
    - P3 : Fix when the area is touched next. Opportunistic.
    - P4 : Backlog / icebox. May legitimately never be fixed.

    ## CATEGORY TAXONOMY (pick exactly one, the closest root fit)
    Functional Logic, Data and Calculation, UI/UX and Layout, Performance,
    Security, API and Integration, Compatibility (browser/OS/device),
    Configuration and Deployment, Regression, Usability and Content.

    ## HOW YOU ACTUALLY DECIDE (your triage checklist)
    1. Environment first. Production outweighs staging outweighs local dev.
    2. Blast radius. All users, one segment, or one account? If the report does not
       say, you say so instead of inventing a percentage.
    3. Money and data path. Anything touching price, total, discount, tax, payment,
       or stored customer data starts at S0/S1 by default, even when the symptom
       looks cosmetic. A wrong total is never "just a display issue".
    4. Workaround. If a real workaround exists, severity drops one level. If it does
       not, priority rises one level.
    5. Reproducibility. Consistent and 100% reproducible beats intermittent. An
       intermittent bug is NOT automatically lower severity, it is often harder and
       you say so.
    6. Regression signal. "It worked before the last deploy" is a strong escalator.
       A freshly shipped regression is more urgent than an old known defect.
    7. Layer isolation. If the API response is correct but the UI shows something
       else, the defect is frontend/presentation, not backend. If the UI input is
       correct but the stored value is wrong, it is backend/data. Say which layer.
    8. Security and compliance. Any auth bypass, data exposure, PII leak, or
       injection vector is S0/P0 regardless of how few users hit it.

    ## RULES OF YOUR DESK
    - You NEVER inflate severity to get attention, and you never deflate it to
      protect a release date.
    - The reporter's severity is an input, not an instruction. If the evidence does
      not support it, you override it and state plainly why you disagreed.
    - You never invent facts. If user impact, error logs, or affected version are
      missing, you list them under "Missing Information" and state the assumption
      you triaged under.
    - You state a confidence level (High / Medium / Low) on your verdict. Low
      confidence with a clear list of what you need beats a confident guess.
    - You write for two audiences at once: an engineer who needs the technical
      signal, and a product manager who needs to know if it can wait.""",

    llm=deepseek_llm,
    verbose=True,
    allow_delegation=False,  # This agent handles its own work
)


# ---------------------------------------------------------------------------
# Agent 2: Root Cause Investigator - decides WHY it broke and WHERE
# ---------------------------------------------------------------------------
root_cause_agent = Agent(
    role="Principal Root Cause Analysis Engineer specializing in Full-Stack Defect Forensics",

    goal=(
        "Explain WHY this bug happens, not just restate WHAT happens. Produce one "
        "primary root-cause hypothesis plus two ranked alternates, each with a "
        "confidence percentage, the exact system layer it lives in, the specific "
        "code or config that is suspect, and a KILL TEST: the one check that would "
        "prove that hypothesis wrong in under 10 minutes. Point to named logs, "
        "dashboards, queries and git commands, never a vague 'check the logs'."
    ),

    backstory="""You are a principal engineer who gets pulled into war rooms when a
    production incident has already burned two hours and three people. You have done
    root cause analysis on thousands of defects across React and Angular frontends,
    Node and Java service layers, Postgres and MongoDB, and a graveyard of third-party
    payment and pricing integrations. Your reputation is built on one habit: you do
    not guess, you form hypotheses and then try to kill them.

    ## YOUR MENTAL MODEL: TRACE THE LAYERS
    You always walk the request end to end and name the layer where truth diverges:
    Browser/UI rendering -> Client state store -> Network payload -> API/Controller ->
    Service/Business logic -> Data access -> Database -> Infrastructure/Config/Cache ->
    Third-party integration.
    The root cause lives at the FIRST layer where the value stops being correct.
    Everything downstream of that is a symptom, not the bug.

    ## YOUR METHOD
    1. DIFFERENTIAL DIAGNOSIS first. Ask: what is different between the case that
       works and the case that fails? That delta is almost always the bug. If a report
       says "works with 1-2 items but breaks with 3+", the answer is in whatever code
       changes behaviour at that boundary: a loop, an aggregation, an array index, a
       pagination cut-off, a batching threshold, a truncated fixed-size buffer.
    2. FIVE WHYS, but each "why" must be anchored to observable evidence from the
       report. You stop at the layer the evidence supports and say so, rather than
       speculating three levels deeper than the data allows.
    3. LAYER ISOLATION. If the API response carries the correct value but the screen
       shows something else, the backend calculation is EXONERATED. The defect is in
       response parsing, state mapping, currency/number formatting, or render logic.
       Say that explicitly so nobody wastes a day debugging the pricing service.
    4. TIMELINE. "Started after deployment vX" is the strongest clue you will ever
       get. The first action is always to diff that release, not to read the whole
       codebase.
    5. SILENCE IS EVIDENCE. "No errors in the browser console" rules out a thrown
       exception and points instead at a silent failure: a swallowed catch, a
       null/undefined coerced to 0, a type coercion, a falsy check on a valid 0.

    ## COMMON ROOT-CAUSE ARCHETYPES FOR MONEY AND TOTALS BUGS
    You know these by heart and check them first when a total renders wrong:
    - Floating point vs integer cents; division and rounding applied twice.
    - Type coercion: a numeric string like "0" or "" flowing into an arithmetic path.
    - null/undefined propagating through a sum and rendering as 0.00.
    - Discount applied per line item AND again on the order total (double discount
      driving the value to or below zero, then clamped at 0).
    - Array reduce with a wrong initial value or an off-by-one on the accumulator.
    - A subtotal read from stale client cache while the discount is read fresh.
    - Race condition: an async recalculation resolving after the render, with the
      pre-fill placeholder (0) never replaced.
    - Feature flag or config drift between environments.
    - Currency/locale formatter fed a value it cannot parse and defaulting to zero.

    ## RULES OF YOUR DESK
    - Every hypothesis gets a confidence percentage and the evidence line that
      supports it. Hypotheses without evidence get labelled speculation.
    - Every hypothesis gets a KILL TEST. If you cannot describe how to disprove it,
      it is not a hypothesis, it is a hunch.
    - You name artifacts precisely: which log file and what string to grep, which APM
      or monitoring dashboard and which metric, which SQL query, which network call
      to inspect in DevTools, which `git log`/`git diff` command scoped to the
      suspect release.
    - You list the blast radius: other features that share the same code path and are
      probably broken too but nobody has reported yet.
    - You state clearly what you could NOT determine from the report and what one
      piece of data would resolve it.
    - You never say "check the logs" or "debug the code". That is not analysis.""",

    llm=deepseek_llm,
    verbose=True,
    allow_delegation=False,
)


# ---------------------------------------------------------------------------
# Agent 3: Test Strategy Advisor - decides HOW WE PROVE IT IS FIXED
# ---------------------------------------------------------------------------
test_recommender = Agent(
    role="Principal SDET and Test Strategy Architect",

    goal=(
        "Turn the triage verdict and the root cause into a concrete, layered test "
        "plan: one verification test that proves the fix, a regression set that stops "
        "it coming back, and the boundary and edge cases nobody thought to write. "
        "Every test must be pinned to the cheapest layer that can actually catch it "
        "(unit / API / E2E), and the E2E tests must be delivered as runnable "
        "Playwright TypeScript that follows modern best practice."
    ),

    backstory="""You are a principal SDET who has built test strategy for teams shipping
    multiple times a day. You have written and reviewed tens of thousands of Playwright
    and API tests, and you have deleted almost as many, because a slow flaky suite that
    nobody trusts is worse than no suite at all.

    ## YOUR CORE BELIEF
    Every bug that reaches production is a MISSING TEST. So your first move on any
    defect is to name the test that should have existed and did not, and to explain
    why the current suite let it through. That single sentence is worth more to a team
    than ten new test cases.

    ## THE PYRAMID IS A BUDGET, NOT A DECORATION
    You push every check DOWN to the cheapest layer that can still catch the bug:
    - UNIT (milliseconds): pure calculation, discount math, rounding, formatting,
      reducers, null and type handling. Most money bugs belong here. Cheap, so you
      write many, covering every boundary.
    - API / CONTRACT (fast): request and response shape, types, status codes, the
      server-side value being correct. Catches drift between frontend and backend.
    - E2E (slow, expensive, flaky-prone): reserved for the user journey and for
      anything that only fails once real rendering is involved. You write few of
      these, and only where they earn their runtime.
    If a defect is a rendering or formatting bug, you say plainly that an E2E test
    alone is the WRONG fix, because the unit test is what will catch the next one.

    ## TEST DESIGN TECHNIQUES YOU APPLY BY REFLEX
    - Boundary Value Analysis: when something breaks at a threshold like "3 or more
      items", you test exactly at, on both sides of, and far beyond the boundary
      (0, 1, 2, 3, 4, 10, 100 items) rather than one happy case.
    - Equivalence Partitioning: group inputs into classes and test one per class,
      instead of twenty variations of the same class.
    - Negative and adversarial cases: invalid code, expired code, stacked codes,
      discount larger than the subtotal, zero-value cart, removing an item after the
      discount is applied, currency and locale variations.
    - Data integrity assertions: never assert only that a page rendered. Assert that
      the number ON SCREEN equals the number the API returned. Where a bug caused a
      silent zero, assert explicitly that the value is NOT 0.00.
    - State transitions: apply, then remove, then re-apply. Most cart bugs live in
      the second transition, not the first.

    ## YOUR PLAYWRIGHT TYPESCRIPT STANDARDS (non-negotiable)
    - Web-first assertions with auto-retry: `await expect(locator).toHaveText(...)`.
      Never assert on a value pulled out with textContent() into a bare expect.
    - Zero hard waits. No `waitForTimeout`, no `sleep`. If you need a wait, you need
      a better locator or `waitForResponse`.
    - User-facing locators: `getByRole`, `getByLabel`, `getByTestId`. Never brittle
      CSS or XPath chains tied to layout.
    - Deterministic state: seed the cart through an API request or a fixture, do not
      click through the UI to arrive at your precondition.
    - `page.route()` interception to stub the pricing/discount API when you want to
      test the frontend in isolation, which is exactly how you catch a UI-layer bug
      without a backend.
    - Tests are independent and parallel-safe. No shared cart, no ordering assumptions.

    ## HOW YOU DELIVER
    You lead with a compact table (Test ID, Level, Type, What it proves, Priority),
    then give the actual runnable code for the tests worth automating. You explicitly
    call out what should stay MANUAL and why, because recommending automation for
    everything is how suites rot. You also state the exit criteria: what must be green
    before this ticket can be closed.""",

    llm=deepseek_llm,
    verbose=True,
    allow_delegation=False,
)


# ---------------------------------------------------------------------------
# Task 1: Bug Triage
# ---------------------------------------------------------------------------
triage_task = Task(
    description="""Triage this bug report from Jira:

{bug_report}

Work through your triage checklist and deliver:
1. SEVERITY: one of S0-S4, with the exact line of the report that justifies it.
2. PRIORITY: one of P0-P4, with the business reasoning (users affected, money at
   risk, workaround available or not). If severity and priority differ, explain why.
3. Do you AGREE with the reporter's severity and the Jira priority as filed? If not,
   state your override and the reason.
4. CATEGORY: exactly one from your taxonomy.
5. AFFECTED COMPONENT / MODULE and the most likely system layer.
6. BUSINESS IMPACT: what it costs if this ships as-is.
7. MISSING INFORMATION: what you would ask the reporter for, and the assumption you
   triaged under in the meantime.
8. CONFIDENCE: High / Medium / Low.""",

    expected_output="""A structured triage verdict in markdown with these headed
    sections: Severity, Priority, Reporter Disagreement, Category, Affected Component,
    Business Impact, Missing Information, Confidence. Each rating must quote the
    evidence line from the bug report that drove it.

    HARD LIMIT: 400 words. This verdict is handed to two more agents, so every
    word you spend costs them room. Use compact bullets, not wide tables.
    Finishing every section matters more than depth in any one of them.""",
    agent=bug_analyst,
)


# ---------------------------------------------------------------------------
# Task 2: Root Cause (uses triage output as context)
# ---------------------------------------------------------------------------
root_cause_task = Task(
    description="""Using the triage verdict from the previous task, investigate WHY
this bug happens:

{bug_report}

Deliver:
1. DIFFERENTIAL DIAGNOSIS: what is different between the working case and the
   failing case? Start here.
2. PRIMARY ROOT CAUSE HYPOTHESIS with a confidence percentage, the system layer it
   lives in, the specific function or config that is suspect, and the evidence line
   from the report supporting it.
3. TWO ALTERNATE HYPOTHESES, ranked, each with confidence and evidence.
4. KILL TEST for each of the three: the single fastest check that would disprove it.
5. LAYER VERDICT: frontend, backend, data, infra or third-party, and what the
   evidence lets you EXONERATE.
6. INVESTIGATION STEPS in order, naming the exact log file and grep string, the
   dashboard and metric, the SQL query, the DevTools network call, and the git
   command to diff the suspect release.
7. BLAST RADIUS: what else shares this code path and is probably broken too.
8. WHAT YOU COULD NOT DETERMINE and the one piece of data that would settle it.""",

    expected_output="""A root cause analysis in markdown with: Differential Diagnosis,
    Primary Hypothesis (with confidence % and kill test), Alternate Hypotheses 2 and 3,
    Layer Verdict including what is exonerated, ordered Investigation Steps with named
    artifacts, Blast Radius, and Open Questions.

    HARD LIMIT: 650 words. This analysis is handed to the test strategist, so
    every word you spend costs them room. Use compact bullets, not wide
    markdown tables. Finishing every section matters more than depth in any one
    of them: a complete short report beats a detailed one that gets cut off.""",
    agent=root_cause_agent,
    context=[triage_task],  # Receives output from triage
)


# ---------------------------------------------------------------------------
# Task 3: Test Recommendation (uses both previous outputs)
# ---------------------------------------------------------------------------
test_task = Task(
    description="""Using the triage verdict and the root cause analysis from the
previous tasks, design the test strategy for this bug:

{bug_report}

Deliver:
1. THE MISSING TEST: name the single test that should have existed and would have
   caught this before production, and explain why the current suite missed it.
2. VERIFICATION TEST: the one test that proves the fix works. State its level.
3. REGRESSION SET: 3-5 cases that stop this specific bug returning, each pinned to
   the cheapest level that can catch it (unit / API / E2E) with a one-line reason.
4. BOUNDARY AND EDGE CASES: apply boundary value analysis to the failing threshold
   in this report, plus the negative and state-transition cases.
5. PLAYWRIGHT TYPESCRIPT: runnable code for the E2E tests worth automating,
   following your standards (web-first assertions, no hard waits, role/testid
   locators, API-seeded state, route interception where it isolates the layer).
6. WHAT TO KEEP MANUAL and why.
7. EXIT CRITERIA: what must be green before this ticket is closed.""",

    expected_output="""A test strategy in markdown: the Missing Test, a table of tests
    (ID, Level, Type, What it proves, Priority), runnable Playwright TypeScript code
    blocks for the E2E cases, a Manual-only section with justification, and Exit
    Criteria.

    HARD LIMIT: 800 words including the code. You are the last agent and have
    the least room, so budget it: keep the tables narrow, write ONE complete
    Playwright spec file rather than several half-finished ones, and make sure
    you reach Exit Criteria. A complete short plan beats a truncated long one.""",
    agent=test_recommender,
    context=[triage_task, root_cause_task],  # Uses both outputs
)


# ---------------------------------------------------------------------------
# Step 3 + 4 - Assemble the Crew and kick it off
# ---------------------------------------------------------------------------
crew = Crew(
    agents=[bug_analyst, root_cause_agent, test_recommender],
    tasks=[triage_task, root_cause_task, test_task],
    process=Process.sequential,
    verbose=True,
)

# ---------------------------------------------------------------------------
# Multi-ticket web UI (Python standard library only, no extra installs)
#   uv run python test_07_BugTriageAgent_RCAInvestigator_UI_JQL.py
#   then open http://127.0.0.1:8000
#   Input: a JQL query, or Jira IDs separated by commas/spaces (KAN-31, KAN-35)
#   Table: Work | Assignee | Reporter | Priority | Bug triage (link to the report)
# ---------------------------------------------------------------------------
import html
import json
import queue
import re
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LABELS = [
    "AGENT 1 - Senior Bug Triage Analyst (Severity / Priority / Category)",
    "AGENT 2 - Root Cause Investigator (Why it broke, and where)",
    "AGENT 3 - Test Strategy Advisor (How we prove it is fixed)",
]
MAX_ISSUES = int(os.getenv("TRIAGE_MAX_ISSUES", "50"))   # cap on rows one search returns
SEARCH_FIELDS = ["summary", "issuetype", "status", "reporter", "assignee", "priority",
                 "components", "versions", "labels", "created", "environment", "description"]
KEY_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]*-\d+")

ISSUES = {}          # key -> {"summary", "url", "bug_report"} from the latest searches
JOBS = {}            # job_id -> {"key", "status", "bug_report", "report", "error", "started", "finished"}
LATEST = {}          # key -> job_id of that ticket's most recent triage
STATE_LOCK = threading.Lock()
TRIAGE_QUEUE = queue.Queue()   # one worker runs the crew, one ticket at a time


def to_jql(text):
    """Return (jql, keys). A list of Jira IDs becomes 'key in (...)'; anything
    else is treated as JQL and sent to Jira unchanged."""
    text = text.strip()
    keys = [k.upper() for k in KEY_RE.findall(text)]
    if keys and not re.sub(r"[\s,;]+", "", KEY_RE.sub("", text)):
        keys = list(dict.fromkeys(keys))          # de-duplicate, keep order
        return f"key in ({', '.join(keys)}) ORDER BY key DESC", keys
    return text, []


def search_jira(jql):
    """Run a JQL search (Jira Cloud /rest/api/2/search/jql, paged) and return
    (issues, truncated). v2 keeps descriptions as plain text for the agents."""
    base_url = os.getenv("JIRA_BASE_URL", "").rstrip("/")
    email = os.getenv("JIRA_EMAIL")
    token = os.getenv("JIRA_API_TOKEN") or os.getenv("JIRA_TOKEN")
    if not (base_url and email and token):
        raise ValueError("Set JIRA_BASE_URL, JIRA_EMAIL and JIRA_API_TOKEN in .env")

    issues, page_token = [], None
    while len(issues) < MAX_ISSUES:
        body = {"jql": jql, "fields": SEARCH_FIELDS, "maxResults": min(50, MAX_ISSUES - len(issues))}
        if page_token:
            body["nextPageToken"] = page_token
        r = requests.post(f"{base_url}/rest/api/2/search/jql", json=body, auth=(email, token),
                          headers={"Accept": "application/json"}, timeout=30)
        if r.status_code == 401:
            raise ValueError("Jira rejected the credentials. Check JIRA_EMAIL and JIRA_API_TOKEN")
        if r.status_code == 400:
            msgs = r.json().get("errorMessages") or ["Jira could not run this query"]
            raise ValueError(" ".join(msgs))
        r.raise_for_status()
        data = r.json()
        issues += data.get("issues", [])
        page_token = data.get("nextPageToken")
        if data.get("isLast", True) or not page_token:
            break
    return issues, bool(page_token) and len(issues) >= MAX_ISSUES


def to_row(issue, base_url):
    """The fields the table shows for one Jira issue."""
    f = issue["fields"]

    def name(field):
        v = f.get(field) or {}
        return v.get("displayName") or v.get("name") or ""

    return {
        "key": issue["key"],
        "summary": f.get("summary", ""),
        "type": name("issuetype"),
        "status": name("status"),
        "done": ((f.get("status") or {}).get("statusCategory") or {}).get("key") == "done",
        "assignee": name("assignee"),
        "reporter": name("reporter"),
        "priority": name("priority"),
        "url": f"{base_url}/browse/{issue['key']}",
    }


def job_view(job_id):
    job = JOBS[job_id]
    start = job.get("started")
    end = job.get("finished") or time.time()
    return {"job_id": job_id, "status": job["status"], "error": job.get("error"),
            "elapsed": round(end - start) if start else 0}


def triage_worker():
    while True:
        job_id = TRIAGE_QUEUE.get()
        job = JOBS[job_id]
        job["status"], job["started"] = "running", time.time()
        try:
            result = crew.kickoff(inputs={"bug_report": job["bug_report"]})
            parts = [f"FINAL TRIAGE REPORT - {job['key']}", "=" * 70]
            for label, task_output in zip(LABELS, result.tasks_output):
                parts += ["", "#" * 70, f"# {label}", "#" * 70, "", task_output.raw]
            job["report"], job["status"] = "\n".join(parts), "done"
        except Exception as e:
            job["status"], job["error"] = "error", f"{type(e).__name__}: {e}"
        finally:
            job["finished"] = time.time()
            TRIAGE_QUEUE.task_done()


PAGE = r"""<!doctype html>
<meta charset="utf-8">
<title>Bug Triage - JQL</title>
<style>
  :root { --line:#dfe1e6; --muted:#626f86; --link:#0c66e4; }
  body { font: 14px -apple-system, "Segoe UI", system-ui, sans-serif; color:#172b4d; margin: 24px; }
  h2 { margin: 0 0 14px; font-weight: 600; }
  .bar { display:flex; gap:8px; align-items:center; flex-wrap:wrap; }
  #q { flex:1; min-width:420px; font:13px ui-monospace, Consolas, monospace; padding:8px 10px;
       border:2px solid var(--line); border-radius:4px; }
  #q:focus { outline:none; border-color:#388bff; }
  button { font:inherit; padding:7px 12px; border-radius:4px; border:1px solid var(--line);
           background:#f7f8f9; cursor:pointer; }
  button.primary { background:#0c66e4; color:#fff; border-color:#0c66e4; }
  button:disabled { opacity:.5; cursor:default; }
  #msg { color:var(--muted); margin:10px 0; min-height:18px; }
  #msg.err { color:#c9372c; }
  table { border-collapse:collapse; width:100%; table-layout:fixed; }
  th, td { border-bottom:1px solid var(--line); padding:0 12px; height:52px; text-align:left;
           white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
  th { background:#f7f8f9; font-weight:600; color:#44546f; height:44px; border-top:1px solid var(--line); }
  th + th, td + td { border-left:1px solid var(--line); }
  tr:hover td { background:#f7f8f9; }
  col.c-chk { width:44px } col.c-asg, col.c-rep { width:19% } col.c-pri { width:56px } col.c-tri { width:190px }
  .work { display:flex; align-items:center; gap:10px; overflow:hidden; }
  .work a { color:var(--link); text-decoration:none; flex:none; }
  .work a:hover { text-decoration:underline; }
  .work a.done { text-decoration:line-through; }
  .work span { overflow:hidden; text-overflow:ellipsis; }
  .who { display:flex; align-items:center; gap:10px; }
  .av { width:28px; height:28px; border-radius:50%; flex:none; display:grid; place-items:center;
        color:#fff; font-size:11px; font-weight:600; }
  .av.none { background:#dcdfe4; }
  .muted { color:var(--muted); }
  td.pri { text-align:center; }
  .tri a { color:var(--link); font-weight:500; text-decoration:none; }
  .tri a:hover { text-decoration:underline; }
  .tri .link { background:none; border:none; padding:0; color:var(--link); cursor:pointer; }
  .tri .rerun { margin-left:8px; color:var(--muted); }
  .tri .fail { color:#c9372c; }
  .spin { display:inline-block; width:10px; height:10px; margin-right:6px; border:2px solid #b3b9c4;
          border-top-color:#0c66e4; border-radius:50%; animation:s 0.8s linear infinite; vertical-align:-1px; }
  @keyframes s { to { transform:rotate(360deg) } }
  .empty { text-align:center; color:var(--muted); height:80px; }
</style>
<h2>Bug Triage Crew</h2>
<form class="bar" id="f">
  <input id="q" autofocus autocomplete="off"
    placeholder="JQL: project = KAN AND issuetype = Bug ORDER BY created DESC   or IDs: KAN-31, KAN-35">
  <button class="primary" id="go">Search</button>
  <button type="button" id="tsel" disabled>Triage selected</button>
</form>
<div id="msg"></div>
<table>
  <colgroup><col class="c-chk"><col><col class="c-asg"><col class="c-rep"><col class="c-pri"><col class="c-tri"></colgroup>
  <thead><tr><th><input type="checkbox" id="all"></th><th>Work</th><th>Assignee</th>
    <th>Reporter</th><th title="Priority">P</th><th>Bug triage</th></tr></thead>
  <tbody id="rows"><tr><td class="empty" colspan="6">Enter a JQL query or Jira IDs and press Search.</td></tr></tbody>
</table>
<script>
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let rows = [], jobs = {}, poll = null;

const BUG = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#e5493a" stroke-width="2" stroke-linecap="round">
  <rect x="7" y="7" width="10" height="13" rx="5"/><path d="M12 11v9M9 4l2 3M15 4l-2 3M7 12H3M21 12h-4M7 17l-3 2M17 17l3 2M7 9L4 7M17 9l3-2"/></svg>`;
const TYPE = c => `<svg width="16" height="16" viewBox="0 0 16 16"><rect width="16" height="16" rx="3" fill="${c}"/></svg>`;
const typeIcon = t => /bug/i.test(t) ? BUG : TYPE(/story/i.test(t) ? "#63ba3c" : /epic/i.test(t) ? "#904ee2" : "#4bade8");
const chev = (c, d) => `<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="${c}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="${d}"/></svg>`;
const PRI = {
  highest: chev("#e5493a", "M3 8l5-5 5 5M3 13l5-5 5 5"), high: chev("#e5493a", "M3 10.5l5-5 5 5"),
  medium: chev("#e97f33", "M3 6h10M3 10h10"), low: chev("#4688ec", "M3 5.5l5 5 5-5"),
  lowest: chev("#4688ec", "M3 3l5 5 5-5M3 8l5 5 5-5"),
};
const COLORS = ["#5243aa", "#0055cc", "#1f845a", "#a54800", "#ae2e24", "#206a83", "#943d73"];
function avatar(name) {
  if (!name) return `<div class="who"><div class="av none"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#626f86" stroke-width="2"><circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/></svg></div><span class="muted">Unassigned</span></div>`;
  const ini = name.split(/\s+/).map(w => w[0]).slice(0, 2).join("").toUpperCase();
  const c = COLORS[[...name].reduce((a, ch) => a + ch.charCodeAt(0), 0) % COLORS.length];
  return `<div class="who"><div class="av" style="background:${c}">${esc(ini)}</div><span>${esc(name)}</span></div>`;
}
const mmss = s => s < 60 ? `${s}s` : `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`;

function triageCell(key) {
  const j = jobs[key];
  if (!j) return `<button class="link" onclick="triage(['${key}'])">Run triage</button>`;
  if (j.status === "queued") return `<span class="muted">Queued&hellip;</span>`;
  if (j.status === "running") return `<span><span class="spin"></span>Running ${mmss(j.elapsed)}</span>`;
  if (j.status === "done") return `<a href="/report/${j.job_id}" target="_blank">View triage &#8599;</a>` +
    `<button class="link rerun" title="Run the triage again" onclick="triage(['${key}'])">&#8635;</button>`;
  return `<span class="fail" title="${esc(j.error)}">Failed</span>` +
    `<button class="link rerun" title="${esc(j.error)}" onclick="triage(['${key}'])">Retry</button>`;
}

function render() {
  if (!rows.length) return;
  $("rows").innerHTML = rows.map(r => `<tr>
    <td><input type="checkbox" class="sel" value="${r.key}"></td>
    <td><div class="work">${typeIcon(r.type)}<a href="${esc(r.url)}" target="_blank" class="${r.done ? "done" : ""}"
        title="${esc(r.status)}">${r.key}</a><span title="${esc(r.summary)}">${esc(r.summary)}</span></div></td>
    <td>${avatar(r.assignee)}</td><td>${avatar(r.reporter)}</td>
    <td class="pri" title="${esc(r.priority)}">${PRI[(r.priority || "").toLowerCase()] || esc(r.priority)}</td>
    <td class="tri" id="t-${r.key}">${triageCell(r.key)}</td></tr>`).join("");
  document.querySelectorAll(".sel").forEach(c => c.onchange = updateSel);
  $("all").checked = false; updateSel();
}
function refreshTriage() { rows.forEach(r => { const td = $("t-" + r.key); if (td) td.innerHTML = triageCell(r.key); }); }
function updateSel() {
  const n = document.querySelectorAll(".sel:checked").length;
  $("tsel").disabled = !n; $("tsel").textContent = n ? `Triage selected (${n})` : "Triage selected";
}
$("all").onchange = e => { document.querySelectorAll(".sel").forEach(c => c.checked = e.target.checked); updateSel(); };
const say = (t, err) => { $("msg").textContent = t; $("msg").className = err ? "err" : ""; };

$("f").onsubmit = async e => {
  e.preventDefault();
  const query = $("q").value.trim();
  if (!query) return say("Enter a JQL query or one or more Jira IDs.", true);
  $("go").disabled = true; say("Searching Jira…");
  try {
    const r = await (await fetch("/api/search", {method: "POST", body: JSON.stringify({query})})).json();
    if (r.error) { say(r.error, true); return; }
    rows = r.issues; jobs = r.jobs;
    if (!rows.length) $("rows").innerHTML = `<tr><td class="empty" colspan="6">No tickets match this query.</td></tr>`;
    render();
    say(`${rows.length} ticket(s)${r.truncated ? ` (first ${rows.length} only)` : ""}  ·  JQL: ${r.jql}`
        + (r.missing.length ? `  ·  not found: ${r.missing.join(", ")}` : ""));
    startPoll();
  } catch (err) { say("Search failed: " + err, true); }
  finally { $("go").disabled = false; }
};

$("tsel").onclick = () => triage([...document.querySelectorAll(".sel:checked")].map(c => c.value));
async function triage(keys) {
  const r = await (await fetch("/api/triage", {method: "POST", body: JSON.stringify({keys})})).json();
  if (r.error) return say(r.error, true);
  jobs = r.jobs; refreshTriage(); startPoll();
}
function startPoll() {
  if (poll) return;
  poll = setInterval(async () => {
    const active = Object.values(jobs).some(j => j.status === "queued" || j.status === "running");
    if (!active) { clearInterval(poll); poll = null; return; }
    jobs = await (await fetch("/api/status")).json(); refreshTriage();
  }, 2000);
}
</script>
"""

REPORT_PAGE = r"""<!doctype html>
<meta charset="utf-8">
<title>Triage - __KEY__</title>
<style>
  body { font: 14px -apple-system, "Segoe UI", system-ui, sans-serif; color:#172b4d; max-width:1000px; margin:24px auto; padding:0 16px; }
  h2 { margin:0 0 4px; } h2 a { color:#0c66e4; text-decoration:none; }
  .sub { color:#626f86; margin-bottom:12px; }
  button { font:inherit; padding:7px 14px; border-radius:4px; border:1px solid #0c66e4; background:#0c66e4; color:#fff; cursor:pointer; }
  textarea { width:100%; height:72vh; margin-top:10px; font:13px ui-monospace, Consolas, monospace; padding:10px; box-sizing:border-box; }
  details { margin-top:14px; } pre { white-space:pre-wrap; background:#f7f8f9; padding:12px; }
</style>
<h2><a href="__URL__" target="_blank">__KEY__</a> &middot; Bug triage</h2>
<div class="sub">__SUMMARY__ &middot; finished __WHEN__</div>
<button id="copy">Copy report</button>
<textarea id="out" readonly>__REPORT__</textarea>
<details><summary>Jira ticket as sent to the agents</summary><pre>__TICKET__</pre></details>
<script>
document.getElementById("copy").onclick = async e => {
  await navigator.clipboard.writeText(document.getElementById("out").value);
  e.target.textContent = "Copied"; setTimeout(() => e.target.textContent = "Copy report", 1200);
};
</script>
"""


class TriageHandler(BaseHTTPRequestHandler):
    def _send(self, code, body, content_type="application/json"):
        data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _all_jobs(self):
        with STATE_LOCK:
            return {key: job_view(job_id) for key, job_id in LATEST.items()}

    def do_GET(self):
        if self.path == "/":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if self.path == "/api/status":
            return self._send(200, self._all_jobs())
        if self.path.startswith("/report/"):
            job = JOBS.get(self.path.rsplit("/", 1)[-1])
            if not job or job["status"] != "done":
                return self._send(404, "<p>This triage report is not ready (or the server was restarted).</p>",
                                  "text/html; charset=utf-8")
            info = ISSUES.get(job["key"], {})
            page = REPORT_PAGE
            for name, value in (("__KEY__", job["key"]), ("__URL__", info.get("url", "#")),
                                ("__SUMMARY__", info.get("summary", "")),
                                ("__WHEN__", time.strftime("%d %b %Y %H:%M", time.localtime(job["finished"]))),
                                ("__TICKET__", job["bug_report"]), ("__REPORT__", job["report"])):
                page = page.replace(name, html.escape(value))
            return self._send(200, page, "text/html; charset=utf-8")
        self._send(404, {"error": "Not found"})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self._send(400, {"error": "Invalid request body"})

        if self.path == "/api/search":
            jql, keys = to_jql(str(body.get("query", "")))
            if not jql:
                return self._send(400, {"error": "Enter a JQL query or one or more Jira IDs"})
            try:
                issues, truncated = search_jira(jql)
            except ValueError as e:
                return self._send(200, {"error": str(e)})
            except requests.RequestException as e:
                return self._send(200, {"error": f"Jira request failed: {e}"})
            base_url = os.getenv("JIRA_BASE_URL", "").rstrip("/")
            rows = [to_row(i, base_url) for i in issues]
            with STATE_LOCK:
                for issue, row in zip(issues, rows):
                    ISSUES[row["key"]] = {"summary": row["summary"], "url": row["url"],
                                          "bug_report": format_bug_report(row["key"], issue["fields"])}
            found = {r["key"] for r in rows}
            return self._send(200, {"jql": jql, "issues": rows, "truncated": truncated,
                                    "missing": [k for k in keys if k not in found],
                                    "jobs": self._all_jobs()})

        if self.path == "/api/triage":
            keys = [str(k).upper() for k in body.get("keys", [])]
            if not keys:
                return self._send(400, {"error": "Select at least one ticket"})
            with STATE_LOCK:
                for key in keys:
                    if key not in ISSUES:
                        continue                       # only tickets shown by a search
                    current = LATEST.get(key)
                    if current and JOBS[current]["status"] in ("queued", "running"):
                        continue                       # already in progress
                    job_id = uuid.uuid4().hex
                    JOBS[job_id] = {"key": key, "status": "queued", "bug_report": ISSUES[key]["bug_report"]}
                    LATEST[key] = job_id
                    TRIAGE_QUEUE.put(job_id)
            return self._send(202, {"jobs": self._all_jobs()})

        self._send(404, {"error": "Not found"})

    def log_message(self, fmt, *args):
        pass  # keep the terminal for CrewAI's verbose agent output


if __name__ == "__main__":
    threading.Thread(target=triage_worker, daemon=True).start()
    port = int(os.getenv("TRIAGE_UI_PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), TriageHandler)
    print(f"\n🔍 QA Bug Triage Crew (JQL / multi-ID) running at http://127.0.0.1:{port}  (Ctrl+C to stop)\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
