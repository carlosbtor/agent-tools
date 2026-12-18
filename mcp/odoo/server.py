# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp>=1.2,<2", "httpx", "python-dotenv"]
# ///
"""Odoo MCP server: timesheets and read-only search, for any MCP client over stdio.

Auth: login + password via /web/session/authenticate (session cookie).
Rotation: the session is re-created automatically
  - when Odoo reports it expired / invalid, and
  - proactively every ODOO_SESSION_TTL seconds (default 3600).
Fallback: if ODOO_PASSWORD is not set, uses ODOO_API_KEY over the JSON-2 API (Odoo 19+).

Config: ODOO_URL, ODOO_DB, ODOO_USER, ODOO_PASSWORD [, ODOO_API_KEY, ODOO_SESSION_TTL]
Environment variables (e.g. set by the MCP client) win. Missing ones are read from the first
.env file found: $ODOO_ENV_FILE, then .env next to this script, then ~/.config/odoo-mcp/.env
(the place for package-manager installs such as APM, whose folder is replaced on update),
then $HERMES_HOME/.env (default ~/.hermes/.env, the legacy location, kept so existing installs
keep working).
"""
from __future__ import annotations

import functools
import html
import os
import re
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from dotenv import load_dotenv
from mcp.server.fastmcp import FastMCP



def _find_env_file() -> Path | None:
    if os.environ.get("ODOO_ENV_FILE"):
        path = Path(os.environ["ODOO_ENV_FILE"]).expanduser()
        if not path.is_file():
            raise SystemExit(f"ODOO_ENV_FILE points to a missing file: {path}")
        return path
    for path in (Path(__file__).resolve().with_name(".env"),
                 Path.home() / ".config" / "odoo-mcp" / ".env",
                 Path(os.environ.get("HERMES_HOME", Path.home() / ".hermes")) / ".env"):  # legacy
        if path.is_file():
            return path
    return None


ENV_FILE = _find_env_file()
if ENV_FILE:
    load_dotenv(ENV_FILE)  # never overrides variables already set in the environment
CONFIG_HINT = f"the MCP client's env settings or {ENV_FILE}" if ENV_FILE else \
    "the MCP client's env settings or a .env file (see README)"


def _required(name: str) -> str:
    value = os.environ.get(name, "")
    if not value:
        raise SystemExit(f"{name} is not set: add it to {CONFIG_HINT}")
    return value


URL = _required("ODOO_URL").rstrip("/")
DB = _required("ODOO_DB")
USER = os.environ.get("ODOO_USER", "")
PASSWORD = os.environ.get("ODOO_PASSWORD", "")
API_KEY = os.environ.get("ODOO_API_KEY", "")
SESSION_TTL = int(os.environ.get("ODOO_SESSION_TTL", "3600"))

EXPIRED_ERRORS = {"odoo.http.SessionExpiredException", "werkzeug.exceptions.Unauthorized"}
SEARCH_READ_MAX = 200       # cap for the generic search_read tool
TIMESHEET_MAX_LINES = 1000  # my_timesheets refuses larger ranges instead of truncating
CLOSED_TASK_STATES = ["1_done", "1_canceled"]  # project.task.state (Odoo 17+)


def log(msg: str) -> None:  # stderr only: stdout is the MCP channel
    print(f"[odoo-mcp] {msg}", file=sys.stderr, flush=True)


class OdooError(Exception):
    pass


def _snippet(r: httpx.Response) -> str:
    return r.text[:300].strip()


def _json(r: httpx.Response):
    """Decode a JSON body, turning HTML pages and other junk into a readable OdooError."""
    try:
        return r.json()
    except ValueError:
        raise OdooError(f"HTTP {r.status_code} from {r.request.url.path}: "
                        f"expected JSON, got: {_snippet(r)!r}") from None


def _rpc_body(r: httpx.Response) -> dict:
    body = _json(r)
    if not isinstance(body, dict):
        raise OdooError(f"HTTP {r.status_code} from {r.request.url.path}: "
                        f"unexpected JSON-RPC response: {_snippet(r)!r}")
    return body


class OdooClient:
    def __init__(self) -> None:
        self.mode = "password" if PASSWORD else "apikey"
        if self.mode == "password" and not USER:
            raise SystemExit(f"ODOO_PASSWORD is set but ODOO_USER is missing: add it to {CONFIG_HINT}")
        if self.mode == "apikey" and not API_KEY:
            raise SystemExit(f"Set ODOO_USER + ODOO_PASSWORD, or ODOO_API_KEY, in {CONFIG_HINT}")
        self.http = httpx.Client(timeout=30)
        # Password mode shares one cookie jar, so every request and every re-login runs under
        # this lock: a rotation can never clear the cookie under a request that is in flight.
        self.lock = threading.RLock()
        self.uid: int | None = None
        self.logged_at = 0.0
        log(f"auth mode: {self.mode}, config file: {ENV_FILE or 'none (environment only)'}")

    # ---- session (user/password) -------------------------------------
    def _login(self) -> None:
        self.http.cookies.clear()
        r = self.http.post(f"{URL}/web/session/authenticate", json={
            "jsonrpc": "2.0", "method": "call",
            "params": {"db": DB, "login": USER, "password": PASSWORD}})
        if r.status_code >= 400:
            raise OdooError(f"Login failed: HTTP {r.status_code}: {_snippet(r)!r}")
        body = _rpc_body(r)
        if "error" in body:
            raise OdooError(f"Login failed: {body['error'].get('data', {}).get('message', body['error'])}")
        res = body.get("result") or {}
        if not res.get("uid"):
            raise OdooError("Login failed: no uid returned (wrong credentials or 2FA enabled?)")
        self.uid = res["uid"]
        self.logged_at = time.time()
        log(f"session created for uid {self.uid}")

    def _ensure_session(self, force: bool = False) -> None:
        with self.lock:
            if force or self.uid is None or time.time() - self.logged_at > SESSION_TTL:
                self._login()

    def _call_kw_session(self, model: str, method: str, args: list, kwargs: dict):
        r = self.http.post(f"{URL}/web/dataset/call_kw/{model}/{method}", json={
            "jsonrpc": "2.0", "method": "call",
            "params": {"model": model, "method": method, "args": args, "kwargs": kwargs}})
        if r.status_code == 401:
            return "EXPIRED"
        if r.status_code == 403:
            raise OdooError(f"Access denied (HTTP 403) on {model}.{method}: {_snippet(r)!r}")
        if r.status_code >= 400:
            raise OdooError(f"HTTP {r.status_code} on {model}.{method}: {_snippet(r)!r}")
        body = _rpc_body(r)
        if "error" in body:
            err = body["error"]
            if err.get("code") == 100 or err.get("data", {}).get("name") in EXPIRED_ERRORS:
                return "EXPIRED"
            raise OdooError(err.get("data", {}).get("message") or str(err))
        return body["result"]

    # ---- API key (JSON-2) fallback -----------------------------------
    def _call_json2(self, model: str, method: str, params: dict):
        r = self.http.post(f"{URL}/json/2/{model}/{method}", json=params, headers={
            "Authorization": f"bearer {API_KEY}", "X-Odoo-Database": DB})
        if r.status_code >= 400:
            try:
                body = r.json()
            except ValueError:
                body = None
            msg = body.get("message") if isinstance(body, dict) else None
            raise OdooError(f"HTTP {r.status_code} on {model}.{method}: {msg or _snippet(r)!r}")
        return _json(r)

    # ---- public ---------------------------------------------------------
    def call(self, model: str, method: str, args: list | None = None, kwargs: dict | None = None,
             json2_params: dict | None = None):
        args, kwargs = args or [], kwargs or {}
        if self.mode == "apikey":
            return self._call_json2(model, method, json2_params if json2_params is not None else kwargs)
        with self.lock:
            self._ensure_session()
            res = self._call_kw_session(model, method, args, kwargs)
            if res == "EXPIRED":  # rotate and retry once
                log("session expired -> rotating")
                self._ensure_session(force=True)
                res = self._call_kw_session(model, method, args, kwargs)
                if res == "EXPIRED":
                    raise OdooError("Session rejected right after re-login")
            return res

    def my_uid(self) -> int:
        if self.mode == "password":
            with self.lock:
                self._ensure_session()
                return self.uid  # type: ignore[return-value]
        return self.call("res.users", "context_get")["uid"]

    def _employee_ids(self, domain: list, limit: int | None, context: dict) -> list[int]:
        kw = {"context": context}
        if limit:
            kw["limit"] = limit
        return self.call("hr.employee", "search", [domain], kw,
                         json2_params={"domain": domain, **kw})

    def my_employee_ids(self) -> list[int]:
        """All employees linked to me, in every company I belong to."""
        uid = self.my_uid()
        ids = self._employee_ids([["user_id", "=", uid]], None, all_companies_ctx())
        if not ids:
            raise OdooError(f"No employee linked to user {uid}")
        return ids

    def my_employee_id(self, company_id: int) -> int:
        """My employee in `company_id`. Users in several companies have one employee per company."""
        uid = self.my_uid()
        ids = self._employee_ids([["user_id", "=", uid], ["company_id", "=", company_id]], 2,
                                 company_ctx(company_id))
        if not ids:
            raise OdooError(f"No employee linked to user {uid} in company {company_id}")
        if len(ids) > 1:
            raise OdooError(f"Several employees linked to user {uid} in company {company_id}: {ids}")
        return ids[0]


odoo = OdooClient()
mcp = FastMCP("odoo")


def _search_read(model, domain, fields, limit, order="", context=None):
    kw = {"domain": domain, "fields": fields, "limit": limit}
    if order:
        kw["order"] = order
    if context:
        kw["context"] = context
    return odoo.call(model, "search_read", [], kw, json2_params=kw)


def _search_count(model, domain, context=None) -> int:
    kw = {"domain": domain}
    if context:
        kw["context"] = context
    return odoo.call(model, "search_count", [], kw, json2_params=kw)


@functools.cache
def _my_companies() -> tuple[int, tuple[int, ...]]:
    """(default company, all companies) of the connected user."""
    u = _search_read("res.users", [["id", "=", odoo.my_uid()]], ["company_id", "company_ids"], 1)[0]
    return u["company_id"][0], tuple(u["company_ids"])


def all_companies_ctx() -> dict:
    default, allowed = _my_companies()
    return {"allowed_company_ids": [default] + [c for c in allowed if c != default]}


def company_ctx(company_id: int) -> dict:
    """Context that makes `company_id` the current company, keeping the others visible."""
    _, allowed = _my_companies()
    return {"allowed_company_ids": [company_id] + [c for c in allowed if c != company_id]}


@functools.cache
def _task_has_state() -> bool:
    kw = {"allfields": ["state"], "attributes": ["type"]}
    return "state" in odoo.call("project.task", "fields_get", [], kw, json2_params=kw)


def _open_task_domain() -> list:
    if _task_has_state():  # Odoo 17+: closed tasks are marked by state, not by stage
        return [["state", "not in", CLOSED_TASK_STATES]]
    return [["stage_id.fold", "=", False]]


@mcp.tool()
def whoami() -> dict:
    """Return the connected Odoo user, company and auth mode."""
    uid = odoo.my_uid()
    u = _search_read("res.users", [["id", "=", uid]], ["name", "login", "company_id"], 1)[0]
    return {"auth_mode": odoo.mode, "uid": uid, "name": u["name"], "login": u["login"],
            "company": u["company_id"][1] if u["company_id"] else None}


@mcp.tool()
def search_read(model: str, domain: list | None = None, fields: list | None = None,
                limit: int = 20, order: str = "") -> list:
    """Generic read-only search on any Odoo model.
    Always pass `fields`: without it only `display_name` is returned. `limit` is capped at 200.
    Example: model='project.project', domain=[['name','ilike','PIM']], fields=['name']."""
    limit = max(1, min(limit, SEARCH_READ_MAX))
    return _search_read(model, domain or [], fields or ["display_name"], limit, order)


@mcp.tool()
def find_projects(name: str, limit: int = 20) -> list:
    """Find timesheet-enabled projects whose name contains `name`."""
    return _search_read("project.project", [["name", "ilike", name], ["allow_timesheets", "=", True]],
                        ["name", "partner_id"], limit, "name")


@mcp.tool()
def find_tasks(project_id: int, name: str = "", limit: int = 30) -> list:
    """List open tasks (not done or cancelled) of a project, optionally filtered by name."""
    dom = [["project_id", "=", project_id], *_open_task_domain()]
    if name:
        dom.append(["name", "ilike", name])
    fields = ["name", "stage_id"] + (["state"] if _task_has_state() else [])
    return _search_read("project.task", dom, fields, limit, "id desc")


@mcp.tool()
def my_timesheets(date_from: str, date_to: str) -> list:
    """List my timesheet lines between two dates (YYYY-MM-DD, inclusive), in every company.
    Fails, rather than returning a partial list, if the range has more than 1000 lines."""
    ctx = all_companies_ctx()
    dom = [["employee_id", "in", odoo.my_employee_ids()], ["date", ">=", date_from],
           ["date", "<=", date_to], ["project_id", "!=", False]]
    count = _search_count("account.analytic.line", dom, ctx)
    if count > TIMESHEET_MAX_LINES:
        raise OdooError(f"{count} timesheet lines between {date_from} and {date_to} "
                        f"(max {TIMESHEET_MAX_LINES}): ask for a shorter date range")
    return _search_read("account.analytic.line", dom,
                        ["date", "name", "project_id", "task_id", "unit_amount"],
                        TIMESHEET_MAX_LINES, "date, id", ctx)


def _project_company(project_id: int) -> int:
    """Company of a project (the user's default company for projects shared across companies)."""
    projects = _search_read("project.project", [["id", "=", project_id]], ["company_id"], 1,
                            context=all_companies_ctx())
    if not projects:
        raise OdooError(f"Project {project_id} not found")
    return projects[0]["company_id"][0] if projects[0]["company_id"] else _my_companies()[0]


def _write_once(write, model: str, match: dict, ctx: dict, what: str) -> tuple[int, dict]:
    """Run `write()`, which creates one `model` record and returns its id (or [id]), and return
    (id, extra fields for the tool result). On an HTTP timeout, look for the record before reporting
    a failure: the write may have been committed anyway."""
    started = datetime.now(timezone.utc) - timedelta(minutes=1)
    try:
        ids = write()
    except httpx.TimeoutException:
        dom = [[k, "=", v] for k, v in match.items()]
        dom.append(["create_date", ">=", started.strftime("%Y-%m-%d %H:%M:%S")])
        saved = _search_read(model, dom, ["id"], 1, "id desc", ctx)
        if saved:
            return saved[0]["id"], {"note": f"request timed out but the {what} was saved"}
        raise OdooError(f"Timed out creating the {what}, and it is not in Odoo yet. "
                        "Check Odoo before retrying.") from None
    return (ids[0] if isinstance(ids, list) else ids), {}


def _create_once(model: str, vals: dict, match: dict, ctx: dict, what: str) -> tuple[int, dict]:
    """Create one record, timeout-safe (see _write_once)."""
    return _write_once(lambda: odoo.call(model, "create", [[vals]], {"context": ctx},
                                         json2_params={"vals_list": [vals], "context": ctx}),
                       model, match, ctx, what)


_LINK_RE = re.compile(r"\[([^\]\n]+)\]\((https?://[^\s)]+)\)|(https?://[^\s<>\"]+)")


def _inline_html(text: str) -> str:
    """Escape one line, turning [label](url) and bare http(s) URLs into links."""
    out: list[str] = []
    pos = 0
    for m in _LINK_RE.finditer(text):
        label, url, bare = m.groups()
        trail = ""
        if bare:
            url = bare.rstrip(".,;:!?)")
            trail = bare[len(url):]
        out.append(html.escape(text[pos:m.start()]))
        out.append(f'<a href="{html.escape(url)}" target="_blank" rel="noreferrer noopener">'
                   f'{html.escape(label or url)}</a>{html.escape(trail)}')
        pos = m.end()
    out.append(html.escape(text[pos:]))
    return "".join(out)


def _text_to_html(text: str) -> str:
    """Plain text -> Odoo HTML: blank lines separate paragraphs, lines starting with '- ' or '* '
    become bullet lists (right under the line before them when no blank line separates them),
    other line breaks are kept, [label](url) and bare http(s) URLs become
    links."""
    out: list[str] = []
    para: list[str] = []
    items: list[str] = []

    def flush() -> None:
        ul = "<ul>" + "".join(f"<li>{i}</li>" for i in items) + "</ul>" if items else ""
        if para and ul:
            # A paragraph followed directly by its list: one block, so no margin splits them.
            out.append("<div>" + "<br>".join(para) + ul + "</div>")
        elif para:
            out.append("<p>" + "<br>".join(para) + "</p>")
        else:
            out.append(ul)
        para.clear()
        items.clear()

    for raw in text.strip().splitlines():
        line = raw.strip()
        if not line:
            flush()
        elif line[:2] in ("- ", "* "):
            items.append(_inline_html(line[2:].strip()))
        else:
            if items:
                flush()
            para.append(_inline_html(line))
    flush()
    return "".join(out)


def _check_stage(stage_id: int, project_id: int, ctx: dict) -> None:
    if not _search_count("project.task.type", [["id", "=", stage_id], ["project_ids", "in", [project_id]]], ctx):
        raise OdooError(f"Stage {stage_id} is not a stage of project {project_id} (use list_stages)")


@mcp.tool()
def log_timesheet(date: str, description: str, hours: float, project_id: int, task_id: int) -> dict:
    """Create ONE timesheet line for me. date=YYYY-MM-DD, hours as decimal (1h30 = 1.5), 0 < hours <= 24.
    The task must be an open task of the project. If Odoo is slow, the server checks whether the
    line was saved anyway before reporting a failure, so do not retry a successful-looking call."""
    if not 0 < hours <= 24:
        raise OdooError(f"hours must be > 0 and <= 24, got {hours}")
    company_id = _project_company(project_id)
    ctx = company_ctx(company_id)
    task_dom = [["id", "=", task_id], ["project_id", "=", project_id], *_open_task_domain()]
    if not _search_count("project.task", task_dom, ctx):
        raise OdooError(f"Task {task_id} is not an open task of project {project_id} "
                        "(use find_tasks to list them)")

    vals = {"date": date, "name": description, "unit_amount": hours,
            "project_id": project_id, "task_id": task_id,
            "employee_id": odoo.my_employee_id(company_id)}
    line_id, extra = _create_once("account.analytic.line", vals, vals, ctx, "timesheet line")
    return {"created_ids": [line_id], **extra, **vals}


@mcp.tool()
def list_stages(project_id: int) -> list:
    """List the stages of a project, in board order. `fold` = true marks closing stages."""
    return _search_read("project.task.type", [["project_ids", "in", [project_id]]], ["name", "fold"],
                        100, "sequence, id", all_companies_ctx())


@mcp.tool()
def create_task(project_id: int, name: str, description: str = "", stage_id: int | None = None,
                assign_to_me: bool = True) -> dict:
    """Create ONE task in a project.
    `description` is plain text: blank lines separate paragraphs, lines starting with '- ' become
    bullet points, [label](url) and bare http(s) URLs become links. `stage_id` comes from
    list_stages (default: the project's first stage).
    The task is assigned to me unless assign_to_me is false."""
    name = name.strip()
    if not name:
        raise OdooError("name must not be empty")
    ctx = company_ctx(_project_company(project_id))
    vals: dict = {"project_id": project_id, "name": name}
    if description.strip():
        vals["description"] = _text_to_html(description)
    if stage_id:
        _check_stage(stage_id, project_id, ctx)
        vals["stage_id"] = stage_id
    if assign_to_me:
        vals["user_ids"] = [[6, 0, [odoo.my_uid()]]]
    match = {"project_id": project_id, "name": name, "create_uid": odoo.my_uid()}
    task_id, extra = _create_once("project.task", vals, match, ctx, "task")
    return {"id": task_id, "project_id": project_id, "name": name, **extra}


@mcp.tool()
def update_task(task_id: int, name: str | None = None, description: str | None = None,
                append_to_description: str | None = None, stage_id: int | None = None) -> dict:
    """Update ONE task. Only the arguments you pass are changed.
    `description` REPLACES the whole description; `append_to_description` adds text below the
    existing one (use it unless asked to rewrite). Both are plain text: blank lines separate
    paragraphs, lines starting with '- ' become bullet points, [label](url) and bare http(s) URLs
    become links. `stage_id` comes from list_stages."""
    if description is not None and append_to_description is not None:
        raise OdooError("Pass either description (replace) or append_to_description, not both")
    tasks = _search_read("project.task", [["id", "=", task_id]], ["project_id", "description"], 1,
                         context=all_companies_ctx())
    if not tasks:
        raise OdooError(f"Task {task_id} not found")
    project_id = tasks[0]["project_id"][0] if tasks[0]["project_id"] else None
    ctx = company_ctx(_project_company(project_id)) if project_id else all_companies_ctx()

    vals: dict = {}
    if name is not None:
        if not name.strip():
            raise OdooError("name must not be empty")
        vals["name"] = name.strip()
    if description is not None:
        vals["description"] = _text_to_html(description)
    if append_to_description is not None and append_to_description.strip():
        vals["description"] = (tasks[0]["description"] or "") + _text_to_html(append_to_description)
    if stage_id is not None:
        if not project_id:
            raise OdooError(f"Task {task_id} has no project, so it has no stages")
        _check_stage(stage_id, project_id, ctx)
        vals["stage_id"] = stage_id
    if not vals:
        raise OdooError("Nothing to update: pass name, description, append_to_description or stage_id")
    odoo.call("project.task", "write", [[task_id], vals], {"context": ctx},
              json2_params={"ids": [task_id], "vals": vals, "context": ctx})
    return {"id": task_id, "updated_fields": sorted(vals)}


def _mention_html(partners: list[dict]) -> str:
    """@mention links, in the markup the Odoo composer produces."""
    return " ".join(
        f'<a href="/odoo/res.partner/{p["id"]}" class="o_mail_redirect" data-oe-id="{p["id"]}" '
        f'data-oe-model="res.partner" target="_blank">@{html.escape(p["name"])}</a>'
        for p in partners)


def _note_html(body: str, partner_ids: list[int]) -> str:
    """Note body as Odoo HTML, with the @mentions of `partner_ids` opening its first paragraph."""
    body_html = _text_to_html(body)
    if not partner_ids:
        return body_html
    partners = _search_read("res.partner", [["id", "in", partner_ids]], ["name"], len(partner_ids),
                            context=all_companies_ctx())
    missing = set(partner_ids) - {p["id"] for p in partners}
    if missing:
        raise OdooError(f"Partners not found: {sorted(missing)}")
    partners.sort(key=lambda p: partner_ids.index(p["id"]))
    mentions = _mention_html(partners)
    if not body_html.startswith("<p>"):
        return f"<p>{mentions}</p>" + body_html
    rest = body_html[3:]
    return f"<p>{mentions}{'' if rest[:1] in ',.;:' else ' '}{rest}"


@mcp.tool()
def log_note(task_id: int, body: str, mention_partner_ids: list[int] | None = None) -> dict:
    """Post ONE internal note ("Log note" in the chatter) on a task, as me. Followers are not
    emailed; only the mentioned partners are notified.
    `body` is plain text: blank lines separate paragraphs, lines starting with '- ' become bullet
    points, [label](url) and bare http(s) URLs become links. `mention_partner_ids` are res.partner ids (a user's partner is res.users.partner_id),
    shown as @Name at the start of the note's first paragraph (start `body` with ', ...' to
    address them). If Odoo is slow, the server checks whether the note was saved anyway before
    reporting a failure, so do not retry a successful-looking call."""
    if not body.strip():
        raise OdooError("body must not be empty")
    tasks = _search_read("project.task", [["id", "=", task_id]], ["project_id", "name"], 1,
                         context=all_companies_ctx())
    if not tasks:
        raise OdooError(f"Task {task_id} not found")
    project_id = tasks[0]["project_id"][0] if tasks[0]["project_id"] else None
    ctx = company_ctx(_project_company(project_id)) if project_id else all_companies_ctx()

    partner_ids = list(dict.fromkeys(mention_partner_ids or []))
    body_html = _note_html(body, partner_ids)

    # body_is_html: from Odoo 18 on, a plain-string body is escaped and shows its tags as text.
    params = {"body": body_html, "body_is_html": True, "message_type": "comment",
              "subtype_xmlid": "mail.mt_note", "partner_ids": partner_ids}
    me = _search_read("res.users", [["id", "=", odoo.my_uid()]], ["partner_id"], 1)[0]["partner_id"][0]
    match = {"model": "project.task", "res_id": task_id, "author_id": me, "message_type": "comment"}
    message_id, extra = _write_once(
        lambda: odoo.call("project.task", "message_post", [[task_id]], {**params, "context": ctx},
                          json2_params={"ids": [task_id], **params, "context": ctx}),
        "mail.message", match, ctx, "note")
    return {"message_id": message_id, "task_id": task_id, "task": tasks[0]["name"],
            "mentioned_partner_ids": partner_ids, **extra}


@mcp.tool()
def update_note(message_id: int, body: str, mention_partner_ids: list[int] | None = None) -> dict:
    """Replace the text of ONE internal note I posted on a task (message_id from log_note).
    `body` and `mention_partner_ids` work as in log_note and replace the whole note, mentions
    included, so pass the mentions again to keep them. Nobody is notified of the edit."""
    if not body.strip():
        raise OdooError("body must not be empty")
    ctx = all_companies_ctx()
    msgs = _search_read("mail.message", [["id", "=", message_id]],
                        ["model", "res_id", "author_id", "message_type", "subtype_id"], 1, context=ctx)
    if not msgs:
        raise OdooError(f"Message {message_id} not found")
    msg = msgs[0]
    me = _search_read("res.users", [["id", "=", odoo.my_uid()]], ["partner_id"], 1)[0]["partner_id"][0]
    internal = msg["subtype_id"] and _search_read(
        "mail.message.subtype", [["id", "=", msg["subtype_id"][0]], ["internal", "=", True]], ["id"], 1)
    if (msg["model"] != "project.task" or msg["message_type"] != "comment"
            or not msg["author_id"] or msg["author_id"][0] != me or not internal):
        raise OdooError(f"Message {message_id} is not an internal note of mine on a task")
    vals = {"body": _note_html(body, list(dict.fromkeys(mention_partner_ids or [])))}
    odoo.call("mail.message", "write", [[message_id], vals], {"context": ctx},
              json2_params={"ids": [message_id], "vals": vals, "context": ctx})
    return {"message_id": message_id, "task_id": msg["res_id"]}


if __name__ == "__main__":
    mcp.run()
