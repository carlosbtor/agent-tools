# Project: smartfuel-api (dfr-smartfuel-api-mngr, ALVIC MO2O middleware)

- Credentials file: `~/.config/smartfuel-api/db-pro.cnf` (override with `DBQ_CNF`)
- Query log: `~/.local/state/smartfuel-api/dbq.log`
- Server: MySQL 5.7, as in bonpreu-api. No CTEs (`WITH`), window functions or `EXPLAIN FORMAT=TREE`.

Production row counts and index names are documented nowhere. The indexes below come from `docs/alvicws.sql`. Confirm them with `dbq schema <table>` before relying on them.

## Log tables

| Table | What it holds | Columns (as the code writes them) | Indexes |
|---|---|---|---|
| `supply_transaction_states` | Every request/response exchanged with ALVIC for a fuel supply (`Service/RequestResponseServiceLogger`). **Huge.** | `id_supply_transaction_states` (PK, auto-increment), `id_supply_transactions`, `state`, `request`, `response`, `request_insert`, `response_insert` | `PRIMARY`, `fk_supply_transaction_states_1_idx` (`id_supply_transactions`) |
| `transactions` | Per-user transaction log (`startSupply`, `prePay`, `pay`, `tokenRequest`...), from `Util/Transactions`. | `id_transaction` (PK), `id_users`, `state`, `request`, `response`, `insert` | `PRIMARY`, `fk_transactions_users1_idx` (`id_users`) |
| `transaction_state` | Current state of each user transaction, also used as the Redsys order id. The name is singular; there is no `transaction_states` table here. | `id_transaction_state` (PK), `state`, `id_users`, `xtra_data`, `insert`, `update` | `PRIMARY`, `fk_transactions_user1_idx` (`id_users`) |

- The date columns (`request_insert`, `insert`) are probably not indexed.
- `pk-at` defaults for these three tables are in the `dbq` settings block.
- `docs/alvicws.sql` is outdated: it names `datetime`/`updatetime` where the code writes `request_insert`/`response_insert`.
- `Controller/Tokenizer` inserts into `transaction_state` with an `id_user` column, while `Util/Transactions` uses `id_users`. Check the live column with `dbq schema transaction_state`.

## Other tables you will meet

- `supply_transactions`: one row per supply, parent of `supply_transaction_states`.
  - The PK `id_supply_transactions` is a VARCHAR.
  - The user column is `id_user` (singular), indexed; `id_station`, `id_card` and `id_vehicle` are indexed too.
  - The dates are `insert`/`update`.
- `users`: the PK is `id_users`. `users_cm` holds the CMS users.

## Personal data

These tables hold customer personal data:
- `users` and `users_cm` (CMS users): names, emails, phones, birth date, password hashes.
- `sessions`.
- `credit_cards` / `loyalty_cards`: owner, number, payment tokens.
- `vehicle`: license plates.
- `user_devices`: Firebase tokens.
- the `request`/`response` columns of the log tables, and `transaction_state`.`xtra_data`.

## Code that writes the rows

- `Service/RequestResponseServiceLogger` writes `supply_transaction_states`.
- `Util/Transactions` writes `transactions` and `transaction_state`.
- `Controller/Tokenizer` and `Util/PaymentGateway/Redsys` create `transaction_state` rows for Redsys orders; `Controller/TpvOnlineNotifications` reads them back.
- `Monitor/SupplyMonitor` tracks in-flight supplies.
- The `pendingTransaction:check`, `pendingTransactionV2:check` and `pendingTransaction:unack` console commands.
- The `Repository/` classes handle users, devices and AddonPayments.

All paths are under `src/MO2O/Alvic/`.

## Fix scripts (`database/`)

- **Naming:** no convention yet (only `database/create_user_devices.sql` exists). Use `database/YYYY-MM-DD_<what>.sql`.
- **Structure:** start with a read-only pre-check section (the `SELECT`s that show the current state), then the change, then its rollback.
- **How they run:** a human runs them by hand. There is no migration tool.
- DDL on `supply_transaction_states` must run off-peak.
