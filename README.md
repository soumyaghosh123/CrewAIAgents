# Test 03: Login, Research and Write AI Agent (CrewAI)

Script: `test_03_Reserch_Write_AIAgent.py`

## What it does

The script runs a crew of three AI agents, one after the other. The first agent drives a real browser.

| # | Agent | What it does | Output |
|---|-------|--------------|--------|
| 1 | **QA Login Tester** | Opens the login page in Chrome, enters the username and password, clicks Login and checks whether the login worked | Login result (success or failure), final URL, page title, screenshot path, visible page text |
| 2 | **QA Research Analyst** | Takes the login result and lists the top 5 bug categories for this kind of app and login flow | Ranked list: name, frequency, example, impact |
| 3 | **QA Documentation Writer** | Turns the research into a checklist developers can use | "Bug Prevention Checklist" with 5 to 10 items, printed to the console |

```
.env ──► LoginTool (Playwright) ──► Login Tester ──► Research Analyst ──► Doc Writer ──► Checklist
                │
                └──► screenshots/login_YYYYMMDD_HHMMSS.png
```

### How the password is protected
- The agent only asks the `web_app_login` tool to log in. It never passes a URL or credentials.
- The tool reads `APP_URL`, `APP_USERNAME` and `APP_PASSWORD` from `.env` itself.
- The password is never sent to the LLM.
- If the password appears in the tool's output, it is replaced with `********`.

## Prerequisites

| Requirement | Notes |
|---|---|
| Windows, Python 3.10+ | This project uses the `.venv` folder in this directory |
| Python packages | `crewai`, `python-dotenv`, `playwright` (installed in `.venv`) |
| Chromium for Playwright | One-time download, see Setup step 2 |
| Groq API key | Free at https://console.groq.com/keys |
| A login page to test | A normal username/password form (see Limitations) |

## Setup

1. **Install the packages** (if `.venv` is new):
   ```powershell
   .\.venv\Scripts\pip install crewai python-dotenv playwright
   ```
2. **Download the browser** (one time per machine):
   ```powershell
   .\.venv\Scripts\playwright install chromium
   ```
3. **Fill in `.env`** in this folder:
   ```ini
   # LLM (Groq, OpenAI-compatible)
   GROQ_API_KEY=your-groq-api-key
   GROQ_BASE_URL=https://api.groq.com/openai/v1
   GROQ_MODEL=llama-3.3-70b-versatile      # bare model name, no "groq/" prefix

   # Web app login
   APP_URL=https://the-internet.herokuapp.com/login
   APP_USERNAME=tomsmith
   APP_PASSWORD=SuperSecretPassword!

   # Locators for the login form
   APP_USERNAME_SELECTOR=#username
   APP_PASSWORD_SELECTOR=#password
   APP_LOGIN_BUTTON_SELECTOR=button[type=submit]
   APP_SUCCESS_SELECTOR=#flash.success     # optional

   # Browser options
   HEADLESS=false                          # false = watch the browser
   APP_TIMEOUT_MS=15000
   ```
   The values above use a public practice site, so you can try the script before pointing it at your own app.

### Configuration reference

| Key | Required | Meaning |
|---|---|---|
| `APP_URL` | Yes | The login page to open |
| `APP_USERNAME` / `APP_PASSWORD` | Yes | The login credentials |
| `APP_USERNAME_SELECTOR` | No (default `#username`) | CSS locator for the username box |
| `APP_PASSWORD_SELECTOR` | No (default `#password`) | CSS locator for the password box |
| `APP_LOGIN_BUTTON_SELECTOR` | No (default `button[type=submit]`) | CSS locator for the Login button |
| `APP_SUCCESS_SELECTOR` | No | An element that only appears after a successful login. If empty, login counts as successful when the URL changes and the password box is gone |
| `HEADLESS` | No (default `false`) | `true` runs the browser hidden |
| `APP_TIMEOUT_MS` | No (default `15000`) | How long to wait for page elements, in milliseconds |

**Using your own app:** open its login page, right-click each field and choose **Inspect**. Use `#id` if the field has an `id`, or `[name=fieldname]` if it has a `name`.

## Run

```powershell
.\.venv\Scripts\python.exe test_03_Reserch_Write_AIAgent.py
```

If `HEADLESS=false`, a Chrome window opens, fills in the form and closes. Each agent's work is printed to the console (`verbose=True`), and the final checklist is printed last.

### Run from the UI (optional)

```powershell
.\.venv\Scripts\streamlit.exe run app_test_03_ui.py
```

This opens http://localhost:8501 in your browser:
- **Sidebar:** the settings from `.env` (password hidden), a *Show the browser window* switch and a **▶ Run crew** button.
- **Pipeline:** the 3 agents, with live status (⏳ Waiting, 🔄 Running, ✅ Done). Each card says whether its result is real (the browser login) or comes from the LLM.
- **Tabs:** Login result (pass/fail, URLs, screenshot), Research report, Prevention checklist (with a download button) and the raw JSON.

The last run is saved to `results/test_03_last_run.json`, so the UI shows it again when you reopen it. The UI needs `streamlit` (`uv pip install --python .\.venv\Scripts\python.exe streamlit`).

## Files

| File | Purpose |
|---|---|
| `test_03_Reserch_Write_AIAgent.py` | Defines the 3 agents and their tasks, and runs the crew |
| `tools/login_tool.py` | `LoginTool`: the Playwright browser login used by the Login Tester |
| `tools/__init__.py` | Makes `from tools import LoginTool` work |
| `.env` | API keys, URL, credentials and locators. **Keep it private** |
| `app_test_03_ui.py` | Streamlit UI: runs the crew and shows each agent's result |
| `results/test_03_last_run.json` | Results of the most recent run (no password). Read by the UI |
| `screenshots/` | Created automatically. One screenshot per run, after login or on error |

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Executable doesn't exist ... ms-playwright` | Run `.\.venv\Scripts\playwright install chromium` |
| `LOGIN ERROR: ... Timeout ... waiting for locator` | A selector in `.env` doesn't match the page. Inspect the field and update the `*_SELECTOR` value. Check the screenshot |
| `LOGIN FAILED` but the credentials are right | `APP_SUCCESS_SELECTOR` is wrong, or the app is slow. Fix the selector, leave it empty, or raise `APP_TIMEOUT_MS` |
| `APP_URL is missing in .env` | Add the key, and run the script from this folder |
| `invalid JSON schema for tool` (Groq) | The tool must keep its optional `note` field. Groq rejects tools with no inputs |
| `401` / authentication error from the LLM | Check `GROQ_API_KEY` |

## Limitations

- It can't get past a CAPTCHA, MFA/OTP or an SSO redirect (Google, Microsoft, Okta).
- It logs in once per run. The browser closes after login, so later agents can't click around the app.
- The bug categories and frequencies are the LLM's estimates, not measured data.
- Never commit `.env`. Add it to `.gitignore` if this folder becomes a git repo.
