# Test a PHP API against its Rust port

Start with a business outcome you can check independently. A matching response can hide a missing write. Two matching implementations can also violate the same rule.

## Try the comparator offline

Run from the repository root with Python 3.9+.

```sh
python3 scripts/twin.py --demo
```

Two sample responses return HTTP 200. PHP supplies an empty array and Rust supplies an object. The demo succeeds when it detects the type difference and then accepts the corrected Rust response. It sends no traffic.

## Establish a trustworthy baseline

Follow [the setup and inventory guide](start.md) before recording cases. Keep the inventory and test results together so an untested route stays visible.

1. **Identify both builds.** Record the PHP revision, runtime version, extensions, active settings, schema version and Rust revision. Confirm the candidate route reaches a Rust handler. A PHP fallback can make every case pass.
2. **Check the environment.** Compare time zones, encodings, collation, feature flags and request limits. Change one setting per experiment. If a request never reaches the handler, record which layer stopped it.
3. **Seed independent copies.** Give each side its own disposable database, queue, cache and file storage. Start with identical synthetic data. Compare counts, representative values and relationships before the first request. Keep background workers stopped until their test starts.
4. **Verify the test itself.** Inspect one known successful response and its saved state. Introduce one deliberate discrepancy in a disposable fixture and confirm that the relevant assertion fails. A query returning zero rows can mean the fixture was empty.

## Work through one order

Suppose a successful order debits a prepaid balance exactly once. Repeating the same order reference returns the existing order. These are the rules for this synthetic example. Substitute the rules of the API you are porting.

| Step | Tenant A | Tenant B |
| --- | --- | --- |
| Seed | 5,000 cents, no orders | 7,000 cents, one existing order |
| A buys two mugs at 1,250 cents each | 2,500 cents left, one order for 2,500 cents, one debit | Balance and original order unchanged |
| A repeats the same order reference | Same order ID, one debit in total | Still unchanged |
| Both list their orders | One new order for two mugs | Only the original order |

Use distinct item names in the two histories. Alternate A, B, A without clearing the cache. Assert each list's actual contents, stored amounts, debit count and unchanged timestamps on the untouched rows. Equal row counts alone would miss a swapped result. Check any queued receipt separately and verify that a retry produces the expected final outcome.

Run the same scenario from a clean snapshot and then after a sequence of earlier requests. When a failure disappears on replay, preserve the preceding requests, fixture seed and clock settings. A clean restart can erase the evidence.

## Choose cases that expose differences

| Area | Cases to keep |
| --- | --- |
| Input and output | Missing field, explicit `null`, empty string, whitespace, `[]`, `{}`, number, numeric string and a list in place of text |
| Lists and filters | Empty result, tied sort keys, last page, next page and each supported sort direction |
| Money and identifiers | Exact integer amounts, rounding boundaries, zero and IDs above `2^53`. Keep the original integer representation throughout the test. |
| Size and batching | At a limit of N, test `N - 1`, `N` and `N + 1`. Include a malformed second item after a valid first item and inspect partial writes. |
| Dates and scheduling | Past, exactly due, future, local midnight, UTC midnight and year rollover. Seed unchanged rows with fixed dates well outside the run. |
| Files and exports | Empty file, quoted delimiter, mixed line endings and a filename that disagrees with the content. Check the saved bytes and any reported error. |

### Generate multilingual text offline

This Python example builds two labels from Unicode code points. The first includes Arabic vowel marks. The second joins two emoji with a zero-width joiner. It checks the JSON round trip and reports lengths without depending on terminal fonts.

```python
import json

samples = {
    "Arabic with vowel marks": [0x0642, 0x064E, 0x0647, 0x0652, 0x0648, 0x064E, 0x0629],
    "Joined emoji": [0x1F469, 0x200D, 0x1F4BB],
}

for name, points in samples.items():
    label = "".join(chr(point) for point in points)
    body = json.dumps({"label": label}, ensure_ascii=False).encode("utf-8")
    restored = json.loads(body)["label"]
    assert list(map(ord, restored)) == points
    print(name, len(label), "code points,", len(label.encode("utf-8")), "bytes")
```

Expect 7 code points and 14 bytes for the first label, 3 and 11 for the second. Add the generated labels to a request, then compare the response, stored value and export. Check which unit the application's length rule uses. A single visible symbol can span several code points and bytes.

## Compare local services

Start both services on separate loopback ports. Generate a response-only plan.

```sh
python3 scripts/twin.py --example > plan.json
```

The plan contains one `GET /api/orders` named `list` for ports 18080 and 18081. Edit the URLs and path to match your test services. Even a GET can update state in the application.

```sh
python3 scripts/twin.py plan.json --only '^list$'
```

- **Selection.** `--only` searches request names with a regular expression, falling back to the path for unnamed cases. Include a successful reference case alongside expected errors.
- **Requests.** Add `method`, `headers`, a JSON `body` or a text `form` per case. The top-level `timeout` defaults to 60 seconds. Top-level headers apply to all requests unless overridden.
- **Output.** `DIFF` identifies a changed field or status. Add `--values` for excerpts with synthetic data. Inspect PHP status counts and skipped requests. Outside local or private networks the tool limits traffic to sequential GETs at one per second. Keep this workflow local. A skipped case earns no coverage.
- **Exit codes.** A match returns 0 and a detected difference normally returns 1. An empty selection, no requests sent, a connection error, unequal starting rows or no PHP 2xx response returns 2. Investigate every nonzero result.

## Check writes and races

```sh
python3 scripts/twin.py --example-db > orders.json
```

Adapt the sample queries, request bodies and database commands before running `python3 scripts/twin.py orders.json`. This plan creates orders. Its commands assume two local MySQL containers. Each `db` array specifies a program and arguments that read SQL on stdin and return a header plus tab-separated rows. Use only plans you trust.

| Mode | What the checker compares | What needs a separate test |
| --- | --- | --- |
| Sequential GET or HEAD | Status, selected headers and response body | Writes or background work caused by the read |
| Sequential write | The same response checks, plus configured `rows` and `never` queries | Unlisted tables, queue events, files, cache changes and later worker effects |
| Concurrent `times` with `never` | Queries that must return zero rows on each side | Status counts are informational. Response pairs and final row equality are unchecked. |
| Concurrent `times` without `never` | HTTP status counts only | Headers, bodies, database changes and all other effects |

**Sequential checks.** The checker compares configured `rows` before the run and after each sequential write. Order by stable keys with a unique tie-breaker. Sorting by a generated timestamp can shuffle otherwise identical rows. Keep a separate state diff so a long response diff cannot hide it.

**Race checks.** `times` repeats one request concurrently within each service. The winning request may differ. For the order example, start with fresh fixtures, repeat A's order five times and check that exactly one order and one debit exist, A has 2,500 cents and B is unchanged. A duplicate-only query will also pass when nothing was saved. Test the `never` queries against both a missing order and a duplicated one. Use a separate harness for races between different operations, such as creation and cancellation.

## Check what happens after the response

- **Real code, controlled dependencies.** Exercise the application's normal client, serializer and error handling against a local fake. Record actual payloads. Cover success, rejection, delayed completion and interrupted work. For a timeout case, keep the fake open past the client's deadline and measure elapsed time with a monotonic clock. If a dependency cannot be isolated, leave that path untested and say so.
- **Worker effects.** Capture the queued item before running the worker. Check its final state after a retry. Avoid creating files or queues in setup when their creation is part of the behavior under test. Check cache keys, values and expiry ranges. For generated filenames, correlate each response with its row and stored bytes.
- **Representative load.** Match realistic distributions of tenant sizes, history depth, payload lengths and repeated requests using generated data. Include a long mixed run. Measure acceptance and completion separately. Compare cold and warm runs on equal resources, alternate run order and report multiple samples. A single-process development server or an instant fake can distort throughput.
- **Slow runs.** Look for time spent waiting on a queue, database locks, connection pools or file operations before changing settings. Change one variable, repeat the same workload and report the effect.

## Preserve useful evidence

Keep the input, original PHP response, expected business outcome, state snapshots and test command together. Record when and from which revisions they were produced. Check recordings for empty files, missing cases and unexpected changes before replacing a baseline. Reset disposable copies between independent runs. Preserve pre-existing files and remove only artifacts that the test created.

Review what the comparator normalizes. Default header checks cover `Content-Type`, `Location` and `Allow`. Set `compare_headers` for other client-visible headers. The checker normalizes self-links, checks JSON key order and can flag different byte encodings of equal values. Consistent UUID pairs, configured `ids` and timestamps close to the current time can compare equal. Check exact references and time boundaries independently.

For an intentional difference, record the exact case and field, observed PHP value, required Rust value, rationale and decision. Assert the Rust value and keep neighboring fields under comparison. An exception for one field must never hide changes in its siblings or in a step served by PHP.

When the PHP revision changes, regenerate the inventory and rerun affected cases. Report missing, skipped, stale and fallback cases separately from passing comparisons. [Check recorded coverage](../checks/coverage/README.md) against the declared inventory.

