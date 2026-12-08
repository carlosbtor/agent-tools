# agent-tools

Shared agent skills and primitives, packaged with [APM (Agent Package Manager)](https://github.com/microsoft/apm) so they can be installed into Claude Code, GitHub Copilot and other supported harnesses.

## Skills

| Skill | Description |
| --- | --- |
| [`create-merge-request`](.apm/skills/create-merge-request/SKILL.md) | Write and open (or update) a GitLab merge request for Barik (KMP, Android + iOS) with `glab`, with before/after evidence: maestro-runner screenshots, recordings, command output and Mermaid diagrams. Invoke with `/create-merge-request`. |
| [`short-commit`](.apm/skills/short-commit/SKILL.md) | Commit the current work with a short two-line message (subject + one-line body) and no `Co-Authored-By` trailer. Invoke with `/short-commit`. |

## Install

Requires the APM CLI (`brew install apm`, or `curl -sSL https://aka.ms/apm-unix | sh`).

Install the whole package into a project:

```bash
apm install carlosbtor/agent-tools
```

Pin a release, or pick a single skill:

```bash
apm install carlosbtor/agent-tools#v0.1.0
apm install carlosbtor/agent-tools --skill short-commit
```

APM deploys each skill to the harness folders it detects. For Claude Code that is `.claude/skills/<name>/SKILL.md`.

## Layout

```
agent-tools/
├── apm.yml                 # package manifest (name, version, includes)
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

## Releasing

Keep `version` in `apm.yml` equal to the git tag:

```bash
git tag -a v0.1.0 -m "v0.1.0"
git push --follow-tags
```
