#!/usr/bin/env python3
"""PreToolUse hook: the production DB is reached only through dbq.

Blocks Bash commands that run a mysql/mariadb client or a Python MySQL driver
outside dbq, and any tool call that touches the dbq credentials file.
Exit code 2 = block; stderr goes to Claude.
"""
import json
import re
import sys

CLIENTS = (r"(?:mysql|mariadb|mysqldump|mariadb-dump|mysqladmin|mariadb-admin|mysqlimport|"
           r"mariadb-import|mysqlcheck|mariadb-check|mysqlsh|mycli)")
CLIENT_RE = re.compile(r"(?:^|[\s;&|()`$/=])" + CLIENTS + r"(?=$|[\s;&|()`'\"])")
# Same, also right after a quote: for code passed quoted to bash -c, ssh, eval...
CLIENT_IN_QUOTES_RE = re.compile(r"(?:^|[\s;&|()`$/='\"])" + CLIENTS + r"(?=$|[\s;&|()`'\"])")
DRIVER_RE = re.compile(r"\b(?:pymysql|MySQLdb|mysql\.connector|mysql-connector|aiomysql|asyncmy)\b")
# Commands that run their (quoted) arguments as code.
INTERPRETER_RE = re.compile(r"(?:\s-c\b|\beval\b|\bssh\b|\bexec\b|\bpython[\d.]*\b|\buv\b|\bphp\b|"
                            r"\bnode\b|\bperl\b|\bruby\b|\bsource\b|\bxargs\b)")
# The credentials file (db-pro.cnf), but not db-pro.cnf.example; also catches db-pro.c* globs.
CNF_RE = re.compile(r"db-pro\.c(?:nf(?![\w.-])|[*?\[])")
DBQ_FIRST = re.compile(r"^\s*(?:\S*/)?dbq(?:\s|$)")
QUOTED_HEREDOC = re.compile(r"<<-?\s*(['\"])(\w+)\1\n.*?\n\s*\2[ \t]*(\n|$)", re.S)


def strip_quoted(cmd):
    """Drop quoted-heredoc bodies and quoted strings: text the shell won't run.
    Double-quoted strings with $( or backticks are kept: the shell runs those."""
    s = QUOTED_HEREDOC.sub(lambda m: "<<X" + m.group(3), cmd)
    s = re.sub(r"'[^']*'", "''", s)
    return re.sub(r'"(?:[^"\\]|\\.)*"', lambda m: m.group(0) if re.search(r"\$\(|`", m.group(0)) else '""', s)


def plain_dbq_call(cmd, stripped):
    """A single dbq invocation: no pipes, chains or command substitution."""
    return bool(DBQ_FIRST.match(cmd)) and not re.search(r"[;&|`\n]|\$\(", stripped.strip())


def reaches_db_directly(cmd):
    s = strip_quoted(cmd)
    if plain_dbq_call(cmd, s):
        return False
    if CLIENT_RE.search(s) or DRIVER_RE.search(s):
        return True
    return bool(INTERPRETER_RE.search(s) and (CLIENT_IN_QUOTES_RE.search(cmd) or DRIVER_RE.search(cmd)))


def block(msg):
    print(msg, file=sys.stderr)
    sys.exit(2)


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    tool = data.get("tool_name", "")
    ti = data.get("tool_input") or {}
    if tool == "Bash":
        cmd = ti.get("command", "")
        if CNF_RE.search(cmd):
            block("Blocked: the production DB credentials file is off-limits. dbq reads it itself.")
        if reaches_db_directly(cmd):
            block("Blocked: do not reach the database with the mysql client or a Python driver. Use the "
                  "audit-fuel-db skill's wrapper instead, e.g.\n"
                  "  .claude/skills/audit-fuel-db/scripts/dbq - <<'SQL'\n  SELECT ... LIMIT 100\n  SQL\n"
                  "If this was a false positive (e.g. the word only appears in a search pattern), quote it; "
                  "if you really need the raw client, ask the user to run it with the ! prefix.")
    else:
        paths = " ".join(str(ti.get(k, "")) for k in ("file_path", "path", "notebook_path", "pattern", "glob"))
        if CNF_RE.search(paths):
            block("Blocked: the production DB credentials file is off-limits. dbq reads it itself.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
