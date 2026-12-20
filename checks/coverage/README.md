# Which parts of the PHP service have a tested Rust replacement?

A request can return the right answer because the new service forwarded it to PHP. The coverage checker counts a unit only when Rust handled the candidate run, the comparison used the declared PHP source revision, and every required case passed.

## Try the two sample runs

Use Python 3.9+ from the repository root. The checker reads local JSON files with the standard library.

```sh
python3 checks/coverage/check.py --demo
```

The [inventory](fixtures/inventory.json) lists two API routes, a CLI command, a queue worker and a scheduled job. The [complete results](fixtures/complete.json) cover all five. The [incomplete results](fixtures/gaps.json) cover one. Demo mode succeeds only when it recognizes both outcomes and the six expected gaps.

To see how an incomplete run fails a build, run the same files directly. This command exits with code `1`.

```sh
python3 checks/coverage/check.py checks/coverage/fixtures/inventory.json checks/coverage/fixtures/gaps.json
```

## Track your own migration

**1. Declare the scope before running tests.** Save the exact PHP source revision and a nonempty list of required cases for each unit in `inventory.json`. Use stable IDs that distinguish HTTP methods, CLI commands and background jobs.

```json
{
  "php_revision": "shop-42",
  "units": {
    "GET /items": ["in stock", "empty catalog"],
    "cli:quote": ["regular", "discount"]
  }
}
```

**2. Record what actually ran.** Export `evidence.json` from the comparison run. Record the revision of the PHP code tested, even when it differs from the inventory. Use `handler: "php"` if any required case fell back to PHP. Omit a unit if you cannot establish which implementation handled it.

```json
{
  "units": {
    "GET /items": {
      "php_revision": "shop-42",
      "handler": "rust",
      "cases": {"in stock": "pass", "empty catalog": "pass"}
    },
    "cli:quote": {
      "php_revision": "shop-41",
      "handler": "rust",
      "cases": {"regular": "pass", "discount": "pass"}
    }
  }
}
```

**3. Check the evidence.** Run this command from the repository root, adjusting the input paths as needed.

```sh
python3 checks/coverage/check.py inventory.json evidence.json
```

```text
STALE  cli:quote  |  tested shop-41, need shop-42
1/2 units covered at PHP revision shop-42
```

Rerun both quote cases against `shop-42` and export the new results. Changing a revision label without rerunning the tests would invalidate the evidence.

| Finding | Next action |
| --- | --- |
| `MISSING` | Run the missing unit or case and include its result. |
| `STALE` | Repeat the comparisons against the declared PHP revision. |
| `FALLBACK` | Route the candidate cases through Rust and verify the handler. |
| `FAILED` | Investigate the difference recorded as `fail` and rerun the comparison. |
| `SKIPPED` | Resolve the reason for `skip` and run that case. |

Exit code `0` means every declared unit earned coverage. Code `1` means coverage gaps. Code `2` means unreadable or invalid input, including duplicate keys, unknown units or cases, or an unsupported status. Names and revisions must match exactly.

The checker trusts the supplied records. It cannot discover omitted routes, verify that a handler ran, or judge test quality. Review the inventory against the PHP application and keep the comparison logs with the evidence.

## Run the tests

```sh
python3 -m unittest discover -s checks/coverage
```
