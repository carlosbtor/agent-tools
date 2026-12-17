# agent-tools

Shared agent skills, primitives and MCP servers, packaged with [APM (Agent Package Manager)](https://github.com/microsoft/apm) so they can be installed into Claude Code, GitHub Copilot and other supported harnesses.

## Skills

| Skill | Description |
| --- | --- |
| [`create-merge-request`](.apm/skills/create-merge-request/SKILL.md) | Write and open (or update) a GitLab merge request for Barik (KMP, Android + iOS) with `glab`, with before/after evidence: maestro-runner screenshots, recordings, command output and Mermaid diagrams. Invoke with `/create-merge-request`. |
| [`audit-fuel-db`](.apm/skills/audit-fuel-db/SKILL.md) | Read-only audit of the production MySQL database of the fuel APIs on the ALVIC middleware (bonpreu-api, scatfuel-api, smartfuel-api) through `dbq`, a guarded query tool that enforces `LIMIT`s, EXPLAIN-gates heavy queries and masks personal data. `dbq` detects the project from the git remote; each project has its own notes in `references/<project>.md` and credentials in `~/.config/<project>/db-pro.cnf`. Ships a PreToolUse hook (`scripts/guard_hook.py`) that you register in the project's `.claude/settings.json`. Needs `uv`. |
| [`review-ipay-mr`](.apm/skills/review-ipay-mr/SKILL.md) | Review a GitLab MR of YoPago v2 (full-stack Next.js App Router + Prisma/PostgreSQL) locally against Next.js, back-end/API, database design and code-hygiene checklists, and print a report. Read-only: posts nothing back. Invoke with `/review-ipay-mr <mr-iid>`. |
| [`review-tmob-mr`](.apm/skills/review-tmob-mr/SKILL.md) | Review a GitLab MR of the T-mobilitat app (Kotlin / Compose Multiplatform) locally against Kotlin, Compose and team-rule checklists, and print a report. Read-only: posts nothing back. Invoke with `/review-tmob-mr <mr-iid>`. |
| [`short-commit`](.apm/skills/short-commit/SKILL.md) | Commit the current work with a short two-line message (subject + one-line body) and no `Co-Authored-By` trailer. Invoke with `/short-commit`. |

## MCP servers

| Server | Description |
| --- | --- |
| [`odoo`](mcp/odoo/README.md) | Reads and logs Odoo timesheets, creates and updates project tasks, and searches Odoo records. Runs with [`uv`](https://docs.astral.sh/uv/getting-started/installation/) and needs your Odoo settings in `~/.config/odoo-mcp/.env`; see its [README](mcp/odoo/README.md#configuration). |

## Install

Requires the APM CLI (`brew install apm`, or `curl -sSL https://aka.ms/apm-unix | sh`).

Install the whole package into a project:

```bash
apm install carlosbtor/agent-tools
```

Or install it for all your projects, which is how to set up a new machine:

```bash
apm install -g carlosbtor/agent-tools
```

Pin a release, or pick a single skill:

```bash
apm install carlosbtor/agent-tools#v0.1.0
apm install carlosbtor/agent-tools --skill short-commit
```

APM deploys each skill to the harness folders it detects. For Claude Code that is `.claude/skills/<name>/SKILL.md`.

It also registers the MCP servers listed above with each harness: for Claude Code, in `.mcp.json` for a project install, or in your user settings with `-g`. Only the command goes there, never credentials. Use `--only apm` to skip the MCP servers. If another package depends on agent-tools, its consumers need `--trust-transitive-mcp` to get them.

Each server needs its own setup before it can start (for `odoo`, the `.env` file); its README says what.

## Layout

```
agent-tools/
├── apm.yml                 # package manifest (name, version, includes, MCP servers)
├── mcp/<name>/             # MCP server code, one folder per server
└── .apm/
    ├── skills/<name>/SKILL.md
    ├── instructions/*.instructions.md
    ├── prompts/*.prompt.md
    ├── agents/*.agent.md
    └── hooks/*.json
```

Only `.apm/skills/` exists today. The other folders show where each primitive type goes when one is added.

## Adding a skill

1. Create `.apm/skills/<name>/SKILL.md`. The frontmatter `name` must match the folder name, and `description` should say what the skill does and when to use it:

   ```markdown
   ---
   name: my-skill
   description: What it does. Use when ...
   ---

   # My skill

   Instructions...
   ```

2. Add it to the table in this README.
3. Bump `version` in `apm.yml` and release.

## Adding an MCP server

1. Put the server in `mcp/<name>/`, with a README covering its tools and configuration. Prefer a self-contained command such as a [PEP 723](https://peps.python.org/pep-0723/) script run by `uv run`, so consumers need nothing but `uv`.
2. Declare it under `dependencies.mcp` in `apm.yml`. `${CLAUDE_PLUGIN_ROOT}` stands for the folder APM installs this package into:

   ```yaml
   dependencies:
     mcp:
       - name: <name>
         registry: false
         transport: stdio
         command: uv
         args: ["run", "${CLAUDE_PLUGIN_ROOT}/mcp/<name>/server.py"]
   ```

3. Never put secrets in `apm.yml`. Read them from the environment, or from a file outside the package folder (APM replaces that folder on update).
4. Add it to the MCP servers table in this README, and bump `version` in `apm.yml`.

## Releasing

Keep `version` in `apm.yml` equal to the git tag:

```bash
git tag -a v0.1.0 -m "v0.1.0"
git push --follow-tags
```
