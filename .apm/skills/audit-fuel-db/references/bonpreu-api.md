# Project: bonpreu-api (alvicws, Bonpreu/Smartfuel middleware)

- Credentials file: `~/.config/bonpreu-api/db-pro.cnf` (override with `DBQ_CNF`)
- Query log: `~/.local/state/bonpreu-api/dbq.log`
- Server: MySQL 5.7 on RDS. No CTEs (`WITH`), window functions or `EXPLAIN FORMAT=TREE`.

## Log tables

| Table | What it holds | Columns | Indexes |
|---|---|---|---|
| `supply_transaction_states` | Every request/response exchanged with ALVIC for a fuel supply. **Huge** (~29M rows). | `id_supply_transaction_states` (PK, auto-increment), `id_supply_transactions`, `state`, `request`, `response`, `request_insert`, `response_insert` | `PRIMARY`, `idx_sts_supply` (`id_supply_transactions`) |
| `transactions` | Older per-user transaction log (`startSupply`, `prePay`, `pay`, `tokenRequest`...). | `id_transaction` (PK), `id_users`, `state`, `request`, `response`, `insert` | `PRIMARY`, `fk_transactions_users1_idx` (`id_users`) |
| `transaction_states` | Mentioned as a log table, but not present in every environment. Check with `SHOW TABLES LIKE 'transaction_states'` before querying it. | | |

- Not indexed: `supply_transaction_states`.`request_insert`/`response_insert` and `transactions`.`insert`.
- `pk-at` defaults: `supply_transaction_states` uses `request_insert` and `transactions` uses `insert`.

## Other tables you will meet

- `supply_transactions`: one row per supply, parent of `supply_transaction_states`.
  - The PK `id_supply_transactions` is a VARCHAR.
  - The user column is `id_user` (singular), indexed.
  - The dates are `insert`/`update`.
- `users`: the PK is `id_users`.
  - An `email` index (`idx_users_email`) exists only if `database/2026-10-12_indexes_and_foreign_keys.sql` was run in production; check with `dbq schema users`.
  - Duplicate emails exist, so one email can map to several `id_users`.

`docs/alvicws.sql` is outdated: for example, it still names `datetime` instead of `request_insert`.

## Personal data

These tables hold customer personal data:
- `users`: names, emails, phones, birth date, password hash, OpenID ids.
- `sessions`.
- `credit_cards` / `loyalty_cards`: card owners, numbers and payment tokens.
- `vehicle`: license plates.
- the `request`/`response` columns of the log tables: OpenID/Keycloak tokens, card tokens, plates, emails.

## Code that writes the rows

- `Monitor/SupplyMonitor` tracks in-flight supplies.
- The `pendingTransaction:*` / `pendingTransactionElectric:check` console commands.
- `Service/ServiceBridge` handles the ALVIC API calls.
- The `Repository/` classes handle users, devices and AddonPayments.

## Fix scripts (`database/`)

- **Naming:** `database/YYYY-MM-DD_<what>.sql`.
- **Structure:** start with a read-only "STEP 0" pre-check section for a human to review before the rest.
- **How they run:** a human runs them by hand against MySQL 5.7 / RDS. There is no migration tool.
- DDL on `supply_transaction_states` must be online and run off-peak.
