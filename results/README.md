# results/

Generated output is written here. The files are not committed (see `.gitignore`).

| File | Written by | Contents |
|---|---|---|
| `test_03_last_run.json` | `test_03_Reserch_Write_AIAgent.py` | Login result, research report and checklist |
| `test_04_last_run.json` | `test04_CrewAI_ConnectJIRAMCP.py` | Everything from the latest Jira run |
| `test_04_<TICKET>.json` | `test04_CrewAI_ConnectJIRAMCP.py` | One file per ticket (e.g. `test_04_KAN-1.json`); the UI lists these under *Previous runs* |
| `test_04_requirements.md` | test04 | Requirements extracted from the ticket |
| `test_04_test_plan.md` | test04 | 12-section test plan |
| `test_04_test_cases.md` | test04 | Test cases table and coverage summary |
| `test_04_playwright_scripts.md` | test04 | Playwright agent output: setup notes, script, not-automated list |
| `test_04_playwright_tests.py` | test04 | The Playwright (pytest) script on its own |
| `rca_data.csv` | `test_07_BugTriageAgent_RCAInvestigator_UI_JQL.py` | One row per triaged bug: root cause category, contributing factors, layer, testing gap, severity, priority, summary, next step... Re-running a triage replaces that bug's row. Also downloadable from the UI |
