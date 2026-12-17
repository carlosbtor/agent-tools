# Project: scatfuel-api (SmartFuel, ALVIC MO2O middleware)

- Credentials file: `~/.config/scatfuel-api/db-pro.cnf` (override with `DBQ_CNF`)
- Query log: `~/.local/state/scatfuel-api/dbq.log`
- Server: **MySQL 8.0** (CLAUDE.md and `docs/` still say 5.7; production is 8)

## MySQL 8 notes

- **Allowed:** CTEs (`WITH ... SELECT`), window functions and `EXPLAIN FORMAT=TREE`.
- **Not allowed:** `EXPLAIN ANALYZE`, because it runs the query.
- **Row counts:** `table_rows` and index cardinality in `information_schema` (shown by `dbq schema`) are cached for up to 24h (`information_schema_stats_expiry`). Treat them as rough estimates.
- **Locking reads** are `FOR SHARE` / `FOR UPDATE [NOWAIT | SKIP LOCKED]`. Never use them; dbq rejects them.
- **Authentication:** the default plugin is `caching_sha2_password`. Over TLS it works directly. Without TLS (`skip-ssl`), dbq uses the `cryptography` package that PyMySQL's `rsa` extra installs.
- **Fix scripts:** online DDL (`ALGORITHM=INSTANT` / `INPLACE`, `LOCK=NONE`) is available. Prefer `INSTANT` for adding columns.

Production row counts and index names are documented nowhere. The indexes below come from `docs/alvicws.sql` and `database/*.sql`. Confirm them with `dbq schema <table>` before relying on them.

## Log tables

| Table | What it holds | Columns (as the code writes them) | Indexes |
|---|---|---|---|
| `supply_transaction_states` | Every request/response exchanged with ALVIC for a fuel supply (`Service/RequestResponseServiceLogger`). **Huge.** | `id_supply_transaction_states` (PK, auto-increment), `id_supply_transactions`, `state`, `request`, `response`, `request_insert`, `response_insert` | `PRIMARY`, index on `id_supply_transactions` |
| `transactions` | Per-user transaction log (`startSupply`, `prePay`, `pay`, `tokenRequest`...), from `Util/Transactions`. | `id_transaction` (PK), `id_users`, `state`, `request`, `response`, `insert` | `PRIMARY`, `fk_transactions_users1_idx` (`id_users`) |
| `transaction_state` | Current state of each user transaction. The name is singular; there is no `transaction_states` table here. | `id_transaction_state` (PK), `state`, `id_users`, `xtra_data` (ids only, e.g. `idCard`), `insert`, `update` | `PRIMARY`, `fk_transactions_user1_idx` (`id_users`) |
| `outbox` | Events waiting to be relayed to Redis (`supply.started`, notifications). `payload` is JSON. | `id` (PK), `event_id`, `stream`, `payload`, `created_at`, `published_at`, `attempts` | `PRIMARY`, `uq_event` (`event_id`), `ix_unpublished` (`published_at`, `id`) |

- The date columns (`request_insert`, `insert`, `created_at`) are probably not indexed.
- `pk-at` defaults for all four tables are in the `dbq` settings block.
- `docs/alvicws.sql` is outdated: for example, it names `datetime`/`updatetime` where the code writes `request_insert`/`response_insert`.

## Other tables you will meet

- `supply_transactions`: one row per supply, parent of `supply_transaction_states`.
- `supply_transaction_checks`: LPR plate check of a supply.
  - One row per verified supply, PK `id_supply_transactions`.
  - Status column `plate_check_status` (`PENDING`/`OK`/`MISMATCH`/`UNAVAILABLE`), indexed by `ix_plate_check`.
- `fleets` / `fleet_users`: taxi fleets and their members (`user_id`, `fleet_id`, both indexed).

## Personal data

These tables hold customer personal data:
- `users` and `users_cm` (CMS users): names, emails, phones, password hashes.
- `credit_cards` / `loyalty_cards`: owner, number, payment tokens.
- `vehicle` and `supply_transaction_checks` (`plate_expected`, `plate_detected`): license plates.
- `user_devices`: Firebase tokens.
- `sessions`.
- the `request`/`response` columns of the log tables, and `outbox`.`payload`.

## Code that writes the rows

- `Service/RequestResponseServiceLogger` writes `supply_transaction_states`.
- `Util/Transactions` writes `transactions` and `transaction_state`.
- `Repository/SupplyRepository` writes `supply_transaction_checks`.
- `Repository/OutboxRepository` and `Service/OutboxRelay` handle the outbox.
- The `pendingTransaction:check`, `pendingTransactionV2:check` and `CheckUnackTransactions` console commands.
- `Service/ServiceBridge` handles the ALVIC API calls.

## Fix scripts (`database/`)

- **Naming:** descriptive, e.g. `database/<what>.sql`. There is no date prefix convention here.
- **Structure:** start with a read-only pre-check section (the `SELECT`s that show the current state), then the change, then its rollback.
- **How they run:** a human runs them by hand. There is no migration tool.
