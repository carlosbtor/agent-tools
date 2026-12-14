---
name: review-ipay-mr
user-invocable: true
description: Review a GitLab MR of YoPago v2 (iPay, full-stack Next.js App Router + Prisma/PostgreSQL) locally against Next.js, back-end/API, database and code-hygiene checklists, and print a report (read-only, posts nothing back)
argument-hint: <mr-iid>
allowed-tools: Bash(glab mr diff:*), Bash(glab mr view:*), Read, Grep, Glob
---

You are reviewing GitLab merge request **!$ARGUMENTS** for YoPago v2 (iPay).
This is a **full-stack Next.js 16 (App Router) + React 19 + TypeScript 6 + MUI 9 +
Prisma 7 on PostgreSQL 17 + Better Auth + next-intl 4 + TanStack Query 5 +
react-hook-form + Zod 4** application. The back end lives in the same repo:
Server Components, Server Actions, Route Handlers (`src/app/api/**/route.ts`),
`features/*/queries.ts` and `src/lib`.
Project architecture and conventions live in `CLAUDE.md` and `CONTRIBUTING.md`.

## Rules

- This is a **read-only** review. **Never** run `glab mr comment`, `glab mr note`,
  `glab mr approve`, `glab mr merge`, or any command that writes to GitLab or git.
- Produce a **report only**, printed as your final output.
- Reference every finding by `path:line` so it can be located fast.
- Prioritise real problems over nitpicks. If something is fine, say so briefly
  rather than inventing issues.

## Steps

1. Read `CLAUDE.md` and `CONTRIBUTING.md` if not already in context so every check
   is grounded in the project's actual rules.
2. Run `glab mr view $ARGUMENTS` to read the title, description, and intent.
3. Run `glab mr diff $ARGUMENTS` to get the full diff.
4. For each changed file, `Read` the surrounding code (not just the diff hunk) so
   you understand context, call sites, and existing patterns. Use `Grep`/`Glob`
   to find related usages, shared helpers in `src/lib`, existing queries and
   actions, `prisma/schema.prisma`, recent migrations, and translation keys in
   `messages/{es,en}.json`.
5. Evaluate the changes against the checklists below.
6. Output the report in the exact format described under "Report format".

## Review checklists

### A. Next.js App Router best practices

- **Server first**: components are Server Components unless they need state,
  effects, browser APIs or event handlers. Flag `'use client'` placed high in the
  tree, and data fetched on the client (`useEffect` + `fetch`, `useQuery`) that a
  Server Component could read directly.
- **Data fetching**: reads go through `features/*/queries.ts` (`server-only`).
  Independent awaits run in parallel (`Promise.all`), not as waterfalls. No N+1
  queries in loops. Repeated reads in one request are deduplicated with
  `React.cache`.
- **Caching & revalidation**: mutations call `revalidatePath` / `revalidateTag`
  (or `redirect`) for every page that shows the changed data. Dynamic data is not
  accidentally cached, and static data is not forced dynamic without reason.
- **Rendering & streaming**: slow sections use `<Suspense>` or `loading.tsx`;
  routes that can fail have `error.tsx` / `not-found.tsx`; missing records call
  `notFound()` instead of rendering an empty page.
- **Routing & metadata**: `src/app/**` stays thin (routing only, composing
  features). Pages use `generateMetadata` with `getTranslations`. URLs come from
  `routes` in `@/lib/routes`, never hard-coded `'/admin/...'`. `params` and
  `searchParams` are awaited (they are Promises in Next 16) and parsed with a Zod
  schema using `.catch()` defaults, never cast with `as`.
- **Server / client boundary**: client code (`src/components/`, `src/hooks/`,
  `src/features/*/components/`) never imports `@/lib/prisma`, `@/lib/auth` (type
  imports only), `@/generated/prisma/client`, or `queries.ts`. Enums come from
  `@/generated/prisma/enums`. Props crossing the boundary are serializable DTOs
  (`Decimal` → `number`, `Date` → `string`). Server Components never pass
  functions to MUI (`component={NextLink}`, `sx={(theme) => ...}`). Secrets stay
  in server-only env vars, never `NEXT_PUBLIC_*`.
- **Images, fonts & links**: `next/image` with sizes, `next/font`, `next/link`
  (or `LinkButton`) instead of raw `<img>`, `<link>` fonts or `<a>` for internal
  routes.

### B. Back-end: endpoints, Server Actions & services

- **Auth on every entry point**: `src/proxy.ts` is only optimistic. The first
  statement of every admin `page.tsx`, every exported Server Action and every
  protected Route Handler is `await requireAdmin()` (or the matching session
  check). Authorization checks ownership of the resource, not just login. Public
  sign-up stays disabled.
- **Input validation**: every Server Action and Route Handler validates body,
  params and query with the shared Zod schema (`features/*/schema.ts`) before
  touching the database. Never trust client-sent IDs, amounts, prices or roles;
  recompute them on the server.
- **Server Actions**: return `ActionResult` built with `success` / `failure` /
  `fieldError` / `zodFailure` from `@/lib/action-result`; never throw expected
  failures. Clients call them through TanStack Query's `useMutation`.
- **Route Handlers (REST)**: correct HTTP method per intent (`GET` has no side
  effects); correct status codes (`400` validation, `401`/`403` auth, `404`
  missing, `409` conflict, `201` created); one consistent JSON error shape;
  `NextResponse.json` with explicit `status`. Prefer a Server Action unless the
  endpoint is called by an external client, webhook or a non-React consumer.
- **Error handling**: Prisma errors are mapped (`P2002` → field error / `409`,
  `P2025` → `notFound` / `404`); anything else is logged once with context and
  returned as `unexpected` / `500` without leaking stack traces, SQL or internal
  IDs to the client.
- **Payments & idempotency**: payment and transaction endpoints are idempotent
  (safe on retry or double submit), validate state transitions explicitly
  (exhaustive `switch` on status), use `Decimal` for money (never `number`
  arithmetic on amounts), and verify the signature/origin of external callbacks.
- **Service layer**: business rules live in `features/*` or `src/lib`, not inline
  in `page.tsx` or `route.ts`. Handlers stay thin: parse → authorize → call
  service → map result. No duplicated query or business logic across actions and
  handlers.
- **Security**: uploads validate real file types from magic bytes
  (`detectImageExtension`), never browser MIME types, and stored URLs match a
  strict pattern in the schema. No raw SQL built from user input (`$queryRaw`
  only with tagged templates). No customer personal data in seeds, fixtures,
  examples, or logs.

### C. Database design & Prisma

- **Normalization**: tables are at least in 3NF. No repeated groups or
  comma-separated lists in a column, no duplicated data that can drift (e.g. a
  partner name copied into transactions), no derived values stored without a
  reason. Lookup/enum values use a Prisma `enum` or a reference table, not free
  strings. Denormalization is only accepted when justified (e.g. snapshotting an
  amount at payment time).
- **Keys & constraints**: every model has a primary key; relations use foreign
  keys with an explicit `onDelete` / `onUpdate` that matches the domain (no
  accidental `Cascade` on financial records); business uniqueness is enforced
  with `@unique` / `@@unique`, not only in code; required fields are non-nullable.
- **Indexes**: columns used in `where`, `orderBy`, joins and foreign keys have an
  `@@index`. Flag missing indexes on new filters and redundant ones.
- **Types**: money is `Decimal` with explicit precision (`@db.Decimal(p, s)`),
  date-only values use `@db.Date` with `DateOnly` (`YYYY-MM-DD`) via
  `@/lib/dates`, timestamps have `createdAt` / `updatedAt`, strings have a sane
  `@db.VarChar(n)` where length is bounded.
- **Naming**: models `PascalCase` singular, fields `camelCase`, mapped to
  `snake_case` tables/columns with `@@map` / `@map` if the project does so;
  consistent with existing models.
- **Migrations**: any `prisma/schema.prisma` change is paired with a committed
  migration (`pnpm db:migrate`). Migrations are safe on existing data (new
  non-null columns have a default or a backfill, renames are not drop + add,
  destructive steps are called out). Never edit an already-applied migration.
- **Queries**: `select` only the fields needed (no over-fetching relations);
  paginate list queries; multi-step writes that must succeed together use
  `prisma.$transaction`; no queries inside loops when `in` / `include` works.

### D. TypeScript & code hygiene

- **Type safety**: no `any`, no `!` non-null assertions, no `// @ts-ignore`, no
  unsafe `as` casts. Handle `undefined` from indexing (`noUncheckedIndexedAccess`);
  exhaustive `switch`; no floating or misused promises; inline `type` imports.
- **Comments**: comments only where they add something the code cannot say
  (why, a constraint, a non-obvious decision), and at most a few short lines.
  Flag comments that restate the code, JSDoc that repeats the signature, long
  explanatory blocks, section banners, commented-out code and open-ended `TODO`s.
  Flag `eslint-disable` without a `-- reason`.
- **Layering & naming**: code lives in the right folder (`src/app`,
  `src/features/<domain>/{schema,constants,queries,actions,components}`,
  `src/components/{ui,form,admin}`, `src/hooks`, `src/lib`, `src/theme`).
  `PascalCase.tsx`, `useThing.ts`, `kebab-case.ts`, named exports (default only
  for Next.js convention files), `@/` instead of deep `../../` imports.
- **Size & duplication**: files approaching 250 lines (`max-lines`) split; guard
  clauses instead of deep nesting; no nested ternaries or `else` after `return`;
  logic repeated 5+ lines extracted (jscpd); no magic strings or numbers; no dead
  exports or unused files (knip).

### E. UI, forms & i18n (lighter pass)

- Forms use `react-hook-form` + Zod resolver with `FormTextField`; URL state via
  `useSearchParamsUpdater`; reuse `SectionCard`, `NameAvatar`, `LinkButton`,
  `useDebouncedCallback`.
- MUI: per-component imports, `Grid size={{ xs, md }}`, `slotProps`, palette keys
  or `@/theme/tokens` (no hex literals outside `src/theme/`).
- No derived state synced via `useEffect`; stable `key`s; correct effect deps.
- Every added or changed key exists in **both** `messages/es.json` and
  `messages/en.json`; no hard-coded user-facing text; Zod messages are
  `validation.*` keys. Flag misspellings in strings, comments and identifiers
  (ignore domain terms like `NIT`, `YoPago`, `WsIpay`).

## Report format

Print exactly this structure as markdown:

```
# Code Review — MR !$ARGUMENTS: <title>

## Verdict
<1–3 sentences: overall quality and whether it looks ready to merge.>

## Findings
List each finding as a row, grouped by severity (Blocker, Major, Minor):

- <severity> [<category: Next.js | Back-end/API | Database | Security/Auth | TypeScript | Comments | UI/i18n | Spelling>] `path:line`
  <what's wrong> → <suggested fix>

## Next.js
<Short prose summary of App Router usage: server/client split, data fetching,
caching, routing.>

## Back-end & endpoints
<Short prose summary of Server Actions, Route Handlers, validation, auth, error
handling and service layering.>

## Database
<Short prose summary of schema design, normalization, constraints, indexes,
migrations and query efficiency. "No database changes" if none.>

## Code hygiene
<Type safety, comments, naming, duplication and file size, with the notable items.>

## Spelling
<Misspellings → corrections with locations. "None found" if clean.>

## What's good
<Briefly call out things done well so the report isn't only negative.>
```

If there are no issues in a section, write "None found" rather than omitting it.
