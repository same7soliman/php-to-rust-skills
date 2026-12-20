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

Prefer a request-scoped application trace with placeholders. Use a dedicated, disposable local MySQL instance containing synthetic data. Capture one request from each implementation against identical starting snapshots. Keep traces outside the repository.

1. Record each executed statement once, in execution order. Save UTF-8 text with one statement per physical line. Encode embedded newlines as `\n` and double literal backslashes, as in MySQL batch output.
2. Use a per-request sequence number to export statements in execution order. If a trace cannot establish that order, repeat the case with instrumentation that can. Timestamps alone may tie.
3. If you already have a MySQL general log from an isolated test instance, keep only the request's `Query` and `Execute` entries. Exclude the capture session, unrelated activity and `Prepare` entries that would count a statement twice. Stop logging even if capture fails. Verify that `SELECT @@GLOBAL.general_log` returns `0` before retrying or reusing that instance. Discard the instance if you cannot confirm this. Never enable server-wide logging on a shared or production server for this check.
4. Compare the two local files. Check that the expected operation actually ran on each side before interpreting a match.

Use the same SQL mode on both sides. By default, the checker reads `"active"` as a MySQL string. If both captures use `ANSI_QUOTES`, pass `--ansi-quotes` to treat double quotes as identifier delimiters.

```sh
python3 checks/queries/check.py --ansi-quotes ../traces/php.sql ../traces/rust.sql
```

Keep the database connection ID with each event in the original trace. Verify that each write uses the connection that opened its transaction. The comparison files omit connection IDs, so a write on an autocommitting connection can still appear between `BEGIN` and `ROLLBACK`. [Check the stored state after rollback](../../guides/transactions.md) from a fresh connection.

## Read the result

| Line | What it usually means |
| --- | --- |
| `reads` with a higher count in Rust | One query per item where PHP loaded a list. |
| `reads` with a shape on one side only | A filter that the framework added. Eloquent's soft deletes add `deleted_at` and a tenancy scope adds the account column. Check the matching [global scopes](../../references/traps.md#models-and-configuration). |
| `order` without `for update` | Rust no longer makes concurrent writers wait as PHP did. Run the [race for the last seat](../../guides/transactions.md#race-for-the-last-seat). |
| `order` with writes in another order | A different lock order between tables, which can cause deadlocks under load. |
| `order` with `savepoint` | Check which writes the rollback undoes. The comparison keeps the name of each savepoint when it is created, released or rolled back to. Different naming conventions may need manual review. |

Investigate each difference. For example, a single conditional `UPDATE` may safely replace a locked read. Prove that with the concurrent test, then record the decision with its regression case.

## Limits

The checker uses text patterns to compare statement kind, schema-qualified table names, filtered column names and lock clauses. It reads past common `WITH` definitions to identify the outer operation. Writes, locking reads and transaction statements keep their order. Ordinary reads may arrive in any order.

The checker recognizes columns on either side of comparisons such as `id = ?` and `? = id`. For explicit joins it keeps the qualifier, so `orders.tenant_id` and `items.tenant_id` produce different results. Check alias changes manually. The checker does not resolve aliases or compare join conditions.

Each locking clause keeps its mode, `OF` targets and wait policy. For example, changing `FOR UPDATE OF stock` to `FOR UPDATE OF orders` changes the result even if both tables appear in the join.

Use simple identifiers with MySQL backticks where needed. Prefer placeholders or single quotes for values. Ambiguous quoting modes, complex multi-table writes, unusual identifiers and stored routines need separate review.

Values, ordinary comments, selected columns, `SET` columns, sorting, limits and session setup are outside the comparison. The checker pools names across subqueries, folds identifiers to lowercase and cannot establish semantic equivalence.

Exit code **0** means the shapes matched, **1** indicates differences, and **2** means the inputs could not be compared, including unsupported `WITH` forms. Compare values through the stored state and check session settings separately with [Match the session](../../references/traps.md#match-the-session).
