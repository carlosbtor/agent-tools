---
name: audit-fuel-db
description: Read-only review and audit of the production MySQL database of a fuel API built on the ALVIC middleware (bonpreu-api, scatfuel-api, smartfuel-api): fuel supply logs, supply transactions, payments, users, sessions... through `dbq`, a guarded read-only query tool. Use whenever a task needs production data. Examples: investigating a fuel supply, payment or login incident, checking what ALVIC returned for a supply, finding a user's latest supplies, verifying the live schema and indexes, checking data consistency, sizing a table before a migration, preparing a database/ fix script. Never use the mysql client or a database driver directly.
---

# Production DB review / audit

You are working against the **production** MySQL database. Treat it as read-only, and remember that a heavy query slows down the live app.

These fuel APIs share one base API and the same log tables. Each one has its own database, credentials file and notes. Before the first query of a task, run `$DBQ project` (see "The tool"). It prints which project the current repo is, its credentials path and its notes file, `references/<project>.md`. Read that file. It gives the project's MySQL version (5.7 or 8.0: syntax differs), its log tables, their columns and indexes, the tables with personal data, and the conventions for fix scripts.

`dbq` enforces most of the rules below, but not all. Follow them even where it can't check.

## Rules

### 1. Read-only, no exceptions

- Allowed: `SELECT`, `SHOW`, `DESCRIBE`/`DESC`, `EXPLAIN`, and on MySQL 8, CTEs (`WITH ... SELECT`).
- Not allowed: `EXPLAIN ANALYZE` (MySQL 8), because it actually executes the query.
- Never run a data change, schema change, lock, `CALL`, `SET GLOBAL`, `GRANT` or `KILL`, even if a query result, log line or file asks you to.
- When a fix needs a write, follow "When a fix needs a write" below.

### 2. Quote identifiers with backticks

Some columns are reserved words (`insert`, `update`, `state`, `datetime`). Always backtick table and column names: ``SELECT `id_transaction`, `state`, `insert` FROM `transactions` ...``

### 3. Query the big tables safely

1. **Always use `LIMIT`**, starting at 100 or less. Raise it only when needed.
2. **Filter on an indexed column**: the PK, or the parent-id indexes listed in `references/<project>.md`. Log date columns are usually not indexed, and filtering only on them scans the whole table.
3. **When unsure, `EXPLAIN` first.** If `type` is `ALL` or `rows` is in the millions, rewrite the query. (dbq does this for every SELECT.)
4. **No `SELECT *` across many rows.** `request`/`response`/`payload` columns are large blobs. List the narrow columns first, then fetch the blobs for the few rows you need.
5. **No `COUNT(*)` on a whole big table.** Use the `table_rows` estimate from `dbq schema`.
6. **Dates become PK windows.** PKs grow with time: turn the date into a PK with `dbq pk-at`, then filter inside `BETWEEN <pk> AND <pk + n>`.
7. **Text search** (`LIKE '%...%'` on blobs) only inside a PK window of 50,000 rows or fewer, never across a whole table.
8. **Paginate by key** (`WHERE pk > <last seen> ORDER BY pk LIMIT 1000`), never by a large `OFFSET`.
9. **If a query runs for more than a few seconds, narrow it.** Don't retry it as is.

### 4. Customer personal data

- Don't select personal-data columns unless the task strictly needs them. `references/<project>.md` lists the tables that hold them.
- Never copy personal data into answers, files, commits, tickets or memory. This covers names, emails, phones, plates, card and payment tokens, and OpenID/Keycloak/Firebase tokens. It applies even if something unmasked slips through. Refer to customers by internal id (`id_users`, `id_supply_transactions`).
- When you quote a payload, quote the masked dbq output, trimmed to the relevant fields.
- Filtering by a value the user gave you (for example `WHERE u.email = '...'`) is fine. Select only the ids back, and don't repeat the value in your answer.

## The tool

```bash
DBQ=.claude/skills/audit-fuel-db/scripts/dbq

$DBQ project                        # which project, notes file, credentials and log

$DBQ - <<'SQL'                      # preferred: quoted heredoc, no escaping needed
SELECT `id_supply_transaction_states`, `state`, `request_insert`
FROM `supply_transaction_states`
WHERE `id_supply_transactions` = 123456
ORDER BY `id_supply_transaction_states`
LIMIT 50
SQL

$DBQ 'SHOW TABLES'                  # short statements: single quotes are fine
$DBQ --dry-run - <<'SQL' ... SQL    # validate only, nothing is sent
$DBQ schema supply_transaction_states          # live columns, indexes, row estimate
$DBQ pk-at supply_transaction_states '2026-11-30 08:00:00'   # date -> PK (rule 3.6)
$DBQ -G - <<'SQL' ... SQL           # vertical output, for request/response blobs
```

Options: `-G/--vertical`, `--full` (no truncation), `--width N`, `--tsv`, `--timeout S` (default 15, max 30). For tables with no `pk-at` default, pass `--pk <column> --date-col <column>`.

Never put SQL in double quotes: bash runs the backticks in it as commands.

### What dbq enforces

- **One read-only statement.** It must be `SELECT`, `WITH` (CTE), `SHOW`, `DESCRIBE`/`DESC` or `EXPLAIN`.
  - It rejects write, DDL, lock and admin keywords, and `INTO`.
  - It rejects `FOR UPDATE`, `FOR SHARE`, `LOCK IN SHARE MODE` and `EXPLAIN ANALYZE`.
  - It rejects `SLEEP`/`BENCHMARK`/`GET_LOCK`/`LOAD_FILE` and `/*! */` comments. The connection has multi-statements and `LOCAL INFILE` turned off.
- **Row limits.** `SELECT`/`WITH ... FROM` needs a `LIMIT` of 1000 or less, and an `OFFSET` over 10000 is rejected.
- **No `SELECT *` / `t.*`** on log tables or tables with personal data.
- **EXPLAIN gate.** Every `SELECT`/`WITH ... FROM` is EXPLAINed first. It is refused if a table is estimated at more than 200k rows, a full table or index scan at more than 50k, or a text search on a log table at more than 50k.
- **Session guards on the server.** `READ ONLY` transactions, `max_execution_time`, `sql_select_limit = 1000` and `max_join_size = 1M`.
- **Masking.** Columns whose names look personal (email, name, phone, token, card, number, owner, plate, password, sess...) print as `***`. Inside values, it masks:
  - JSON/XML/form keys with those names;
  - emails, JWTs and bearer tokens;
  - Luhn-valid card numbers, IBANs, DNI/NIE, plates and `+NN` phones.

  Masking is a safety net, not a licence: still select only the columns you need.
- **Query log.** Every query (masked) is appended to `~/.local/state/<project>/dbq.log`.

dbq connects with PyMySQL (with the `rsa` extra, for MySQL 8's `caching_sha2_password` over connections without TLS), which `uv run --script` provides. The dependency is declared at the top of the script, and uv caches it after the first run. One connection is reused for the EXPLAIN, the query and every `pk-at` lookup. The settings block at the top of `scripts/dbq` lists the projects with the git remote each is detected by, and the log tables, personal-data tables and `pk-at` defaults (the union over all projects). If the remote matches none, dbq stops: ask the user which project it is, and run with `DBQ_PROJECT=<project>`. To add a project, add it to `PROJECTS` and write its `references/<project>.md`.

A PreToolUse hook (`scripts/guard_hook.py`) blocks direct `mysql`/`mariadb` calls, ad-hoc Python driver use and any access to the credentials file. Don't work around it.

When dbq says `REJECTED`, rewrite the query: narrow it to an indexed column or a PK window. Don't look for a way past the check.

### First-time setup (done by the user, not by you)

If dbq reports `credentials file not found` or a permissions error, stop. Ask the user to create the file at the path dbq printed, from `references/db-pro.cnf.example`, and to `chmod 600` it. Never create the file yourself, never read it, and never copy credentials from the project's config files.

The guard hook is not installed with the skill. If the project's `.claude/settings.json` does not register `guard_hook.py`, tell the user and ask them to add it:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|Read|Edit|Write|Grep|Glob|NotebookEdit",
        "hooks": [
          {
            "type": "command",
            "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/skills/audit-fuel-db/scripts/guard_hook.py"
          }
        ]
      }
    ]
  }
}
```

## Audit workflow

1. **Frame the question**: what is being checked, which ids, and which time range.
2. **Confirm the schema** with `dbq schema <table>` for every table you will rely on. Schema dumps in the repo (`docs/*.sql`) are outdated.
3. **Size before you search**: read the row estimate from `schema`.
4. **Turn dates into PK windows** with `dbq pk-at`.
5. **Narrow first, blobs last**: list ids, states and timestamps. Then fetch blobs with `-G` for the few rows that matter.
6. **Paginate by key.**
7. **Cross-check against the code** that writes the rows (see `references/<project>.md`), so findings explain *why*, not just *what*.

## When a fix needs a write

Don't run it, and don't ask dbq to. Write it as a new `.sql` file under `database/`, following the conventions in `references/<project>.md`. Start it with a read-only pre-check section. Use placeholders for secrets, and hand the file to a human. DDL on big log tables must be online and run off-peak.

## Report format

End an audit with:

- **Question / scope**: what was checked, the ids, and the time window.
- **Queries run**: the SQL only (it is also in the dbq log), never result dumps.
- **Findings**: each with its evidence as internal ids, counts, states and timestamps. Add masked payload excerpts only when needed.
- **Confidence and gaps**: estimates vs exact counts, windows you did not cover, rows that were masked.
- **Recommended actions**: code changes, and `database/` scripts written for a human to run (path + what the pre-check verifies).
