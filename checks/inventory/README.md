# Which PHP units still need cases?

A hand-written inventory misses what nobody remembered: a helper function loaded by Composer, a route added by a package, a public method another team calls. This tool drafts the [coverage inventory](../coverage/README.md) from the PHP source and the router, keeps the cases you already declared, and reports units that appeared or disappeared since the last draft.

## Try the sample project

The tool needs Python 3.9+ and PHP 8.1+ with the standard tokenizer extension. From the repository root, run

```sh
python3 checks/inventory/check.py --demo
```

The [sample project](fixtures/project) includes the word `class` in a comment and in a string, a method named `list()`, an imported function, a closure in an anonymous class's arguments, and a test class under `autoload-dev`. The demo finds 11 public units and five route units after excluding `GET /` and `HEAD /`. It keeps the cases from the [previous inventory](fixtures/previous.json), including a hand-declared command, and reports two removed units.

## Draft your own

Export the routes from an isolated copy of the application at the revision you are porting (see [the day-one inventory](../../references/start.md#day-one-inventory)). The export boots the application. Keep the export and drafts private. For Lumen, print the router's routes as a list of objects with `method`, `uri` and `domain`.

```sh
(cd ../app && php artisan route:list --json) > routes.local.json
python3 checks/inventory/check.py --revision "$(git -C ../app rev-parse --short HEAD)" \
  --source ../app --routes routes.local.json > inventory.draft.json
```

| Unit | Comes from |
| --- | --- |
| `GET /api/shelves/{shelf}` or `POST admin.example.test/reindex` | Each method gets its own unit, including the domain if present. For `GET\|HEAD`, give HEAD separate cases for authorization, status, headers and the empty response body. |
| `method:Warehouse\Shelf::parse` | A public method with a body in a class, trait or enum. |
| `class:Warehouse\ShelfMissing` | A class, trait or enum with no public method of its own, such as an exception. |
| `function:Warehouse\format_weight` | A function declared in an autoloaded file. |

Route exports use `|` to separate methods. An export of `VERSION-CONTROL|M-SEARCH|READ2` produces three units. The scanner accepts ASCII HTTP method tokens and normalizes names to uppercase.

The source comes from the `autoload` section of `composer.json`. Private and protected methods, abstract methods, interfaces, anonymous classes and `autoload-dev` are left out. PHP's tokenizer reads the files, so no project code runs. A file that does not parse under this PHP version stops the draft with its line number.

In PSR-4 or PSR-0 mappings, an empty directory string (`""`) means the package root, including inside a list of directories. A root scan skips the top-level `vendor/` and `.git/` directories. Other autoload path lists require nonempty entries.

For classmaps, the scanner expands package-relative patterns such as `modules/*/src/` and applies `exclude-from-classmap` to those files. An exclusion such as `/modules/*/src/Tests/` removes that subtree. Direct `files` entries and PSR source directories are scanned independently. If those directories also contain tests or generated code, review the draft and filter unwanted units with `--skip`.

## Keep it current

Fill in the cases, then pass the inventory back as `--previous` whenever the PHP revision changes. If it contains both code and route units, supply both `--source` and a fresh `--routes` export. The tool rejects partial refreshes that would drop uninspected units. Always write the draft to a separate file.

```sh
python3 checks/inventory/check.py --revision r2 --source ../app --routes routes.local.json \
  --previous inventory.json --skip 'class:App\Providers\*' > inventory.next.json
```

Exit code `0` means every included unit has cases and none disappeared. `1` lists `NEW` units without cases and `GONE` units on standard error. Verify removals and move any applicable cases to the replacement before adopting the draft. `2` means an input was missing, unreadable or invalid. A draft with empty case lists fails the coverage checker until you declare cases.

`--skip` takes a shell-style pattern and can repeat. It also removes matching hand-declared units from the next draft. Record the reason for each skipped group in the decision record, for example framework service providers that the Rust service replaces as a whole.

The tool reads declarations. It does not list console commands, queue consumers, schedules, methods reached through `__call` or framework code. Declare those by hand under other names, such as `cli:restock` or `worker:receipts`. Unless explicitly skipped, these units keep their cases and are never reported as gone.

Reserve `METHOD /path`, `METHOD host/path` and the prefixes `method:`, `class:`, `trait:`, `enum:` and `function:` for generated units. A manual label such as `CLI reconcile stock` survives both source-only and mixed refreshes.
