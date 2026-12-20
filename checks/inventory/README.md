# Which PHP units still need cases?

A hand-written inventory misses what nobody remembered: a helper function loaded by Composer, a route added by a package, a public method another team calls. This tool drafts the [coverage inventory](../coverage/README.md) from the PHP source and the router, keeps the cases you already declared, and reports units that appeared or disappeared since the last draft.

## Try the sample project

The tool needs Python 3.9+ and PHP 8.1+ with the standard tokenizer extension. From the repository root, run

```sh
python3 checks/inventory/check.py --demo
```

The [sample project](fixtures/project) hides the usual traps: the word `class` in a comment and in a string, a method named `list()`, an imported function, a closure in an anonymous class's arguments, and a test class under `autoload-dev`. The demo checks that the draft contains exactly the 11 public units and the 4 routes, keeps the cases of the [previous inventory](fixtures/previous.json) including a hand-declared command, and reports its 2 removed units.

## Draft your own

Export the routes from the running application at the revision you are porting (see [the day-one inventory](../../references/start.md#day-one-inventory)). Lumen has no `route:list`, so print its router's routes as a list of objects with `method`, `uri` and `domain`.

```sh
php artisan route:list --json > routes.local.json
python3 checks/inventory/check.py --revision "$(git -C ../app rev-parse --short HEAD)" \
  --source ../app --routes routes.local.json > inventory.draft.json
```

| Unit | Comes from |
| --- | --- |
| `GET /api/shelves/{shelf}` or `POST admin.example.test/reindex` | Each method of a route, with its domain if it has one. The `HEAD` that Laravel adds to every `GET` route becomes a case of the `GET` unit. |
| `method:Warehouse\Shelf::parse` | A public method with a body in a class, trait or enum. |
| `class:Warehouse\ShelfMissing` | A class, trait or enum with no public method of its own, such as an exception. |
| `function:Warehouse\format_weight` | A function declared in an autoloaded file. |

The source comes from the `autoload` section of `composer.json`. Private and protected methods, abstract methods, interfaces, anonymous classes and `autoload-dev` are left out. PHP's tokenizer reads the files, so no project code runs. A file that does not parse under this PHP version stops the draft with its line number.

## Keep it current

Fill in the cases, then pass the inventory back as `--previous` whenever the PHP revision changes.

```sh
python3 checks/inventory/check.py --revision r2 --source ../app --routes routes.local.json \
  --previous inventory.json --skip 'class:App\Providers\*' > inventory.next.json
```

Exit code `0` means every unit has cases and none disappeared. `1` lists `NEW` units without cases and `GONE` units on standard error. Move a gone unit's cases to its replacement before deleting it. `2` means the input could not be read. A draft with empty case lists fails the coverage checker until you declare cases.

`--skip` takes a shell-style pattern and can repeat. Record the reason for each skipped group in the decision record, for example framework service providers that the Rust service replaces as a whole.

The tool sees declarations, not behavior. It does not list console commands, queue consumers, schedules, methods reached through `__call` or framework code. Declare those by hand under other names, such as `cli:restock` or `worker:receipts`. Units the tool does not generate keep their cases and are never reported as gone.
