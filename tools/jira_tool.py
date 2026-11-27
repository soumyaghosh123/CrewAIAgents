"""Read-only Jira tool for CrewAI agents: MCP first, REST API as fallback.

All Jira settings come from .env. The agent supplies no URL, key or
credentials, so the API token is never sent to the LLM.
"""
import asyncio
import base64
import json
import os
import re
import threading
from datetime import timedelta

import requests
from crewai.tools import BaseTool
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from pydantic import BaseModel, Field

DEFAULT_MCP_URL = "https://mcp.atlassian.com/v1/mcp"
TIMEOUT = 30  # seconds
TICKET_LIMIT = 12000  # characters of ticket text sent to the LLM

# Raw facts from the most recent fetch (no token), for the script to check and save.
LAST_RESULT: dict = {}


class JiraInput(BaseModel):
    """Groq rejects tools with no parameters, so this one is optional and ignored."""
    note: str = Field(default="", description="Optional note. Leave empty.")


def load_config():
    """Read and validate the Jira settings from .env."""
    names = ("JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN", "JIRA_ISSUE_KEY")
    cfg = {n: (os.getenv(n) or "").strip() for n in names}
    missing = [n for n, v in cfg.items() if not v]
    if missing:
        raise ValueError("Missing in .env: " + ", ".join(missing))
    if "your-domain" in cfg["JIRA_BASE_URL"]:
        raise ValueError("JIRA_BASE_URL in .env is still a placeholder")
    if not cfg["JIRA_BASE_URL"].startswith("https://"):
        raise ValueError("JIRA_BASE_URL must start with https://")
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*-\d+", cfg["JIRA_ISSUE_KEY"]):
        raise ValueError("JIRA_ISSUE_KEY must look like KAN-3")
    cfg["JIRA_BASE_URL"] = cfg["JIRA_BASE_URL"].rstrip("/")
    cfg["JIRA_MCP_URL"] = (os.getenv("JIRA_MCP_URL") or DEFAULT_MCP_URL).strip()
    return cfg


def _error_text(exc, cfg):
    while isinstance(exc, BaseExceptionGroup):  # the MCP client wraps its errors
        exc = exc.exceptions[0]
    text = f"{type(exc).__name__}: {exc}"
    return text.replace(cfg["JIRA_API_TOKEN"], "********")


def _cloud_id(cfg):
    resp = requests.get(f"{cfg['JIRA_BASE_URL']}/_edge/tenant_info", timeout=TIMEOUT)
    resp.raise_for_status()
    return resp.json()["cloudId"]


async def _mcp_call(cfg, cloud_id):
    # 1. Connect to the MCP server, signing in with the Jira email + API token.
    login = f"{cfg['JIRA_EMAIL']}:{cfg['JIRA_API_TOKEN']}".encode()
    headers = {"Authorization": "Basic " + base64.b64encode(login).decode()}
    async with streamablehttp_client(cfg["JIRA_MCP_URL"], headers=headers, timeout=TIMEOUT) as streams:
        async with ClientSession(
            streams[0], streams[1], read_timeout_seconds=timedelta(seconds=TIMEOUT)
        ) as session:
            # 2. Open the session and ask which tools the server offers.
            await session.initialize()
            tools = {t.name: t for t in (await session.list_tools()).tools}
            if "getJiraIssue" not in tools:
                raise RuntimeError("The MCP server does not offer getJiraIssue with this sign-in (check "
                                   "JIRA_EMAIL / JIRA_API_TOKEN). Offered: " + ", ".join(sorted(tools)[:10]))
            # 3. Call getJiraIssue, with only the optional arguments it supports.
            args = {"cloudId": cloud_id, "issueIdOrKey": cfg["JIRA_ISSUE_KEY"]}
            supported = tools["getJiraIssue"].inputSchema.get("properties", {})
            for name, value in {"responseContentFormat": "markdown", "view": "evidence"}.items():
                if name in supported:
                    args[name] = value
            result = await session.call_tool("getJiraIssue", args)

    # 4. Check that the answer really is the ticket.
    text = "\n".join(c.text for c in result.content if c.type == "text")
    if result.isError:
        raise RuntimeError(f"MCP tool error: {text[:300]}")
    if cfg["JIRA_ISSUE_KEY"].upper() not in text.upper() or "summary" not in text:
        raise RuntimeError("The MCP response did not contain the ticket")
    return text


def fetch_via_mcp(cfg):
    cloud_id = _cloud_id(cfg)
    result = {}

    def worker():  # own thread: asyncio.run fails if CrewAI already runs a loop
        try:
            result["value"] = asyncio.run(
                asyncio.wait_for(_mcp_call(cfg, cloud_id), timeout=TIMEOUT * 2))
        except Exception as exc:
            result["error"] = exc

    t = threading.Thread(target=worker)
    t.start()
    t.join()
    if "value" not in result:
        raise result.get("error") or RuntimeError("MCP call was cancelled")
    return result["value"]


def fetch_via_api(cfg):
    # API v2 returns the description as plain text (v3 returns nested JSON).
    resp = requests.get(
        f"{cfg['JIRA_BASE_URL']}/rest/api/2/issue/{cfg['JIRA_ISSUE_KEY']}",
        params={"fields": "*all"},
        auth=(cfg["JIRA_EMAIL"], cfg["JIRA_API_TOKEN"]),
        headers={"Accept": "application/json"},
        timeout=TIMEOUT,
    )
    if resp.status_code in (401, 403, 404):
        raise RuntimeError(f"Jira API returned HTTP {resp.status_code}. Check JIRA_EMAIL, "
                           "JIRA_API_TOKEN, JIRA_ISSUE_KEY and your access to the ticket.")
    resp.raise_for_status()
    issue = resp.json()
    f = issue["fields"]

    def name(field):
        return (f.get(field) or {}).get("name")

    ticket = {
        "key": issue["key"],
        "summary": f.get("summary"),
        "type": name("issuetype"),
        "status": name("status"),
        "priority": name("priority"),
        "labels": f.get("labels"),
        "components": [c["name"] for c in f.get("components") or []],
        "parent": (f.get("parent") or {}).get("key"),
        "description": f.get("description"),
        # Custom text fields, e.g. a separate "Acceptance Criteria" field
        "custom_text_fields": {k: v for k, v in f.items()
                               if k.startswith("customfield_") and isinstance(v, str) and " " in v},
        "subtasks": [{"key": s["key"], "summary": s["fields"]["summary"]} for s in f.get("subtasks") or []],
        "comments": [{"author": (c.get("author") or {}).get("displayName"), "body": c.get("body")}
                     for c in (f.get("comment") or {}).get("comments", [])],
        "attachments": [a["filename"] for a in f.get("attachment") or []],
    }
    return json.dumps(ticket, indent=2, ensure_ascii=False)


def fetch_ticket():
    """Fetch the ticket via MCP; if that fails for any reason, use the REST API."""
    LAST_RESULT.clear()
    try:
        cfg = load_config()
    except ValueError as exc:
        LAST_RESULT.update(status="ERROR", error=str(exc))
        return f"JIRA ERROR: {exc}"

    key = cfg["JIRA_ISSUE_KEY"]
    LAST_RESULT.update(key=key, url=f"{cfg['JIRA_BASE_URL']}/browse/{key}")
    errors = {}
    for source, fetch in (("MCP", fetch_via_mcp), ("REST API", fetch_via_api)):
        try:
            text = fetch(cfg)
        except Exception as exc:
            errors[source] = _error_text(exc, cfg)
            print(f"[jira] {source} failed: {errors[source]}")
            continue
        print(f"[jira] {key} fetched via {source}")
        LAST_RESULT.update(status="FETCHED", source=source, errors=errors, ticket=text)
        if len(text) > TICKET_LIMIT:
            LAST_RESULT["truncated"] = True
            text = text[:TICKET_LIMIT] + "\n[TRUNCATED: ticket is longer than the limit]"
        return f"Source: {source}\nURL: {LAST_RESULT['url']}\n\n{text}"

    LAST_RESULT.update(status="ERROR", errors=errors,
                       error="; ".join(f"{s}: {e}" for s, e in errors.items()))
    return f"JIRA ERROR: {LAST_RESULT['error']}"


class JiraTicketTool(BaseTool):
    name: str = "fetch_jira_ticket"
    description: str = (
        "Fetches the Jira ticket configured by the user, through MCP with the "
        "REST API as fallback. Needs no input. Returns the ticket's details."
    )
    args_schema: type[BaseModel] = JiraInput
    result_as_answer: bool = True  # pass the ticket on word for word, not as an LLM summary

    def _run(self, note: str = "") -> str:
        return fetch_ticket()
