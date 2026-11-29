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
# Task 4: RCA Classification (a fixed-vocabulary data point per bug)
#   The values below are a closed list on purpose: every bug gets the same
#   words, so the results can be counted and charted later (results/rca_data.csv).
# ---------------------------------------------------------------------------
import json
from typing import List, Literal, get_args, get_origin
from pydantic import BaseModel, Field

RootCause = Literal["Code defect", "Requirement gap", "Design flaw", "Configuration / Environment",
                    "Data issue", "Third-party / Integration", "Infrastructure / Deployment", "Undetermined"]
Factor = Literal["Code defect", "Requirement gap", "Design flaw", "Configuration / Environment",
                 "Data issue", "Third-party / Integration", "Infrastructure / Deployment",
                 "Testing gap", "Code review gap", "Process / Communication gap"]


class RCAClassification(BaseModel):
    root_cause_category: RootCause = Field(description="The ONE category of the primary root cause")
    sub_category: str = Field(description="3-6 words naming the specific cause, e.g. 'Case-sensitive search comparison'")
    rca_summary: str = Field(description="One sentence: what broke, where, and why")
    suspected_location: str = Field(description="Where the fault most likely is: function, file, query or config, short")
    next_step: str = Field(description="The single fastest check that confirms or rules out the primary hypothesis")
    blast_radius: str = Field(description="Other features likely affected by the same cause, short; 'None identified' if none")
    contributing_factors: List[Factor] = Field(description="Other factors that let the bug happen or escape; may be empty")
    injected_phase: Literal["Requirements", "Design", "Development", "Deployment / Release",
                            "Operations", "Unknown"] = Field(description="Phase where the defect was introduced")
    layer: Literal["Frontend", "Backend / API", "Database", "Infrastructure", "Third-party", "Unknown"]
    component: str = Field(description="Affected component or module, short")
    testing_gap: bool = Field(description="True if a reasonable test should have caught this before release")
    should_have_been_caught_at: Literal["Unit", "API / Integration", "E2E / UI",
                                        "Manual / Exploratory", "Not applicable"]
    severity: str = Field(description="Severity from the triage verdict, e.g. 'S2'")
    priority: str = Field(description="Priority from the triage verdict, e.g. 'P1'")
    confidence: Literal["High", "Medium", "Low"]
    root_cause_confirmed: bool = Field(description="True only if the evidence proves the cause; False while it is still a hypothesis awaiting its kill test")


def _classification_template():
    """A JSON example of RCAClassification for the prompt, built from the model so
    the allowed values in the prompt can never drift from the ones validated."""
    template = {}
    for name, field in RCAClassification.model_fields.items():
        ann = field.annotation
        options = get_args(get_args(ann)[0]) if get_origin(ann) in (list, List) else get_args(ann)
        if options:
            template[name] = (["zero or more of: " + " | ".join(options)] if get_origin(ann) in (list, List)
                              else " | ".join(options))
        elif ann is bool:
            template[name] = "true | false"
        else:
            template[name] = field.description or "text"
    return template


classification_task = Task(
    description="""Classify this bug's root cause as one data point for defect metrics.
Read the triage verdict, the root cause analysis and the test strategy from the previous
tasks. Do not re-investigate; summarise what they concluded.

{bug_report}

Rules:
- root_cause_category comes from the PRIMARY hypothesis:
  Code defect = the implementation does not do what was intended (logic, missing check, wrong comparison).
  Requirement gap = the behaviour was never specified, or was specified ambiguously or wrongly.
  Design flaw = built as specified, but the design itself cannot work correctly.
  Configuration / Environment = a setting, flag or environment difference, not code.
  Data issue = bad, missing or migrated data.
  Third-party / Integration = an external service, SDK or contract between systems.
  Infrastructure / Deployment = build, release, scaling, network or hosting.
  Undetermined = the analysis did not converge on a cause.
- contributing_factors: add "Testing gap" when the test strategy names a missing test that
  would have caught this; add "Requirement gap" when the expected behaviour is unstated even if
  the main cause is code. Never repeat the root_cause_category here.
- root_cause_confirmed is False when the primary hypothesis still awaits its kill test.
- severity and priority are copied from the triage verdict.
- suspected_location, next_step and blast_radius summarise the root cause analysis's primary
  hypothesis, its kill test and its blast radius in one short line each. Developers read these
  in Jira without the full analysis, so be concrete.""",
    # No output_pydantic here: CrewAI would send response_format=json_schema, which
    # DeepSeek rejects ("This response_format type is unavailable now"). The agent
    # writes plain JSON instead and the UI validates it against RCAClassification.
    expected_output="Only this JSON object, no other text, using exactly one allowed value "
                    "where a list of options is shown:\n" + json.dumps(_classification_template(), indent=2),
    agent=root_cause_agent,
    context=[triage_task, root_cause_task, test_task],
)


# ---------------------------------------------------------------------------
# Step 3 + 4 - Assemble the Crew and kick it off
# ---------------------------------------------------------------------------
crew = Crew(
    agents=[bug_analyst, root_cause_agent, test_recommender],
    tasks=[triage_task, root_cause_task, test_task, classification_task],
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
import csv
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LABELS = [
    "AGENT 1 - Senior Bug Triage Analyst (Severity / Priority / Category)",
    "AGENT 2 - Root Cause Investigator (Why it broke, and where)",
    "AGENT 3 - Test Strategy Advisor (How we prove it is fixed)",
    "RCA CLASSIFICATION - one data point for defect metrics",
]
MAX_ISSUES = int(os.getenv("TRIAGE_MAX_ISSUES", "50"))   # cap on rows one search returns
SEARCH_FIELDS = ["summary", "issuetype", "status", "reporter", "assignee", "priority",
                 "components", "versions", "labels", "created", "environment", "description"]
KEY_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]*-\d+")

ISSUES = {}          # key -> {"summary", "url", "bug_report"} from the latest searches
JOBS = {}            # job_id -> {"key", "status", "bug_report", "sections", "report", "error",
                     #            "started", "finished", "comment_url", "posting"}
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


# ---- Posting the triage back to Jira as a comment ---------------------------
JIRA_COMMENT_LIMIT = 32000     # Jira rejects comment bodies over 32,767 characters
CODE_LANGS = {"ts": "javascript", "typescript": "javascript", "js": "javascript",
              "javascript": "javascript", "py": "python", "python": "python", "java": "java",
              "sql": "sql", "json": "json", "xml": "xml", "html": "html", "bash": "bash",
              "sh": "bash", "shell": "bash", "powershell": "bash", "yaml": "yaml"}


def md_inline(text):
    """Markdown inline formatting -> Jira wiki markup (bold, italics, code, links)."""
    text = text.replace("{", r"\{")                                    # {x} is a Jira macro
    text = re.sub(r"`([^`]+)`", lambda m: "{{" + m.group(1) + "}}", text)
    text = re.sub(r"\*\*(.+?)\*\*", "\x00\\1\x00", text)                # protect **bold**
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"_\1_", text)   # *italic*
    text = text.replace("\x00", "*")
    return re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r"[\1|\2]", text)


def md_to_jira(md):
    """Convert the agents' Markdown to Jira wiki markup, so the comment shows real
    headings, lists, tables and code blocks instead of raw ## and ** symbols."""
    out, in_code = [], False
    for line in md.splitlines():
        fence = re.match(r"\s*```\s*([\w+-]*)", line)
        if fence:
            if in_code:
                out.append("{code}")
            else:
                lang = CODE_LANGS.get(fence.group(1).lower())
                out.append("{code:" + lang + "}" if lang else "{code}")
            in_code = not in_code
            continue
        if in_code:
            out.append(line)
            continue
        stripped = line.strip()
        if (out and out[-1].startswith("|") and not out[-1].startswith("||")
                and re.fullmatch(r"\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)*\|?", stripped)):
            # table separator: turn the row above into a header row
            cells = [c.strip() for c in out[-1].strip("|").split("|")]
            out[-1] = "||" + "||".join(cells) + "||"
            continue
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", stripped):
            out.append("----")
            continue
        m = re.match(r"(#{1,6})\s+(.*)", stripped)
        if m:
            out.append(f"h{max(3, len(m.group(1)))}. {md_inline(m.group(2))}")
            continue
        m = re.match(r"(\s*)([-*+]|\d+[.)])\s+(.*)", line)
        if m:
            depth = len(m.group(1).replace("\t", "  ")) // 2 + 1
            mark = "#" if m.group(2)[0].isdigit() else "*"
            out.append(f"{mark * depth} {md_inline(m.group(3))}")
            continue
        if stripped.startswith(">"):
            out.append("bq. " + md_inline(stripped.lstrip("> ")))
            continue
        if stripped.startswith("|"):
            out.append("|" + "|".join(md_inline(c.strip()) for c in stripped.strip("|").split("|")) + "|")
            continue
        out.append(md_inline(line))
    if in_code:
        out.append("{code}")
    return "\n".join(out)


def build_comment(job):
    """The Jira comment: the RCA summary only (the classification fields as a table).
    The detailed root cause analysis stays on the report page in the triage UI."""
    c = job.get("classification")
    if not c:
        raise ValueError("This triage has no RCA summary (the classification step could not be read). "
                         "Run the triage again to post it.")
    when = time.strftime("%d %b %Y %H:%M", time.localtime(job["finished"]))
    table = "\n".join(f"||{label}|{md_inline(class_value(c, field))}|" for label, field in CLASS_ROWS)
    parts = [f"h3. RCA summary: {job['key']}", table,
             f"_Summarised by the CrewAI bug triage crew on {when}. The detailed analysis is in the "
             f"triage report. Review before acting on it._"]
    body = "\n\n".join(parts)
    if len(body) > JIRA_COMMENT_LIMIT:
        body = body[:JIRA_COMMENT_LIMIT] + "\n\n_(Cut to fit Jira's comment size limit. The full analysis is in the triage UI.)_"
    return body


def post_jira_comment(key, body):
    """Add a comment to a Jira issue (REST API v2, wiki markup). Returns its URL."""
    base_url = os.getenv("JIRA_BASE_URL", "").rstrip("/")
    email = os.getenv("JIRA_EMAIL")
    token = os.getenv("JIRA_API_TOKEN") or os.getenv("JIRA_TOKEN")
    if not (base_url and email and token):
        raise ValueError("Set JIRA_BASE_URL, JIRA_EMAIL and JIRA_API_TOKEN in .env")
    r = requests.post(f"{base_url}/rest/api/2/issue/{key}/comment", json={"body": body},
                      auth=(email, token), headers={"Accept": "application/json"}, timeout=30)
    if r.status_code == 401:
        raise ValueError("Jira rejected the credentials. Check JIRA_EMAIL and JIRA_API_TOKEN")
    if r.status_code in (403, 404):
        raise ValueError(f"Jira refused: your account cannot comment on {key} (or it no longer exists)")
    if r.status_code == 400:
        data = r.json()
        msgs = data.get("errorMessages") or list((data.get("errors") or {}).values())
        raise ValueError(" ".join(msgs) or "Jira rejected the comment")
    r.raise_for_status()
    return f"{base_url}/browse/{key}?focusedCommentId={r.json()['id']}"


# ---- RCA classification: report section + one CSV row per bug -------------
RCA_CSV = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "rca_data.csv")
RCA_FIELDS = ["triaged_at", "key", "ticket_summary", "jira_priority", "root_cause_category",
              "sub_category", "contributing_factors", "injected_phase", "layer", "component",
              "testing_gap", "should_have_been_caught_at", "severity", "priority", "confidence",
              "root_cause_confirmed", "rca_summary", "suspected_location", "next_step",
              "blast_radius", "url"]
CSV_LOCK = threading.Lock()
CLASS_ROWS = [("Summary", "rca_summary"), ("Root cause category", "root_cause_category"),
              ("Sub-category", "sub_category"), ("Suspected location", "suspected_location"),
              ("Layer", "layer"), ("Component", "component"), ("Introduced in", "injected_phase"),
              ("Contributing factors", "contributing_factors"), ("Testing gap", "testing_gap"),
              ("Should have been caught at", "should_have_been_caught_at"),
              ("Severity / Priority", "sev_pri"), ("Confidence", "confidence"),
              ("Root cause confirmed", "root_cause_confirmed"), ("Next step", "next_step"),
              ("Blast radius", "blast_radius")]


def get_classification(task_output):
    """The structured classification as a dict, or None if the LLM's answer
    could not be read as one (the raw text is still shown in the report)."""
    if getattr(task_output, "pydantic", None) is not None:
        return task_output.pydantic.model_dump()
    raw = task_output.raw or ""
    start, end = raw.find("{"), raw.rfind("}")          # tolerate ```json fences or text around it
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(raw[start:end + 1])
    except ValueError:
        return None
    # Match allowed values case-insensitively ("code defect" -> "Code defect")
    for name, field in RCAClassification.model_fields.items():
        ann = field.annotation
        is_list = get_origin(ann) in (list, List)
        options = get_args(get_args(ann)[0]) if is_list else get_args(ann)
        if not options or name not in data:
            continue
        lookup = {o.lower(): o for o in options}
        fix = lambda v: lookup.get(str(v).strip().lower(), v)
        data[name] = [fix(v) for v in data[name]] if is_list and isinstance(data[name], list) else fix(data[name])
    try:
        return RCAClassification.model_validate(data).model_dump()
    except Exception:
        return None


def class_value(c, field):
    if field == "sev_pri":
        return f"{c['severity']} / {c['priority']}"
    v = c[field]
    if isinstance(v, bool):
        return "Yes" if v else "No"
    if isinstance(v, list):
        return ", ".join(v) or "None"
    return str(v)


def format_classification(c):
    """Markdown list for the report (and, converted, for the Jira comment)."""
    return "\n".join(f"- **{label}:** {class_value(c, field)}" for label, field in CLASS_ROWS)


def save_classification(job, c):
    """Upsert this ticket's row in results/rca_data.csv: one row per bug, latest triage wins."""
    info = ISSUES.get(job["key"], {})
    row = {"triaged_at": time.strftime("%Y-%m-%d %H:%M", time.localtime(job["finished"])),
           "key": job["key"], "ticket_summary": info.get("summary", ""),
           "jira_priority": info.get("priority", ""), "url": info.get("url", "")}
    row.update({k: ("; ".join(v) if isinstance(v, list) else v) for k, v in c.items()})
    with CSV_LOCK:
        os.makedirs(os.path.dirname(RCA_CSV), exist_ok=True)
        rows = []
        if os.path.exists(RCA_CSV):
            with open(RCA_CSV, newline="", encoding="utf-8-sig") as f:
                rows = [r for r in csv.DictReader(f) if r.get("key") != job["key"]]
        rows.append(row)
        with open(RCA_CSV, "w", newline="", encoding="utf-8-sig") as f:   # BOM so Excel reads UTF-8
            w = csv.DictWriter(f, fieldnames=RCA_FIELDS, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)


def job_view(job_id):
    job = JOBS[job_id]
    start = job.get("started")
    end = job.get("finished") or time.time()
    return {"job_id": job_id, "status": job["status"], "error": job.get("error"),
            "elapsed": round(end - start) if start else 0,
            "comment_url": job.get("comment_url"),
            "category": (job.get("classification") or {}).get("root_cause_category"),
            "sub_category": (job.get("classification") or {}).get("sub_category")}


def triage_worker():
    while True:
        job_id = TRIAGE_QUEUE.get()
        job = JOBS[job_id]
        job["status"], job["started"] = "running", time.time()
        try:
            result = crew.kickoff(inputs={"bug_report": job["bug_report"]})
            outputs = result.tasks_output
            job["sections"] = [(label, out.raw) for label, out in zip(LABELS, outputs)]
            job["finished"] = time.time()
            if len(outputs) == len(LABELS):
                c = get_classification(outputs[-1])
                if c:
                    job["classification"] = c
                    job["sections"][-1] = (LABELS[-1], format_classification(c))
                    try:
                        save_classification(job, c)
                    except OSError as e:      # e.g. the CSV is open in Excel
                        job["sections"][-1] = (LABELS[-1], job["sections"][-1][1]
                                               + f"\n\n(Not saved to results/rca_data.csv: {e})")
            parts = [f"FINAL TRIAGE REPORT - {job['key']}", "=" * 70]
            for label, raw in job["sections"]:
                parts += ["", "#" * 70, f"# {label}", "#" * 70, "", raw]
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
  col.c-chk { width:44px } col.c-asg, col.c-rep { width:19% } col.c-pri { width:56px } col.c-rc { width:170px } col.c-tri { width:270px }
  .chip { display:inline-block; padding:2px 8px; border-radius:3px; font-size:12px; font-weight:600; }
  .csv { margin-left:auto; color:var(--link); text-decoration:none; font-size:13px; }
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
  .tri .jira, .tri .posted { margin-left:12px; }
  .tri a.posted { color:#1f845a; font-weight:500; }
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
  <a class="csv" href="/rca-data.csv" title="One row per triaged bug: category, layer, testing gap...">Download RCA data (CSV)</a>
</form>
<div id="msg"></div>
<table>
  <colgroup><col class="c-chk"><col><col class="c-asg"><col class="c-rep"><col class="c-pri"><col class="c-rc"><col class="c-tri"></colgroup>
  <thead><tr><th><input type="checkbox" id="all"></th><th>Work</th><th>Assignee</th>
    <th>Reporter</th><th title="Priority">P</th><th>Root cause</th><th>Bug triage</th></tr></thead>
  <tbody id="rows"><tr><td class="empty" colspan="7">Enter a JQL query or Jira IDs and press Search.</td></tr></tbody>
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
    (j.comment_url
      ? `<a class="posted" href="${esc(j.comment_url)}" target="_blank" title="Open the comment in Jira">&#10003; In Jira</a>`
      : `<button class="link jira" title="Add the RCA summary to ${key} as a Jira comment (the detailed analysis stays in the report)" onclick="postJira('${j.job_id}', this)">Post RCA to Jira</button>`) +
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
    <td id="c-${r.key}">${rcCell(r.key)}</td>
    <td class="tri" id="t-${r.key}">${triageCell(r.key)}</td></tr>`).join("");
  document.querySelectorAll(".sel").forEach(c => c.onchange = updateSel);
  $("all").checked = false; updateSel();
}
function refreshTriage() {
  rows.forEach(r => {
    const td = $("t-" + r.key); if (td) td.innerHTML = triageCell(r.key);
    const rc = $("c-" + r.key); if (rc) rc.innerHTML = rcCell(r.key);
  });
}
const RC_COLORS = {"Code defect": ["#ffeceb", "#ae2e24"], "Requirement gap": ["#fff7d6", "#7f5f01"],
  "Design flaw": ["#f3f0ff", "#5e4db2"], "Configuration / Environment": ["#e9f2ff", "#0055cc"],
  "Data issue": ["#e7f9ff", "#206a83"], "Third-party / Integration": ["#fff3eb", "#a54800"],
  "Infrastructure / Deployment": ["#f1f2f4", "#44546f"], "Undetermined": ["#f1f2f4", "#626f86"]};
function rcCell(key) {
  const j = jobs[key];
  if (!j || !j.category) return `<span class="muted">&mdash;</span>`;
  const [bg, fg] = RC_COLORS[j.category] || ["#f1f2f4", "#44546f"];
  return `<span class="chip" style="background:${bg};color:${fg}" title="${esc(j.sub_category)}">${esc(j.category)}</span>`;
}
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
    if (!rows.length) $("rows").innerHTML = `<tr><td class="empty" colspan="7">No tickets match this query.</td></tr>`;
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
async function postJira(jobId, btn) {
  btn.disabled = true; btn.textContent = "Posting…";
  const r = await (await fetch("/api/comment", {method: "POST", body: JSON.stringify({job_id: jobId})})).json();
  if (r.error) { say("Post to Jira failed: " + r.error, true); btn.disabled = false; btn.textContent = "Post RCA to Jira"; return; }
  jobs = await (await fetch("/api/status")).json(); refreshTriage();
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
  button.ghost { background:#fff; color:#0c66e4; margin-left:8px; }
  button:disabled { opacity:.6; cursor:default; }
  #posted { margin-left:12px; color:#1f845a; font-weight:600; text-decoration:none; }
  #err { margin-left:12px; color:#c9372c; }
</style>
<h2><a href="__URL__" target="_blank">__KEY__</a> &middot; Bug triage</h2>
<div class="sub">__SUMMARY__ &middot; finished __WHEN__</div>
<button id="copy">Copy report</button>
<button id="post" class="ghost" data-job="__JOBID__" data-posted="__COMMENTURL__" title="Adds the RCA summary to the ticket; the detailed analysis stays on this page">Post RCA to Jira</button>
<a id="posted" target="_blank" hidden>&#10003; RCA posted to Jira &#8599;</a>
<span id="err"></span>
<textarea id="out" readonly>__REPORT__</textarea>
<details><summary>Jira ticket as sent to the agents</summary><pre>__TICKET__</pre></details>
<script>
const post = document.getElementById("post"), posted = document.getElementById("posted"), err = document.getElementById("err");
function showPosted(url) { post.hidden = true; posted.href = url; posted.hidden = false; }
if (post.dataset.posted) showPosted(post.dataset.posted);
document.getElementById("copy").onclick = async e => {
  await navigator.clipboard.writeText(document.getElementById("out").value);
  e.target.textContent = "Copied"; setTimeout(() => e.target.textContent = "Copy report", 1200);
};
post.onclick = async () => {
  post.disabled = true; post.textContent = "Posting…"; err.textContent = "";
  const r = await (await fetch("/api/comment", {method: "POST", body: JSON.stringify({job_id: post.dataset.job})})).json();
  if (r.error) { err.textContent = r.error; post.disabled = false; post.textContent = "Post RCA to Jira"; return; }
  showPosted(r.comment_url);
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
        if self.path == "/rca-data.csv":
            if not os.path.exists(RCA_CSV):
                return self._send(404, "<p>No RCA data yet: triage a bug first.</p>", "text/html; charset=utf-8")
            with CSV_LOCK, open(RCA_CSV, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", 'attachment; filename="rca_data.csv"')
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path == "/api/status":
            return self._send(200, self._all_jobs())
        if self.path.startswith("/report/"):
            job = JOBS.get(self.path.rsplit("/", 1)[-1])
            if not job or job["status"] != "done":
                return self._send(404, "<p>This triage report is not ready (or the server was restarted).</p>",
                                  "text/html; charset=utf-8")
            info = ISSUES.get(job["key"], {})
            page = REPORT_PAGE
            for name, value in (("__JOBID__", self.path.rsplit("/", 1)[-1]),
                                ("__COMMENTURL__", job.get("comment_url") or ""),
                                ("__KEY__", job["key"]), ("__URL__", info.get("url", "#")),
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
                    ISSUES[row["key"]] = {"summary": row["summary"], "url": row["url"], "priority": row["priority"],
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

        if self.path == "/api/comment":
            job_id = str(body.get("job_id", ""))
            with STATE_LOCK:
                job = JOBS.get(job_id)
                if not job or job["status"] != "done":
                    return self._send(400, {"error": "This triage is not finished (or the server was restarted)"})
                if job.get("comment_url"):
                    return self._send(200, {"comment_url": job["comment_url"]})   # never post twice
                if job.get("posting"):
                    return self._send(409, {"error": "Already posting this RCA to Jira"})
                job["posting"] = True
            try:
                job["comment_url"] = post_jira_comment(job["key"], build_comment(job))   # summary only
                return self._send(200, {"comment_url": job["comment_url"]})
            except ValueError as e:
                return self._send(200, {"error": str(e)})
            except requests.RequestException as e:
                return self._send(200, {"error": f"Jira request failed: {e}"})
            finally:
                job["posting"] = False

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
