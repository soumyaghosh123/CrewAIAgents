# CrewAI QA Agents

A set of [CrewAI](https://docs.crewai.com/) exercises for QA work. Each Python script builds a *crew*: one or more AI agents that run tasks one after another, each passing its result to the next. They range from a single test-case-writing agent to a 4-agent pipeline that turns a Jira ticket into a full test suite.

| Script | Agents | LLM | Input | Output |
|---|---|---|---|---|
| [test_01_analyst_Agent.py](test_01_analyst_Agent.py) | 1 | Groq | Fixed feature text | 5–10 test cases (console) |
| [test_03_Reserch_Write_AIAgent.py](test_03_Reserch_Write_AIAgent.py) | 3 | Groq | Your app's login page | Login result, bug research, prevention checklist |
| [app_test_03_ui.py](app_test_03_ui.py) | – | – | UI for test_03 | Same, in the browser |
| [test04_CrewAI_ConnectJIRAMCP.py](test04_CrewAI_ConnectJIRAMCP.py) | 4 | DeepSeek | A Jira ticket | Requirements, test plan, test cases, Playwright scripts |
| [app_test_04_ui.py](app_test_04_ui.py) | – | – | UI for test04: type any ticket ID | Same, in the browser |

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
| `DEEPSEEK_*` | test04, app_test_04_ui | https://platform.deepseek.com/api_keys |
| `JIRA_*` | test04, app_test_04_ui | API token: https://id.atlassian.com/manage-profile/security/api-tokens |
| `GROQ_*` | test_01, test_03 | Free key: https://console.groq.com/keys |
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

## Other files

| File | Purpose |
|---|---|
| [tools/login_tool.py](tools/login_tool.py) | `LoginTool` (`web_app_login`): Playwright browser login for test_03 |
| [tools/jira_tool.py](tools/jira_tool.py) | `JiraTicketTool` (`fetch_jira_ticket`): read-only Jira fetch, MCP then REST, for test04 |
| [tools/\_\_init\_\_.py](tools/__init__.py) | Makes `from tools import LoginTool, JiraTicketTool` work |
| [.env.example](.env.example) | Template for `.env`: copy it and fill in your own values |
| [requirements.txt](requirements.txt) | Python packages, with the versions this was built on |
| `setup.ps1`, `setup.bat`, `setup.txt` | Create the `.venv` and install the packages |
| [results/](results/README.md) | Generated output (not committed) |
| [screenshots/](screenshots/README.md) | Login screenshots from test_03 (not committed) |

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `401` / `Authentication Fails, Your api key ... is invalid` | The key is wrong, **or** an old `DEEPSEEK_API_KEY` / `GROQ_API_KEY` is set in your shell or Windows environment, which takes priority over `.env`. Run `Remove-Item Env:DEEPSEEK_API_KEY` and try again |
| Console stops after `Using an approximate input token count…` | It isn't stuck: it's waiting for the LLM. The warning is harmless |
| `JIRA_BASE_URL ... placeholder` / `Missing in .env` | Copy `.env.example` to `.env` and fill in the `JIRA_*` values |
| Jira 401/403/404 | Check `JIRA_EMAIL`, `JIRA_API_TOKEN`, the ticket ID and that your account can see the ticket |
| `Executable doesn't exist ... ms-playwright` | Run `.\.venv\Scripts\playwright install chromium` |
| `LOGIN ERROR: ... Timeout ... waiting for locator` | A `*_SELECTOR` in `.env` doesn't match the page. Inspect the field and check the screenshot |
| `LOGIN FAILED` but the credentials are right | `APP_SUCCESS_SELECTOR` is wrong or the app is slow: fix it, leave it empty, or raise `APP_TIMEOUT_MS` |
| `invalid JSON schema for tool` (Groq) | The tools must keep their optional `note` field. Groq rejects tools with no inputs |

**Never commit `.env`.** It is listed in `.gitignore`; share settings through `.env.example`.
