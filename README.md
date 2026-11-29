# CrewAI QA Agents

A set of [CrewAI](https://docs.crewai.com/) exercises for QA work. Each Python script builds a *crew*: one or more AI agents that run tasks one after another, each passing its result to the next. They range from a single test-case-writing agent to a 4-agent pipeline that turns a Jira ticket into a full test suite, and a 3-agent bug triage crew that works on whole JQL queries, posts an RCA summary back to Jira and collects root-cause data for metrics.

| Script | Agents | LLM | Input | Output |
|---|---|---|---|---|
| [test_01_analyst_Agent.py](test_01_analyst_Agent.py) | 1 | Groq | Fixed feature text | 5–10 test cases (console) |
| [test_03_Reserch_Write_AIAgent.py](test_03_Reserch_Write_AIAgent.py) | 3 | Groq | Your app's login page | Login result, bug research, prevention checklist |
| [app_test_03_ui.py](app_test_03_ui.py) | – | – | UI for test_03 | Same, in the browser |
| [test04_CrewAI_ConnectJIRAMCP.py](test04_CrewAI_ConnectJIRAMCP.py) | 4 | DeepSeek | A Jira ticket | Requirements, test plan, test cases, Playwright scripts |
| [app_test_04_ui.py](app_test_04_ui.py) | – | – | UI for test04: type any ticket ID | Same, in the browser |
| [test_05_BugTriageAgent_RCAInvestigator.py](test_05_BugTriageAgent_RCAInvestigator.py) | 3 | Groq | One Jira bug ID (web page) | Triage verdict, root cause analysis, test strategy |
| [test_07_BugTriageAgent_RCAInvestigator_UI_JQL.py](test_07_BugTriageAgent_RCAInvestigator_UI_JQL.py) | 3 | DeepSeek | A JQL query or several Jira IDs (web page) | Ticket table with a triage report per bug, RCA summary posted to Jira, root-cause data in `results/rca_data.csv` |

---

## Quick start after cloning

Files that hold secrets or are generated (`.env`, `.venv`, `results/`, `screenshots/`) are not in the repo. Recreate them like this (Windows PowerShell, from this folder):

```powershell
# 1. Virtual environment + packages (needs uv: https://docs.astral.sh/uv/)
uv venv .venv --python 3.14
uv pip install --python .venv -r requirements.txt
.\.venv\Scripts\playwright install chromium     # browser for test_03

# 2. Your settings: copy the example, then put your own keys and tokens in .env
copy .env.example .env
```

`setup.ps1` / `setup.bat` do step 1 for you. [.env.example](.env.example) lists every setting, with comments saying which script uses it.

| Setting group | Used by | Where to get it |
|---|---|---|
| `DEEPSEEK_*` | test04, app_test_04_ui, test_07 | https://platform.deepseek.com/api_keys |
| `JIRA_*` | test04, app_test_04_ui, test_05, test_07 | API token: https://id.atlassian.com/manage-profile/security/api-tokens (test_07's **Post RCA to Jira** also needs permission to comment) |
| `GROQ_*` | test_01, test_03, test_05 | Free key: https://console.groq.com/keys |
| `TRIAGE_UI_PORT`, `TRIAGE_MAX_ISSUES` | test_05, test_07 (optional) | Web page port (default `8000`) and the most tickets one search shows (default `50`, test_07 only) |
| `APP_*`, `HEADLESS` | test_03 | Your app's login page (the example uses a public practice site) |

---

## How a CrewAI script works

Every script follows the same four steps:

1. **LLM ("the brain")**: `LLM(model="openai/<model>", api_key=..., base_url=...)`. Groq and DeepSeek both offer an OpenAI-compatible API, so the `openai/` prefix plus a `base_url` works for either.
2. **Agents**: each has a `role`, a `goal` and a `backstory` that shape how it answers, and optionally `tools` it can call.
3. **Tasks**: a `description` (what to do), an `expected_output` (what the answer must look like) and the `agent` that does it. `context=[other_task]` passes an earlier task's result in.
4. **Crew**: `Crew(agents=[...], tasks=[...], process=Process.sequential).kickoff()` runs the tasks in order.

---

## test_01_analyst_Agent.py: one agent

The simplest example: one agent, one task, no tools.

| Agent | Task | Output |
|---|---|---|
| **QA Engineer** (senior, 15 years' experience) | Write 5–10 test cases for a login page (username, password, submit, remember me) | Numbered list of test cases, printed to the console |

```powershell
.\.venv\Scripts\python.exe test_01_analyst_Agent.py
```

---

## test_03_Reserch_Write_AIAgent.py: login, research and write (3 agents)

The first agent drives a **real browser**; the other two work from its result.

```
.env ──► LoginTool (Playwright) ──► Login Tester ──► Research Analyst ──► Doc Writer ──► Checklist
                │
                └──► screenshots/login_YYYYMMDD_HHMMSS.png
```

| # | Agent | Tool | What it does | Output |
|---|---|---|---|---|
| 1 | **QA Login Tester** | `web_app_login` ([tools/login_tool.py](tools/login_tool.py)) | Opens `APP_URL` in Chromium, fills in the username and password, clicks Login and checks whether it worked | Pass/fail, final URL, page title, screenshot path, visible page text |
| 2 | **QA Research Analyst** | – | Lists the top 5 bug categories for this kind of app, each from a different area (UI, API, security, performance…) | Ranked table: name, area, frequency, example, impact |
| 3 | **QA Documentation Writer** | – | Turns the research into a checklist developers can use before a pull request | "Bug Prevention Checklist", 5–10 items |

**How the password is protected:** the agent only asks the tool to "log in". The tool reads `APP_URL`, `APP_USERNAME` and `APP_PASSWORD` from `.env` itself, so the password never reaches the LLM. If it appears in the page text, it is replaced with `********`.

**Note:** the research and checklist come from the LLM's general knowledge, not from testing your app. Only step 1 is a real test.

```powershell
.\.venv\Scripts\python.exe test_03_Reserch_Write_AIAgent.py          # add --no-ui to skip the UI
.\.venv\Scripts\streamlit.exe run app_test_03_ui.py                    # or run it from the UI
```

**app_test_03_ui.py** shows the `.env` settings (password hidden), a *Show the browser window* switch and a **▶ Run crew** button. Each agent gets a live status card (⏳ → 🔄 → ✅) and the results appear in tabs: login result with screenshot, research report, checklist (downloadable) and raw JSON. The last run is saved to `results/test_03_last_run.json`.

**Login settings** (in `.env`):

| Key | Required | Meaning |
|---|---|---|
| `APP_URL`, `APP_USERNAME`, `APP_PASSWORD` | Yes | The login page and credentials |
| `APP_USERNAME_SELECTOR` / `APP_PASSWORD_SELECTOR` / `APP_LOGIN_BUTTON_SELECTOR` | No (defaults `#username`, `#password`, `button[type=submit]`) | CSS locators for the form. Right-click a field → **Inspect**, then use `#id` or `[name=...]` |
| `APP_SUCCESS_SELECTOR` | No | An element that only appears after login. If empty, login counts as successful when the URL changes and the password box is gone |
| `HEADLESS` | No (default `false`) | `true` hides the browser |
| `APP_TIMEOUT_MS` | No (default `15000`) | How long to wait for page elements |

**Limitations:** it can't get past a CAPTCHA, MFA/OTP or SSO redirect, and the browser closes after login.

---

## test04_CrewAI_ConnectJIRAMCP.py: Jira ticket → test suite (4 agents)

Give it a Jira ticket and four agents produce everything a tester needs for it.

```
Jira ──► Jira Analyst ──► requirements ──► Test Plan Writer ──► test plan
 (MCP, REST fallback)          │                                    │
                               └──────────► Test Case Writer ◄──────┘
                                                  │
                                                  ▼
                                           Playwright Coder ──► pytest script
```

| # | Agent | Uses as input | What it does | Saved to `results/` |
|---|---|---|---|---|
| 1 | **Jira Analyst** (task 1) | Jira ticket | Fetches the ticket with the `fetch_jira_ticket` tool ([tools/jira_tool.py](tools/jira_tool.py)) | (kept in the JSON) |
| 1 | **Jira Analyst** (task 2) | The ticket | Extracts functional and non-functional requirements (FR-x / NFR-x), each with a quote from the ticket, plus acceptance criteria and open questions | `test_04_requirements.md` |
| 2 | **Test Plan Writer** | Requirements | Writes a 12-section test plan: objectives, scope, references, features, strategy, test types, environment, test data, entry/exit criteria, roles, risks, deliverables + traceability | `test_04_test_plan.md` |
| 3 | **Test Case Writer** | Requirements + test plan | Writes a test case table (ID, title, requirement ID, type, priority, preconditions, steps, data, expected result) and a coverage summary that flags any requirement without a test | `test_04_test_cases.md` |
| 4 | **Playwright Coder** | Requirements + test cases | Generates Python + pytest-playwright tests with Page Objects, reading `BASE_URL`, `TEST_USER`, `TEST_PASSWORD` from the environment, and lists the cases it couldn't automate | `test_04_playwright_scripts.md`, `test_04_playwright_tests.py` |

**How the Jira tool works:** it tries Atlassian's MCP server first and falls back to the Jira REST API. The URL, email and token come from `.env`, so they never reach the LLM. If the ticket can't be fetched, the run stops instead of letting the LLM invent requirements.

**No invented facts:** every agent is told to use only the ticket. Anything it doesn't state (URLs, dates, selectors, thresholds) is marked "To be confirmed", and guessed locators in the script are marked `# TODO: confirm locator`.

```powershell
.\.venv\Scripts\python.exe test04_CrewAI_ConnectJIRAMCP.py      # uses JIRA_ISSUE_KEY from .env
```

A run takes about 3–10 minutes: the later agents write long documents, and the console stays quiet while each one waits for DeepSeek.

### app_test_04_ui.py: the UI for test04

```powershell
.\.venv\Scripts\streamlit.exe run app_test_04_ui.py
```

- Type a **ticket ID** (e.g. `KAN-3`) and click **▶ Generate**.
- A progress row shows the 5 steps (Fetch ticket → Requirements → Test plan → Test cases → Playwright) with a timer.
- Results appear in tabs: raw ticket, requirements, test plan, test cases (each downloadable as `.md`), Playwright script (downloadable as `.py`) and raw JSON.
- Each ticket is saved to `results/test_04_<TICKET>.json`. The sidebar's **Previous runs** reopens one without running the agents again.
- One run at a time: it's meant for one person on their own machine.

---

## test_05 and test_07: bug triage crew (3 agents)

Both scripts run the same three specialist agents on Jira bugs and serve a small web page (Python standard library only, no Streamlit). They differ in how many tickets you can give them and which LLM they use. test_07 adds a fourth task (RCA classification, run by agent 2) and can post an RCA summary back to Jira.

| # | Agent | Gets | What it produces |
|---|---|---|---|
| 1 | **Senior Bug Triage Analyst** | The Jira ticket | Severity (S0–S4) and priority (P0–P4), each quoting the line of the ticket that justifies it; whether it agrees with the reporter and the Jira priority; category, affected component, business impact, missing information, confidence |
| 2 | **Root Cause Investigator** | The ticket + agent 1's verdict | What differs between the working and failing case, a main hypothesis with a confidence % plus two alternatives, which layer is at fault (and which is cleared), ordered investigation steps, blast radius, what it couldn't determine |
| 3 | **Test Strategy Advisor** | The ticket + agents 1 and 2 | The test that should have caught the bug, a verification test, a 3–5 case regression set, boundary and edge cases, Playwright TypeScript code, exit criteria |

**How the ticket reaches the agents:** the ticket is fetched with plain Python (Jira REST API v2, so the description arrives as plain text; test_05 reads one issue, test_07 runs a JQL search), turned into a text bug report, and passed in with `crew.kickoff(inputs={"bug_report": ...})`. Every task description contains `{bug_report}`, so all three agents see the original ticket. `context=[...]` only adds the *earlier agents' answers*, not the ticket itself.

### test_05_BugTriageAgent_RCAInvestigator.py: one ticket (Groq)

```powershell
.\.venv\Scripts\python.exe test_05_BugTriageAgent_RCAInvestigator.py     # then open http://127.0.0.1:8000
```

Type one Jira ID (e.g. `KAN-31`) and click **Triage**. The page shows a timer while the crew runs, then the full report in a text box with a **Copy** button.

### test_07_BugTriageAgent_RCAInvestigator_UI_JQL.py: JQL or many tickets (DeepSeek)

```powershell
.\.venv\Scripts\python.exe test_07_BugTriageAgent_RCAInvestigator_UI_JQL.py     # then open http://127.0.0.1:8000
```

```
edit box ──► to_jql() ──► search_jira() ──► Jira /rest/api/2/search/jql   (one call per search)
                               │
                               ▼
              table rows + bug text saved per ticket
                               │  Run triage / Triage selected
                               ▼
              TRIAGE_QUEUE ──► triage_worker() ──► crew.kickoff()   (one ticket at a time)
                               │        agents 1-3, then the RCA classification
                               ├──► results/rca_data.csv   (one row per bug)
                               ▼
              "View triage ↗" link ──► report page: full report + Copy report
                               │  Post RCA to Jira  (you click it)
                               ▼
              Jira /rest/api/2/issue/{key}/comment   (RCA summary table only)
```

- **Input:** one edit box takes either JQL (`project = KAN AND issuetype = Bug ORDER BY created DESC`) or Jira IDs separated by commas or spaces (`KAN-31, KAN-35`). IDs become `key in (...)` automatically; IDs that don't exist are listed under the table.
- **Table**, styled like Jira's list view: checkbox, Work (bug icon, key linking to Jira, summary), Assignee, Reporter, priority icon, **Root cause** (a coloured category chip once triaged) and **Bug triage**. Keys of resolved tickets are crossed out. **Download RCA data (CSV)** sits above the table.
- **Triage:** click **Run triage** on a row, or tick rows and click **Triage selected (n)**. The cell moves from *Queued* to *Running 1m 05s* to **View triage ↗** · **Post RCA to Jira**. Use ↻ to run it again, or **Retry** if it failed (hover to see the error).
- **Report page:** opens in a new tab with the full report (triage verdict, **detailed RCA**, test strategy, RCA classification), **Copy report**, **Post RCA to Jira** and, underneath, the Jira ticket exactly as the agents received it.
- **Post RCA to Jira:** a button in the table and on the report page adds **the RCA summary** to the ticket as a comment: a short table with the one-line summary, root cause category, suspected location, layer, testing gap, severity/priority, confidence, next step and blast radius. The **detailed RCA stays on the report page** (the View triage link), along with the triage verdict and test strategy. It posts once per triage (double clicks are ignored); afterwards the button becomes **✓ In Jira**, linking to the comment. Nothing is posted automatically. If the classification could not be read, the button explains that instead of posting. Your Jira account needs permission to comment on the ticket.
- **RCA classification (test_07 only):** a 4th step, run by the Root Cause Investigator, turns the analysis into one data point per bug using a **fixed list of values**, so results can be counted later. The agent replies with JSON and the app checks it against the `RCAClassification` Pydantic model (case-insensitive; anything outside the lists is rejected). It is not passed to CrewAI as `output_pydantic`, because DeepSeek rejects the `response_format=json_schema` that would send:

  | Field | Allowed values |
  |---|---|
  | Root cause category | Code defect · Requirement gap · Design flaw · Configuration / Environment · Data issue · Third-party / Integration · Infrastructure / Deployment · Undetermined |
  | Contributing factors (several) | The categories above, plus Testing gap · Code review gap · Process / Communication gap |
  | Introduced in | Requirements · Design · Development · Deployment / Release · Operations · Unknown |
  | Layer | Frontend · Backend / API · Database · Infrastructure · Third-party · Unknown |
  | Testing gap / Should have been caught at | Yes or No / Unit · API / Integration · E2E / UI · Manual / Exploratory · Not applicable |
  | Also (free text) | One-line summary, sub-category, suspected location, next step, blast radius, component, severity, priority, confidence (High/Medium/Low), root cause confirmed (Yes/No) |

  The table shows the category as a coloured **Root cause** chip. Each result is saved to `results/rca_data.csv`, one row per bug (re-running a triage replaces that bug's row). Use **Download RCA data (CSV)** to get it for Excel or a dashboard. Close the file in Excel before triaging, or the row can't be saved. If the agent's JSON can't be read, the triage still finishes; that bug just gets no chip, CSV row or Jira summary.
- Jira is read once per search, using its newer `/rest/api/2/search/jql` endpoint (Atlassian retired the old `/search`). A triage reuses the bug text saved during the search instead of calling Jira again. Jira is written to only when you click **Post RCA to Jira**.
- Reports are kept in memory: restarting the server clears them and their links stop working (`results/rca_data.csv` is kept). One crew runs at a time, so each ticket takes a few minutes.

---

## Other files

| File | Purpose |
|---|---|
| [tools/login_tool.py](tools/login_tool.py) | `LoginTool` (`web_app_login`): Playwright browser login for test_03 |
| [tools/jira_tool.py](tools/jira_tool.py) | `JiraTicketTool` (`fetch_jira_ticket`): read-only Jira fetch, MCP then REST, for test04 |
| [tools/\_\_init\_\_.py](tools/__init__.py) | Makes `from tools import LoginTool, JiraTicketTool` work |
| [.env.example](.env.example) | Template for `.env`: copy it and fill in your own values |
| [requirements.txt](requirements.txt) | Python packages, with the versions this was built on |
| `setup.ps1`, `setup.bat`, `setup.txt` | Create the `.venv` and install the packages |
| [results/](results/README.md) | Generated output (not committed), including test_07's `rca_data.csv` |
| [screenshots/](screenshots/README.md) | Login screenshots from test_03 (not committed) |

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `401` / `Authentication Fails, Your api key ... is invalid` | The key is wrong, **or** an old `DEEPSEEK_API_KEY` / `GROQ_API_KEY` is set in your shell or Windows environment, which takes priority over `.env`. Run `Remove-Item Env:DEEPSEEK_API_KEY` and try again |
| Console stops after `Using an approximate input token count…` | It isn't stuck: it's waiting for the LLM. The warning is harmless |
| `JIRA_BASE_URL ... placeholder` / `Missing in .env` | Copy `.env.example` to `.env` and fill in the `JIRA_*` values |
| Jira 401/403/404 | Check `JIRA_EMAIL`, `JIRA_API_TOKEN`, the ticket ID and that your account can see the ticket |
| test_07 shows `Error in JQL Query: ...` | The text was sent to Jira as JQL and Jira rejected it. Fix the query, or enter plain IDs such as `KAN-31, KAN-35` |
| test_07 report link says *not ready (or the server was restarted)* | Reports live in memory. Run the triage again after a restart |
| `This response_format type is unavailable now` (DeepSeek) | A task uses `output_pydantic` / `output_json`, which DeepSeek doesn't support. test_07 no longer does: restart the server if it was started before that change |
| test_07 **Post RCA to Jira** says *no RCA summary* | The classification step's answer couldn't be read for that run. Run the triage again (↻) |
| Report says *Not saved to results/rca_data.csv: ... Permission denied* | The CSV is open in Excel. Close it, then re-run the triage |
| `OSError: [WinError 10048]` when starting test_05/test_07 | Port 8000 is in use (maybe the other script is still running). Stop it, or set `TRIAGE_UI_PORT` in `.env` |
| `Executable doesn't exist ... ms-playwright` | Run `.\.venv\Scripts\playwright install chromium` |
| `LOGIN ERROR: ... Timeout ... waiting for locator` | A `*_SELECTOR` in `.env` doesn't match the page. Inspect the field and check the screenshot |
| `LOGIN FAILED` but the credentials are right | `APP_SUCCESS_SELECTOR` is wrong or the app is slow: fix it, leave it empty, or raise `APP_TIMEOUT_MS` |
| `invalid JSON schema for tool` (Groq) | The tools must keep their optional `note` field. Groq rejects tools with no inputs |

**Never commit `.env`.** It is listed in `.gitignore`; share settings through `.env.example`.
