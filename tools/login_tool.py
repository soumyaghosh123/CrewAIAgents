"""Browser login tool for CrewAI agents.

The URL, username, password and field locators are read from .env inside
this tool. The agent only asks the tool to "log in", so the password is never
sent to the LLM and never appears in prompts or verbose logs.
"""
import os
import threading
from datetime import datetime
from pathlib import Path

from crewai.tools import BaseTool
from pydantic import BaseModel, Field
from playwright.sync_api import sync_playwright, TimeoutError as PlaywrightTimeout

SCREENSHOT_DIR = Path(__file__).resolve().parent.parent / "screenshots"
PAGE_TEXT_LIMIT = 1500  # characters of page text returned to the agent

# Raw facts from the most recent login (no password), for the UI to display.
LAST_RESULT: dict = {}


class LoginInput(BaseModel):
    """URL and credentials come from .env, never from the agent.

    Groq rejects tools with an empty parameter list, so the tool takes one
    optional free-text field that is ignored by the login itself.
    """
    note: str = Field(default="", description="Optional note on why you are logging in. Leave empty.")


def _env(name, default=None, required=False):
    value = os.getenv(name, default)
    if isinstance(value, str):
        value = value.strip()
    if required and not value:
        raise ValueError(f"{name} is missing in .env")
    return value


def _mask(text, secret):
    return text.replace(secret, "********") if secret else text


def _run_login():
    url = _env("APP_URL", required=True)
    username = _env("APP_USERNAME", required=True)
    password = _env("APP_PASSWORD", required=True)
    user_sel = _env("APP_USERNAME_SELECTOR", "#username")
    pass_sel = _env("APP_PASSWORD_SELECTOR", "#password")
    button_sel = _env("APP_LOGIN_BUTTON_SELECTOR", "button[type=submit]")
    success_sel = _env("APP_SUCCESS_SELECTOR", "")
    headless = _env("HEADLESS", "false").lower() == "true"
    timeout_ms = int(_env("APP_TIMEOUT_MS", "15000"))

    LAST_RESULT.clear()
    SCREENSHOT_DIR.mkdir(exist_ok=True)
    shot = SCREENSHOT_DIR / f"login_{datetime.now():%Y%m%d_%H%M%S}.png"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless, slow_mo=0 if headless else 300)
        page = browser.new_page()
        page.set_default_timeout(timeout_ms)
        try:
            page.goto(url, wait_until="domcontentloaded")
            start_url = page.url
            page.fill(user_sel, username)
            page.fill(pass_sel, password)
            page.click(button_sel)

            if success_sel:
                try:
                    page.wait_for_selector(success_sel, state="visible")
                    success = True
                except PlaywrightTimeout:
                    success = False
            else:
                # No success marker given: treat "left the login page" as success.
                try:
                    page.wait_for_load_state("networkidle", timeout=timeout_ms)
                except PlaywrightTimeout:
                    pass
                still_on_form = page.locator(pass_sel).is_visible()
                success = page.url != start_url and not still_on_form

            page.screenshot(path=str(shot), full_page=True)
            body_text = page.inner_text("body")[:PAGE_TEXT_LIMIT]
            LAST_RESULT.update(status="SUCCEEDED" if success else "FAILED",
                               start_url=start_url, final_url=page.url,
                               title=page.title(), screenshot=str(shot))
            report = (
                f"LOGIN {'SUCCEEDED' if success else 'FAILED'}\n"
                f"Start URL: {start_url}\n"
                f"Final URL: {page.url}\n"
                f"Page title: {page.title()}\n"
                f"Screenshot: {shot}\n"
                f"Visible page text (first {PAGE_TEXT_LIMIT} chars):\n{body_text}"
            )
        except Exception as exc:  # report the problem to the agent instead of crashing the crew
            try:
                page.screenshot(path=str(shot), full_page=True)
            except Exception:
                pass
            LAST_RESULT.update(status="ERROR", start_url=url, final_url=page.url,
                               title="", screenshot=str(shot) if shot.exists() else "",
                               error=_mask(f"{type(exc).__name__}: {exc}", password))
            report = (
                f"LOGIN ERROR: {type(exc).__name__}: {exc}\n"
                f"Current URL: {page.url}\n"
                f"Screenshot: {shot}\n"
                "Check APP_URL and the *_SELECTOR values in .env."
            )
        finally:
            browser.close()

    return _mask(report, password)


class LoginTool(BaseTool):
    name: str = "web_app_login"
    description: str = (
        "Opens the web application's login page in a real browser and logs in "
        "with the credentials configured by the user. Needs no input. Returns "
        "whether the login succeeded, the final URL, the page title, a "
        "screenshot path, and the visible text of the page after login."
    )
    args_schema: type[BaseModel] = LoginInput

    def _run(self, note: str = "") -> str:
        # Playwright's sync API refuses to run inside an asyncio loop, so run
        # it in its own thread in case CrewAI calls the tool from one.
        result = {}

        def worker():
            try:
                result["value"] = _run_login()
            except Exception as exc:
                result["value"] = f"LOGIN ERROR: {exc}"

        t = threading.Thread(target=worker)
        t.start()
        t.join()
        return result["value"]
