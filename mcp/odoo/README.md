# Odoo MCP server

An [MCP](https://modelcontextprotocol.io) server that lets an AI assistant read and log your Odoo timesheets, create and update tasks, and search Odoo records. It works with Claude Code, Claude Desktop and any other MCP client that can start a local (stdio) server.

## Tools

| Tool | What it does |
|---|---|
| `whoami` | Shows the connected Odoo user, company and login method. |
| `search_read` | Read-only search on any Odoo model. Returns only record names unless you ask for `fields`; at most 200 records. |
| `find_projects` | Finds projects that accept timesheets, by name. |
| `find_tasks` | Lists a project's open tasks (not done or cancelled). |
| `my_timesheets` | Lists your timesheet lines between two dates, in every company you belong to (at most 1000 lines). |
| `list_stages` | Lists a project's stages, for moving tasks. |
| `log_timesheet` | Creates one timesheet line. **Writes to Odoo.** |
| `create_task` | Creates one task in a project, assigned to you by default. **Writes to Odoo.** |
| `update_task` | Changes a task's title, description or stage. **Writes to Odoo.** |
| `log_note` | Posts an internal note ("Log note") on a task, optionally @mentioning people. **Writes to Odoo.** |
| `update_note` | Replaces the text of an internal note you posted on a task, mentions included, without notifying anyone. **Writes to Odoo.** |

Descriptions are plain text: blank lines separate paragraphs, lines starting with `- ` become bullet points, and `[label](url)` or a bare `http(s)` URL becomes a link. `update_task` can either add text below the current description (`append_to_description`) or replace it (`description`). `log_note` takes the same plain text; the people in `mention_partner_ids` (their `res.partner` ids) appear as @Name at the start of the note's first paragraph (so a body starting with `, ya está completado.` addresses them) and are the only ones notified, as with a note written in Odoo.

`log_timesheet` checks that the hours are between 0 and 24 and that the task is an open task of the project. It books the hours on your employee record in the project's company. If Odoo is slow and the request times out, it checks whether the line was saved before reporting a failure, so retrying doesn't create duplicates. `create_task` and `log_note` do the same.

## Requirements

- [uv](https://docs.astral.sh/uv/getting-started/installation/). It installs Python 3.10+ and the dependencies automatically on first run; there's nothing else to install.
- Odoo with the Project and Timesheets apps. Your Odoo user must be linked to an employee.
- Either your Odoo **password** (any recent Odoo version; doesn't work if your account has two-factor authentication) or an **API key** (Odoo 19 or later). To create a key in Odoo: your avatar → Preferences → Account Security → New API Key.

## Configuration

| Variable | Required | Meaning |
|---|---|---|
| `ODOO_URL` | yes | Base URL, e.g. `https://mycompany.odoo.com` |
| `ODOO_DB` | yes | Database name |
| `ODOO_USER` | with a password | Login, usually your email |
| `ODOO_PASSWORD` | one of these two | Password. If set, it's used instead of the API key. |
| `ODOO_API_KEY` | one of these two | API key (Odoo 19+) |
| `ODOO_SESSION_TTL` | no | Seconds before logging in again; default 3600 |

You can set these in two places. Variables set by the MCP client win over the file.

1. **A `.env` file (recommended)**, so your password isn't stored in the client's config:
   ```bash
   cp .env.example .env
   chmod 600 .env   # only you can read it
   # then edit .env
   ```
   The server reads the first file it finds: the path in `ODOO_ENV_FILE`, then `.env` next to `server.py`, then `~/.config/odoo-mcp/.env`, then `~/.hermes/.env` (older installs).

   With an APM install, put it in `~/.config/odoo-mcp/.env`: APM replaces the package folder (and any `.env` in it) on every update.
   ```bash
   mkdir -p ~/.config/odoo-mcp
   # the template comes with the package: ~/.apm/apm_modules/... after `apm install -g`,
   # ./apm_modules/... after a project install
   cp ~/.apm/apm_modules/carlosbtor/agent-tools/mcp/odoo/.env.example ~/.config/odoo-mcp/.env
   chmod 600 ~/.config/odoo-mcp/.env   # then edit it
   ```
2. **The MCP client's `env` settings**, shown in the install steps below.

## Install with APM (recommended)

This server ships in the [`agent-tools`](../../README.md) APM package. Installing the package configures the `odoo` server in every harness APM targets (Claude Code, Copilot, Cursor, ...), with the path to `server.py` filled in:

```bash
apm install -g carlosbtor/agent-tools   # all your projects (Claude Code user scope)
apm install carlosbtor/agent-tools      # this project only (writes .mcp.json)
```

Then put your settings in `~/.config/odoo-mcp/.env` (see [Configuration](#configuration)) and restart the client. `apm update` pulls new versions of the server.

The project install writes `.mcp.json`, which is usually committed. It holds only the command, never credentials, which stay in your `.env`.

## Install in Claude Code by hand

With a `.env` file next to `server.py`, or in `~/.config/odoo-mcp/`:

```bash
claude mcp add odoo --scope user -- uv run /absolute/path/to/odoo-mcp/server.py
```

Or passing the settings directly:

```bash
claude mcp add odoo --scope user \
  -e ODOO_URL=https://mycompany.odoo.com -e ODOO_DB=mycompany \
  -e ODOO_USER=you@example.com -e ODOO_PASSWORD=your-password \
  -- uv run /absolute/path/to/odoo-mcp/server.py
```

`--scope user` makes the server available in all your projects. Leave it out to add it only to the current project. Don't use `--scope project` with credentials in `-e`: that writes them to `.mcp.json`, which is meant to be committed.

Check it with `claude mcp list`, or with `/mcp` inside Claude Code.

## Install in Claude Desktop

1. Open Settings → Developer → Edit Config. This opens `claude_desktop_config.json`:
   - macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`
   - Windows: `%APPDATA%\Claude\claude_desktop_config.json`
2. Add the server. Claude Desktop doesn't use your shell's `PATH`, so give the full path to `uv` (run `which uv` on macOS/Linux or `where uv` on Windows to find it):
   ```json
   {
     "mcpServers": {
       "odoo": {
         "command": "/Users/you/.local/bin/uv",
         "args": ["run", "/absolute/path/to/odoo-mcp/server.py"]
       }
     }
   }
   ```
   This reads the settings from `.env` next to `server.py`. To pass them here instead, add an `"env": { "ODOO_URL": "...", ... }` object next to `"args"`.
3. Quit and reopen Claude Desktop. The Odoo tools appear in the tools menu of the chat box.

## Other MCP clients

Any client that starts stdio servers works the same way: the command is `uv run /absolute/path/to/odoo-mcp/server.py`, and settings come from the client's environment variables or from a `.env` file as described above.

## Testing

From this folder:

```bash
uv run test_client.py             # today
uv run test_client.py 2026-11-30  # a given day
```

This starts the server, lists its tools and calls `whoami` and `my_timesheets` against the Odoo instance in your configuration. It only reads, never writes. If the login fails, the error says why (for example `HTTP 401 ... Invalid apikey`).
