# Did Rust send the same statements?

Two services can return the same JSON and leave the same rows while Rust skips a soft-delete filter, loads labels one item at a time, or updates stock without the row locks PHP took. With small fixtures the results still match. This checker compares the statements one request sent to the database by their shape: kind, tables, the columns compared in `WHERE`, and the lock clause.

## Try the sample

Use Python 3.9+ from the repository root.

```sh
python3 checks/queries/check.py --demo
python3 checks/queries/check.py checks/queries/fixtures/php.sql checks/queries/fixtures/rust.sql
```

The second command compares a [PHP request](fixtures/php.sql) with [a Rust version that drifted](fixtures/rust.sql) and exits with code `1`.

```text
PHP 11 statements, Rust 12 (session setup left out: PHP 0, Rust 1)
DIFF  reads  select labels [item_id]: PHP 1, Rust 3
DIFF  reads  select shelves [account_id, deleted_at, id]: PHP 1, Rust 0
DIFF  reads  select shelves [account_id, id]: PHP 0, Rust 1
DIFF  order  PHP #2 missing in Rust: select stock [shelf_id, sku] for update
...
9 differences
```

[The corrected version](fixtures/rust-fixed.sql) uses other values, no backticks, `BEGIN` and a statement split over lines, and matches.

## Capture one request

Use a disposable MySQL server with the same starting snapshot for each side. The log is global and records values, so nothing else may use the server during a capture. Never enable it on a shared or production server, and keep the files out of the repository.

```sh
sql() { mysql --host=127.0.0.1 --port=13306 --user=root --password="$TEST_DB_PASSWORD" \
  --batch --skip-column-names "$@"; }
sql -e "SET GLOBAL log_output = 'TABLE'; SET GLOBAL general_log = 'ON'; TRUNCATE mysql.general_log;"
# Send the request to PHP once.
sql -e "SELECT CONVERT(argument USING utf8mb4) FROM mysql.general_log
        WHERE command_type IN ('Query', 'Execute') AND thread_id <> CONNECTION_ID();
        SET GLOBAL general_log = 'OFF';" > php.local.sql
```

Restore the snapshot and repeat for Rust into `rust.local.sql`, then compare both files. `Execute` rows hold the statement with its values. `Prepare` rows repeat it with placeholders and would count it twice. The rows come back in the order they were written. Sorting by `event_time` can swap statements logged in the same microsecond.

These steps were checked on MySQL 8.4 with PDO in both prepare modes: server-side, which Laravel's connector selects by default, and emulated. A log written by the application also works if it holds one statement per line.

## Read the result

| Line | What it usually means |
| --- | --- |
| `reads` with a higher count in Rust | One query per item where PHP loaded a list. |
| `reads` with a shape on one side only | A filter that the framework added. Eloquent's soft deletes add `deleted_at` and a tenancy scope adds the account column. Check the matching [global scopes](../../references/traps.md#models-and-configuration). |
| `order` without `for update` | Rust no longer makes concurrent writers wait as PHP did. Run the [race for the last seat](../../guides/transactions.md#race-for-the-last-seat). |
| `order` with writes in another order | A different lock order between tables, which can cause deadlocks under load. |
| `order` with `savepoint` | PHP nested a transaction. Laravel uses savepoints for nested transactions. |

A difference is a question, not a verdict. A single conditional `UPDATE` can safely replace a locked read. Prove that with the concurrent test, then record the decision with its regression case.

## Limits

This is a text heuristic, not a SQL parser. It compares the statement kind, tables after `FROM`, `JOIN`, `INTO` and `UPDATE`, columns compared after the first `WHERE`, and the lock clause. Values, selected columns, `SET` columns, sorting, limits and session setup (`SET`, `SHOW`, `USE`, `@@` reads) are left out. Compare values through the stored state, and compare session settings once as described in [Match the session](../../references/traps.md#match-the-session). Reads may come in any order. Writes, locking reads and transaction statements must keep theirs.
