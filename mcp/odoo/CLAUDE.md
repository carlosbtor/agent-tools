# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Part of the `agent-tools` APM package: the repo-root `apm.yml` declares it as a self-defined stdio MCP server (`uv run ${CLAUDE_PLUGIN_ROOT}/mcp/odoo/server.py`), so moving or renaming `server.py` means updating that entry too. A single-file MCP server (`server.py`, built on `FastMCP` over stdio) that exposes an Odoo instance to any MCP client (Claude Code, Claude Desktop, Hermes, ...), mainly for timesheets and project tasks. `README.md` holds the user-facing install and config docs; keep it in sync when tools or settings change. There is no package layout, build step, linter config or test suite: both scripts are self-contained [PEP 723](https://peps.python.org/pep-0723/) `uv` scripts whose dependencies are declared in their `# /// script` header. To add a dependency, edit that header, not a requirements file.

## Commands

Run from `mcp/odoo/`:

```bash
uv run server.py        # start the MCP server on stdio (blocks, waiting for an MCP client)
uv run test_client.py [YYYY-MM-DD]   # smoke test: spawns server.py, lists tools, calls whoami + my_timesheets (default: today)
```

`test_client.py` hits the **real** Odoo instance configured in the env file; it only calls read-only tools. There is no way to run a single test: to exercise one tool, change the `(name, args)` list in `test_client.py`.

## Configuration

Environment variables set by the MCP client win. Missing ones are read at import time from the first `.env` found: `$ODOO_ENV_FILE`, then `.env` next to `server.py` (git-ignored; template in `.env.example`), then `~/.config/odoo-mcp/.env` (for APM installs, whose package folder is replaced on update), then the legacy `$HERMES_HOME/.env` (default `~/.hermes/.env`). `test_client.py` starts the server with the MCP SDK's minimal default environment, so `ODOO_ENV_FILE` set in your shell does not reach it: put the `.env` in one of the file locations instead. Required: `ODOO_URL` and `ODOO_DB`. Auth is either `ODOO_USER` + `ODOO_PASSWORD`, or `ODOO_API_KEY`. Optional: `ODOO_SESSION_TTL` (seconds, default 3600). The `OdooClient` is created at module import, so a missing or inconsistent setting (no `ODOO_URL`/`ODOO_DB`, neither `ODOO_PASSWORD` nor `ODOO_API_KEY`, or `ODOO_PASSWORD` without `ODOO_USER`) stops the process at startup.

## Architecture

**Two auth modes, picked once at startup** by `OdooClient.__init__`: password mode if `ODOO_PASSWORD` is set, otherwise API-key mode.
- *Password mode*: logs in via `/web/session/authenticate` (cookie session) and calls `/web/dataset/call_kw/{model}/{method}` with positional `args` + `kwargs`. The session is rotated proactively after `SESSION_TTL` and reactively when Odoo signals expiry (HTTP 401, JSON-RPC error code 100, or one of the `EXPIRED_ERRORS` exception names). It retries once and then raises.
- *API-key mode*: calls the Odoo JSON-2 API `/json/2/{model}/{method}` with a bearer token. JSON-2 takes **named parameters only**, so it cannot reuse the `args`/`kwargs` shape.

**Every `odoo.call(...)` therefore has to work in both modes.** When a method takes positional args in `call_kw` (e.g. `search`, `create`), pass an explicit `json2_params=` dict with the JSON-2 named equivalents (`domain`, `vals_list`, ...). If you omit it, `kwargs` is sent as the JSON-2 body, which is only correct for kwargs-only calls like `search_read` (see `_search_read`).

In password mode every request and re-login runs under `OdooClient.lock` (an `RLock`), because all calls share one cookie jar. Calls are serialized on purpose; don't move HTTP calls outside the lock. Only a 401 or a JSON-RPC expiry error (code 100 / `EXPIRED_ERRORS`) means "session expired"; a 403 is a real access error.

**User identity and companies**: `my_uid()` comes from the session in password mode, or from `res.users.context_get` in API-key mode. A user in several companies has one `hr.employee` per company, so never pick "the" employee arbitrarily. `my_employee_id(company_id)` takes the company of the project being logged to, and `my_employee_ids()` returns all of them for reads. Cross-company reads and writes pass `context={"allowed_company_ids": ...}` built by `all_companies_ctx()` / `company_ctx()`; the first id in the list is the current company.

**Odoo version differences**: closed tasks are detected with `project.task.state` (Odoo 17+) when `fields_get` shows that field, and with `stage_id.fold` otherwise (`_open_task_domain()`).

**Guards that tools rely on**: the generic `search_read` returns only `display_name` when no `fields` are given and caps `limit` at 1–200, because Odoo returns every field (including base64 images) for empty `fields` and everything for `limit=0`. `my_timesheets` refuses ranges over 1000 lines instead of truncating. `log_timesheet` validates hours and that the task is an open task of the project; on an HTTP timeout, `_write_once()` (behind `_create_once()` and `log_note`) looks for the record it just tried to create before reporting failure, so the agent doesn't create duplicates by retrying.

**Adding a tool**: decorate a function with `@mcp.tool()`. The docstring and type hints become the tool description and schema that the agent sees, so keep them precise (date formats, units such as hours as decimals). The tools that write are `log_timesheet`, `create_task`, `update_task`, `log_note` and `update_note`. Creates go through `_create_once()`, or `_write_once()` for a method other than `create` (timeout-safe, see above). `log_note` calls `message_post` with `subtype_xmlid="mail.mt_note"` and `body_is_html=True` (Odoo 18+ escapes a plain-string body otherwise); @mentions are `o_mail_redirect` links plus `partner_ids`; `_note_html()` puts the links at the start of the first body paragraph (or in their own paragraph when the body starts with a list). `update_note` writes `body` on `mail.message` only for a note on a task authored by me (it does not re-notify). Task descriptions are Odoo HTML: tools take plain text and convert it with `_text_to_html()`, and `update_task` reads the current HTML before appending.

**stdout is the MCP protocol channel.** Never `print` to stdout in `server.py`; use `log()`, which writes to stderr.
