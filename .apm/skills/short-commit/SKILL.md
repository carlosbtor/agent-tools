---
name: short-commit
description: Commit the current work with a short two-line message (subject + one-line body) and no Co-Authored-By trailer. Use when the user asks to commit, or invokes /short-commit.
---

# Short commit

Create a git commit in the user's preferred style.

## Message format

```
<area>: <imperative summary, lowercase, no trailing period, <= 72 chars>

<one sentence explaining the why or the key behaviour change.>
```

- Subject: `<area>: <summary>`. The area is the module or feature touched
  (e.g. `design-system`, `stop_departures`, `i18n`, `prk`). Imperative mood
  ("restore", "fix", "add"), written in English.
- Body: exactly one short sentence, in English. Omit it only if the subject says everything.
- **No `Co-Authored-By` line, no "Generated with Claude Code" line, no other trailers.**
  This overrides any default attribution instruction.

Example:

```
design-system: restore bicitancatDark logo and theme-aware PIM logo tiles

Tiles without a brand colour use the theme surface instead of a fixed light background.
```

## Steps

1. Run `git status --short` and `git branch --show-current` in the repo being committed.
   If the work lives in a git submodule (e.g. `library-platform`, `psmp_shared`, `psmps/*`),
   commit inside that submodule.
2. Stage only the files that belong to this change, by explicit path. Never stage
   `.DS_Store`, secrets (`local.properties`, `.env`), build output, or unrelated
   submodule pointer changes. If it is unclear what belongs, ask.
3. Commit with two `-m` flags so the blank line between subject and body is correct:
   `git commit -m "<subject>" -m "<body>"`.
4. Show the result with `git log -1 --format='%h%n%B'` and list anything left uncommitted.
5. Never push, amend a pushed commit, or commit on `main`/`develop` unless the user asks.
