# Application policy checks

A catalog can return the same product ID in PHP and Rust while showing the French description to a Spanish reader. A status code misses that difference. This offline checker compares the outcomes you record against the behavior your team approved.

## Run the examples

From the repository root, using Python 3.9 or later, run

```sh
python3 checks/policies/check.py --demo
```

The demo checks eight [matching cases](fixtures/matches.json) and confirms that it catches eight [intentional differences](fixtures/drift.json). It uses only the Python standard library and local JSON files.

## Describe a behavior

Suppose two French reads come before the first Spanish read of the same item. The second French read should reuse the French entry. The Spanish read should fetch its own description. Save this synthetic example as `catalog.json`.

```json
{
  "version": 1,
  "cases": [
    {
      "id": "three-catalog-reads",
      "rule": "cache",
      "expected": {
        "outcomes": ["miss", "hit", "miss"],
        "sources": ["fr", "fr", "es"]
      },
      "observed": {
        "outcomes": ["miss", "hit", "hit"],
        "sources": ["fr", "fr", "fr"]
      }
    }
  ]
}
```

```sh
python3 checks/policies/check.py catalog.json
```

```text
DIFF  case 1 (cache): outcomes, sources
0 matched, 1 differed
```

This example exits with code 1. Change the final observed read to a `miss` from `es` and run it again. The checker should report one match and exit with code 0.

## Choose what to record

Use a unique, nonblank `id` per case. Put the listed fields in both `expected` and `observed`. Fields contain lists of nonblank strings except for the caller's HTTP status and result code. An empty list is valid for outcomes such as a deleted record with no remaining copies.

| Rule | Fields | What each label represents |
| --- | --- | --- |
| `caller` | `status`, `code`, `records`, `writes`, `events` | Integer HTTP status, a nonblank public outcome label, returned record aliases, business writes and ordered domain events. See the [caller matrix](../../guides/http.md#caller-permissions) and [fixtures](fixtures/callers.json). |
| `tenant` | `records` | A visible record qualified by its organization, such as `north/visit-1`. |
| `visibility` | `fields` | A field path visible to one reader, such as `book.title`. |
| `export` | `cells` | A row and column together, such as `item-1/price`. This catches fields moving to the wrong row. |
| `deletion` | `retained` | A storage location and record still present at the agreed checkpoint after deletion. |
| `logs` | `plain`, `redacted` | Field names grouped by how your test harness saw them recorded. Omit fields absent from the event. |
| `cache` | `outcomes`, `sources` | One `hit` or `miss` and one source label per read, in order. Provide at least one read. |
| `audit` | `events` | Ordered events for one operation, such as `approved`, `received`, `stocked`. |

Cache reads, domain events and audit events preserve order. Other lists ignore order and count duplicate labels. Missing fields, unexpected fields, and duplicate JSON keys make the document invalid.

## Use it during a migration

1. Pick a behavior and agree on the expected result. Check the PHP implementation against it first. Record any deliberate change separately.
2. Run the same synthetic scenario in isolated PHP and Rust tests. Populate `observed` from each run in separate files and keep the same `expected` values.
3. Use aliases for records and sources. Keep payloads, personal data, and raw log messages out of the files. The checker reports case numbers and field names only.
4. Run the checker once per file. Exit code **0** means every supplied case matched, **1** means at least one differed, and **2** signals invalid input or a read error.

The checker compares the labels supplied by your tests. It cannot determine whether the test captured every record, whether a field was actually redacted, or whether an omitted operation ran. Include a deliberately changed observation when validating a new test harness.

Run the checker’s own tests with `python3 -m unittest discover -s checks/policies`.
