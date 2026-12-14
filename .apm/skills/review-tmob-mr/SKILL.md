---
name: review-tmob-mr
user-invocable: true
description: Review a GitLab MR locally for a Kotlin / Compose Multiplatform project and output a report (read-only, posts nothing back)
argument-hint: <mr-iid>
allowed-tools: Bash(glab mr diff:*), Bash(glab mr view:*), Bash(git fetch origin:*), Bash(git log:*), Bash(git diff:*), Bash(git show:*), Bash(git merge-base:*), Bash(git rev-parse:*), Read, Grep, Glob
---

You are reviewing GitLab merge request **!$ARGUMENTS** on our self-hosted instance.
This is a **Kotlin + Compose Multiplatform** codebase.

## Rules
- This is a **read-only** review. **Never** run `glab mr comment`, `glab mr note`,
  `glab mr approve`, `glab mr merge`, or any command that writes to GitLab or git.
  The only exception is `git fetch origin <target> <source>`, which just updates
  remote-tracking refs.
- Produce a **report only**, printed as your final output.
- Reference every finding by `path:line` so it can be located fast.
- Prioritise real problems over nitpicks. If something is fine, say so briefly
  rather than inventing issues.

## Steps
1. Run `glab mr view $ARGUMENTS` to read the title, description, and intent.
   Also run `glab mr view $ARGUMENTS -F json` for the source/target branches,
   draft status and reviewers.
2. Run `glab mr diff $ARGUMENTS` to get the full diff.
3. For each changed file, `Read` the surrounding code (not just the diff hunk) so
   you understand context, call sites, and existing patterns. Use `Grep`/`Glob`
   to find related usages, `expect`/`actual` counterparts, and duplication.
4. If the MR's source branch is checked out locally, first run
   `git fetch origin <target> <source>`, then `git rev-parse --short HEAD` (the
   reviewed commit, printed in the report), `git log origin/<target>..HEAD`,
   `git diff origin/<target>...HEAD --stat` and
   `git merge-base --is-ancestor origin/<target> HEAD` for the branch checks (E6).
   If the branch is not checked out, mark those checks as not verified.
   4b. **Merge audit.** For each file in `git diff --name-only origin/<target>...HEAD`, run
   `git log --oneline --no-merges origin/<target>..HEAD -- <file>`.
   If it prints nothing, the change came from a merge, not from this ticket's commits.
   Report it as a **Blocker (E6.c)**. Name the merge commit, and the target-branch commit it undoes
   (`git log -3 origin/<target> -- <file>`).
5. Evaluate the changes against the checklists below.
6. Output the report in the exact format described under "Report format".

## Review checklists

### A. Kotlin best practices
- **Null safety**: no `!!`; prefer safe calls, `requireNotNull(x) { "msg" }`,
  or redesign to avoid nullability. Flag unguarded `lateinit`.
- **Immutability**: `val` over `var`; immutable `data class` + `copy()`; no
  shared mutable state. Prefer read-only collection types in public APIs.
- **Modeling**: `sealed class`/`sealed interface` for state & results with
  exhaustive `when` (no `else` catch-all that hides new cases). `data class`
  for value holders; `enum`/`value class` where they fit.
- **Coroutines & Flow**: structured concurrency only — no `GlobalScope`;
  correct `Dispatchers`; cooperative cancellation; `Flow` over callbacks;
  no blocking calls on the main dispatcher.
- **Idioms**: appropriate (not gratuitous) scope functions (`let/run/apply/also`);
  expression bodies where clearer; extension functions over util classes;
  `require`/`check`/`error` for validation.
- **API hygiene**: correct visibility (`private`/`internal` by default, public
  only when intended); naming conventions (PascalCase types, camelCase members,
  UPPER_SNAKE consts); no leaking implementation types.
- **Resources/errors**: `use { }` for closeables; no silently swallowed
  exceptions; meaningful error messages.

### B. Compose Multiplatform best practices
- **State hoisting**: composables are stateless where possible; state lives in a
  state holder / ViewModel and is passed down; events flow up via lambdas.
- **Recomposition**: parameters are stable — annotate value holders `@Immutable`/
  `@Stable`; use `kotlinx.collections.immutable` (`ImmutableList`) for collection
  params instead of `List`/`Set`; avoid passing unstable lambdas/objects.
- **State APIs**: `remember`/`rememberSaveable` used correctly; `derivedStateOf`
  for derived values; no expensive work in the composition phase.
- **Side effects**: `LaunchedEffect`/`DisposableEffect`/`SideEffect`/
  `rememberCoroutineScope` with **correct keys**; no side effects run directly
  in the composable body.
- **Modifier contract**: a single `modifier: Modifier = Modifier` param, first
  optional param, applied to the root and not consumed internally; correct
  modifier order.
- **Lists**: `LazyColumn`/`LazyRow` items have stable `key`s.
- **Theming**: `MaterialTheme` tokens for color/typography/shape/spacing — no
  hardcoded colors or dp values.
- **Multiplatform purity**: `commonMain` stays platform-agnostic — no
  Android/iOS/JVM/JS specifics leaking in; platform differences go through
  `expect`/`actual`. Resources via Compose Multiplatform resources, not
  platform APIs. `CompositionLocal` used only where prop-drilling is genuinely
  unwieldy.

### C. Spelling
- Check **comments, KDoc, user-facing string literals, and identifiers**
  (class/function/variable names) for misspellings and typos.
- Report each with the misspelling, the suggested correction, and `path:line`.
- Ignore domain terms, acronyms, and intentional abbreviations.

### D. Refactoring & maintainability
- Long functions or composables that should be split; deeply nested logic that
  guard clauses / early returns would flatten.
- Duplicated logic that should be extracted; magic numbers/strings that should be
  named constants.
- Mixed concerns (UI + state + business logic in one place) that should be
  separated; weak or missing abstractions; unclear names.
- Complex conditionals that could become `when`/sealed dispatch or be simplified.
- For each suggestion, state the concrete benefit (readability, testability,
  reduced recomposition, reuse) — not just "this could be cleaner".

### E. Team rules
Apply every rule that fits the MR and cite its ID (E1.a, E4.c…) in each finding.

**E1. Scope and decisions**
- a. Every behavior change is asked for by the ticket. Anything else is
  "extra" and must be listed in the MR description with a reason.
- b. No product/UX decision taken by the author alone (casing, what a button
  opens, cancel or redirect, which color a state uses). The MR says who
  decided and where; tests don't encode an undecided choice as a requirement.
- c. Risk zones (auth/session, payments, NFC/cards, wallet/titles): if the MR
  touches one, every E4 rule applies with no shortcuts.

**E2. Entry and exit paths**
- a. Every entry path to the changed logic is covered: all callers (grep
  them), all navigation routes, normal *and* session-expired login, button
  *and* automatic path. All of them go through one guarded function.
- b. Every exit path is handled: success, back, cancel, error dismissed,
  logout, user change, screen recreation, process death.
- c. Assumptions the fix depends on (real data, backend response, library or
  keyboard behavior) are listed and verified, not guessed.

**E3. Code rules**
- a. Functions that must never do X check X themselves; no guard removed
  because "callers already filter".
- b. Reuse the existing source of truth (`isSelectable`, `remoteConfig.*`,
  validators, shared helpers) instead of re-deriving it. One formatter/helper
  per concept: no local copy (e.g. `Int.toUiPrice()`) next to a shared one
  (`priceFormatted()`), so two screens never format the same value differently.
- c. State restore (`SavedStateHandle`, snapshots, drafts) persists everything
  the next steps need, re-applies live values (remote config, permissions,
  session) instead of defaulting them to `false`, and each new state field has
  an explicit decision about the snapshot.
- d. Cleanup of drafts/files/sensitive data runs on every real exit and only
  there; never in `onCleared`; work that must outlive a screen runs in
  `sessionScope`, not `viewModelScope`; after a user change, an open screen
  never writes the previous user's data.
- e. Platform resources (NFC reader, camera, listeners) are released on every
  exit; an in-progress card write is never cancelled by navigation.
- f. Errors in risk zones are not just logged when that leaves a wrong state
  visible: retry/reconcile, or explain in a code comment and the MR why it is
  acceptable. Library exceptions are mapped to task errors.
- g. Screens showing data that can be deleted (login, sync, another user)
  observe it and close/clear when it disappears, including after process death.
- h. Input fields don't rewrite text on every keystroke unless product asked;
  prefer keyboard hints. `’` is treated like `'`. Optional fields use
  `common_label_optional`.
- i. Design-system changes keep the previous behavior unless the ticket says
  otherwise. For every changed size or padding formula, write the old → new values
  for each variant and these edge cases: multi-line label, font scale 1.5–2.0, long
  label, loading on/off. Every value that changes must be in `CHANGELOG.md` and must
  not contradict older entries (grep the CHANGELOG for the component name). If the
  MR description says "pendiente (para diseño)", report the design decision as an
  open question (E1.b).
- j. New or changed logs use `LogService`; never `LogWood`.
- k. No dead branches, unused helpers, `TODO(<current ticket>)` or stale
  comments.
- l. Code comments in English. No reformatting of unrelated files. New imports
  in sorted order (ktlint `import-ordering`), fixed only in touched files.

**E4. Tests**
- a. Every behavior the ticket asks for and every new branch (error, restore,
  guard, entry path) has a test.
- b. The MR says each new test was checked to fail with the production change
  reverted.
- c. Test data tells old and new behavior apart: the requested item is not the
  default one; every token/option involved has a distinct value (e.g. `brand`,
  `danger` and `default` colors all different); parsing tests include
  whitespace, empty, leading zeros and non-numeric input. Loops over `entries` of
  an enum feed each value the input it really gets (e.g. `ICON_ONLY` gets the icon
  size, not a text line height). No variant is tested with input it can never
  receive.
- d. `StateFlow`s built with `stateIn(WhileSubscribed)` are collected before
  asserting; never assert on `.value` without a subscriber.
- e. Wiring is tested, not only pure helpers: the ViewModel calls the use case
  with the right data. If it can't be built in a test, the decision is
  extracted into a pure class and tested. For Compose: a test of a pure helper
  only covers the composable if the call site just passes values through. If the
  fix depends on how the composable uses it (modifier order, `heightIn` +
  `padding`, which slots it hides), add a Compose UI test. If the module can't run
  UI tests, the test file must say which wiring is left untested.
- f. "It's visual" is not a reason to skip a test: a data-driven UI decision
  (color, visibility, icon) is moved out of the `@Composable` into a plain
  function (e.g. `TextColors.priceColorFor(cents)`) and tested.
- g. Shared helpers are tested where they live, not only through a one-line
  wrapper that calls them.
- h. Concurrency/order guarantees are tested with the dispatcher production
  uses. No order assertions unless order is a requirement. Own fixtures, not
  real catalog entries. No unused test-support code.

**E5. MR description**
- a. Matches the diff and every commit exactly, including side changes
  (trimming, logging, analytics, design-system API changes).
- b. Has these sections: Descripción · Cómo se resuelve · Fuera del ticket
  (acordado) · Supuestos verificados · Plataformas afectadas · Tests ·
  Imágenes/Vídeos (evidence link) · Tipo de cambio · Tickets relacionados ·
  Pruebas manuales · Reviewers (`@david.molina @miguelangel.archilla`).
- c. "Fuera del ticket (acordado)": one or two lines per extra change saying
  what and why; who agreed and where once someone does; never claims an
  agreement that didn't happen. "N/A" if none.
- d. Plataformas afectadas: shared code changed ⇒ says what changes on each
  platform; never "no changes" for a platform that runs the shared code.
- e. "Tested on Android/iOS" and manual tests are ticked only if really done.
  Pending ones have exact steps, one line per case with its platform
  `(Android|iOS|Android/iOS)`, including "No conservar actividades" when
  lifecycle is involved.

**E6. Branch hygiene**
- a. The target branch is merged into the source branch, and the result
  compiles and passes the tests (a clean merge is not enough).
- b. Every commit and file belongs to the ticket: no version bumps, providers,
  dependencies, submodule pointers or files from other branches.
- c. A merge of another branch never changes a file in a way no ticket commit
  explains. A merge that keeps an older version of a file already changed on the
  target is a Blocker.

## Report format
Print exactly this structure as markdown:

```
# Code Review — MR !$ARGUMENTS: <title>

Reviewed commit: `<short sha>` (or "branch not checked out")

## Verdict
<1–3 sentences: overall quality and whether it looks ready to merge.>

## Findings
List each finding as a row, grouped by severity (Blocker, Major, Minor):

- <severity> [<category: Kotlin | Compose | Spelling | Refactor | Team Ex.y>] `path:line`
  <what's wrong> → <suggested fix>
  (For MR-level findings such as the description or branch hygiene, use
  `MR description` or `branch` instead of `path:line`.)

## Open questions
<Decisions someone else must take (design, product, ticket scope), one line each
with `path:line` and who should answer. "None" if there are none.>

## Team rules
**Followed:** <rule IDs with one line of evidence each.>
**Not followed:** <rule IDs, what is missing, and the smallest fix.>
**Not verified:** <rules this read-only review can't check, e.g. E6.a compile
after merge, E5.e manual tests.>

## Kotlin & Compose Multiplatform
<Short prose summary of adherence to best practices, with the notable items.>

## Spelling
<Table or list of misspellings → corrections with locations. "None found" if clean.>

## Refactoring & maintainability
<The highest-value refactors, ordered by impact. Include brief before/after
sketches only where it clarifies the suggestion.>

## What's good
<Briefly call out things done well so the report isn't only negative.>
```

If there are no issues in a section, write "None found" rather than omitting it.
