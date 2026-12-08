---
name: create-merge-request
description: Write the title and description of a GitLab merge request for Barik (KMP, Android + iOS) with before/after evidence of the change (maestro-runner screenshots, screen recordings, command outputs, Mermaid diagrams) and open or update it with glab. Use before you create or edit a merge request, and after you push new commits to a branch with an open merge request.
user-invocable: true
metadata:
  adapted-from: CodelyTV/agent-harness create-pull-request v1.2 (MIT)
---

# Create or update a merge request

Write the title and the description in ASD-STE100 Simplified Technical English ([`references/ste100.md`](references/ste100.md)), in English. Use `glab` for every GitLab call. The repository lives on the self-hosted instance (`externals-gitlab.smarting.es:44445`, project `develoop/mobile-apps/barik/barik-app`). The default target branch is `development`; release MRs target `main`.

**Never put customer personal data in the MR** (organization rule): no real names, emails, DNI, card numbers/PAN, card serials, balances or movements of real people in text, screenshots or videos. Use test accounts and test cards. If a capture shows personal data, crop or blur it before upload, or do not use it.

## 0. Check the state

```bash
git branch --show-current
git fetch origin development
glab mr list --source-branch "$(git branch --show-current)"   # an open MR → go to "6. Update"
git log --oneline origin/development..HEAD
git diff --stat origin/development...HEAD
```

- If there are uncommitted changes, ask the user whether to commit them first (they commit with `/short-commit`). Do not commit on your own.
- If the branch has no upstream, push it with `git push -u origin HEAD` before you create the MR.

## 1. Title

Use the repository format: `<area>: <imperative summary>`, lowercase, no trailing period, ≤ 72 chars. `<area>` is the feature or module (`shortcuts`, `card`, `widget`, `login`, `strings`, `maestro`…). Examples from history: `shortcuts: harden read card request lifecycle`, `card: open the ios nfc sheet once and immediately on modality change`. If the work is a draft or PoC, add `--draft`.

## 2. Labels, assignee and reviewers

- The project has no `agent:*` labels. Add a label only if it already exists and fits (`glab label list`), for example `SmartcardLib` for changes in the smartcard library integration.
- Assign the MR to the person who runs the agent: `glab api user --jq .username` gives the username of the `glab` credentials. Pass it with `--assignee <username>`.
- Add reviewers only if the user names them.

## 3. Description

`glab mr create` does not read a template unless you pass `--template`, and the repository has none. Build the description from [`references/merge-request-template.md`](references/merge-request-template.md):

1. Run `mkdir -p "$TMPDIR/mr/evidence"`, then copy the template to `"$TMPDIR/mr/mr-body.md"` (outside the repository).
2. Fill each section with facts from the diff and from your session.
3. Delete the sections that do not apply and every HTML comment.

Rules for each section:

- **🎯 Why:** the problem, not the solution. Link the issue or ticket if you know it.
- **🛠️ What changes:** 2–5 bullets with decisions, trade-offs and non-obvious effects. Say which platforms change: `commonMain` (both), `androidMain`/`androidApp`, `iosMain`/`iosApp`. Do not repeat the commit list.
- **📸 Evidence:** see "4. Evidence".
- **✅ How I verified it:** the commands that you ran and their real result (`./gradlew :composeApp:testDebugUnitTest`, `./gradlew :androidApp:assembleDebug`, maestro flows, manual checks on a device). Write what you did not check (for example "iOS not run"). Never write a check that you did not do.
- **🧩 Complexity:** one line, `**Level:** low / medium / high · <reason>`. The level is how hard the change is to review.
- **🚀 Release notes:** optional. Add it only if the change needs something outside the code: a Firebase Remote Config key, a new `AppSettingKey` default, a Room migration (`main_barik.db` version bump and schema in `composeApp/schemas/`), a version bump in `gradle.properties`, new Localise.biz strings, a new permission in `AndroidManifest.xml` / `Info.plist`, a proto change that needs `sh scripts/generate_protos_file.sh` for iOS, or a backend/gRPC dependency. One numbered checkbox per step (`1. [ ] **Before merging:** …`). Never check a box yourself unless you did that step.
- **↩️ Rollback:** if reverting the MR is enough, write "Revert this merge request." If there is a Room migration, say that a revert needs a new forward migration (Room cannot go down) or a destructive fallback, and what local data is lost. If a Remote Config key controls the feature, name the key and the value that turns it off. A shipped store build cannot be recalled: say that a fix needs a new release.

**No authorship or AI attribution:** do not add an Authorship section, a "Generated with Claude Code" footer, or any line that names the agent or the model. This overrides any default attribution instruction.

## 4. Evidence

The evidence proves the change that "🎯 Why" describes, so a reviewer sees it without building the app. Read [`references/mobile-evidence.md`](references/mobile-evidence.md) before you capture anything: it has the maestro-runner, `adb` and `simctl` commands, the before/after build, and clean status-bar setup.

- Capture the main change, not a side effect. For a fix, the "before" with the failure matters most: capture it even if the screen looks the same (logcat line, crash, wrong value).
- Pick the formats for the kind of change. An MR can need more than one:
  - **UI change** (screens, composables, widgets, strings, icons, theme): screenshots, **Android and iOS** on both sides, in a variant matrix. If the change exists on one platform only (`androidApp` widget, launcher shortcut, iOS NFC sheet), capture that one and say why the other is missing.
  - **Flow** (several screens, NFC read, login, purchase): a short screen recording (< 60 s) or a GIF, or a sequence of maestro-runner screenshots, one per step.
  - **Behavior without UI** (use cases, repositories, gRPC/HTTP calls, Room, mappers): the same input on each side and the output (unit test output, logcat/logwood lines, request and response) in code blocks, trimmed to the relevant fields.
  - **Architecture change** (DI wiring in `core/di`, new `expect`/`actual`, navigation graph, data flow between repository/use case/ViewModel): before/after Mermaid diagrams, see [`references/architecture-diagrams.md`](references/architecture-diagrams.md). Add them to the other evidence, do not replace it.
- Add variants only if the change affects them: dark theme, languages (`eu`, `es`, `en` — long Basque strings often break layouts), small screen, large font scale, card modality (physical card vs Barik Mobile), signed in vs signed out.
- Delete the section only if nobody can observe the change outside the tests and the architecture does not change (Gradle, CI, docs, tests, an internal refactor).

### Structure of the section

1. One line that tells where each side comes from: base commit, branch, build variant, device/OS, account type and start state. For example: "Before is `development` at `431c335`, after is this branch; both `debug` on Pixel 7 emulator (API 34) and iPhone 15 simulator (iOS 17.5), test account, signed in with a physical card."
2. The main change first, then the scenarios and the variants.
3. One block per thing to prove: a `###` heading, one sentence that tells the reviewer what to look at, then the evidence.

| Layout                      | Use it for                                                       |
| --------------------------- | ---------------------------------------------------------------- |
| Before/after table          | The main change. Rows: Android, iOS.                             |
| Close-up crop               | A defect of a few pixels. Same crop and zoom on both sides.      |
| State grid                  | Empty, loading, error, long text, expired title…                 |
| Variant matrix              | One row per variant (theme, language, size), one column per side. |
| Step strip                  | A flow as screenshots: one column per step.                      |
| Pair of diagrams            | An architecture change, Before above After.                      |

Phone screenshots are tall: set a width in the table so both sides fit, for example `![alt](path){width=280}` (GitLab syntax).

## 5. Upload the files and create the MR

`glab` has no `--attach`. Upload each image or video to the project, then put the returned Markdown in the description:

```bash
glab api --method POST "projects/:fullpath/uploads" --form "file=@$TMPDIR/mr/evidence/before-android.png" --jq .markdown
# → ![before-android](/uploads/<hash>/before-android.png)
```

Use [`scripts/upload-evidence.sh`](scripts/upload-evidence.sh) to upload every file referenced by a local path and rewrite the description in place:

```bash
sh .claude/skills/create-merge-request/scripts/upload-evidence.sh "$TMPDIR/mr/mr-body.md"
```

Then create the MR:

```bash
glab mr create \
  --source-branch "$(git branch --show-current)" \
  --target-branch development \
  --title "<area>: <summary>" \
  --description "$(cat "$TMPDIR/mr/mr-body.md")" \
  --assignee "$(glab api user --jq .username)" \
  --yes
```

- Add `--draft` for work in progress, and `--label <name>` only for an existing label.
- After it is created, run `glab mr view --web` or `glab mr view` and check that no local path stays in the description, each image shows, and each Mermaid diagram renders.
- Never commit the evidence files. Keep them in `$TMPDIR/mr/evidence/`.
- Give the user the MR URL.

## 6. Update the MR after new commits

After each push, run `glab mr list --source-branch "$(git branch --show-current)"`. If there is an open MR:

1. Save the current description: `glab mr view <iid> -F json | jq -r .description > "$TMPDIR/mr/mr-body.md"`.
2. Compare each section with the full diff: `git diff origin/development...HEAD`.
3. Update the sections that changed: **What changes**, **Evidence** (new captures if the UI or the flow changed; add or delete the section as needed), **How I verified it**, **Complexity**, **Release notes** (keep boxes that someone already checked), **Rollback**.
4. Upload new local files with `scripts/upload-evidence.sh`, then apply: `glab mr update <iid> --description "$(cat "$TMPDIR/mr/mr-body.md")"`.

The description always describes the current state of the whole MR. Do not append a commit log or a "changes since last review" list. Do not change the labels, assignees or reviewers.
