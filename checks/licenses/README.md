# Which Composer packages need license review?

Before translating a dependency into Rust, record the exact version you use and check its license terms. This tool reads local Composer metadata, lists the packages it finds and flags planned translations for review. An `OK` means the declaration fell into the tool's notice category. You still need to check the actual license for the code you plan to use.

## Try the sample

Use Python 3.9+ from the repository root.

```sh
python3 checks/licenses/check.py --demo
python3 checks/licenses/check.py checks/licenses/fixtures/composer.lock acme/money acme/dual acme/sanitizer
```

The [sample lock file](fixtures/composer.lock) contains invented packages. The second command lists seven packages, prints these three decisions and exits with code `1`.

```text
OK    translate acme/money 2.1.0 (MIT): review the package's notice and attribution requirements
OK    translate acme/dual 1.0.0 (MIT): review the package's notice and attribution requirements
FLAG  translate acme/sanitizer 4.19.1 (LGPL-2.1-or-later): review source and linking terms before translating
```

## Check your project

Pass the lock file followed by the names of the dependencies you plan to translate. Omit the names for an inventory only.

```sh
python3 checks/licenses/check.py ../app/composer.lock
python3 checks/licenses/check.py ../app/composer.lock vendor/package
```

The tool reads `packages` from `composer.lock` and skips `packages-dev`. You can also pass `vendor/composer/installed.json`. The tool excludes entries listed in `dev-package-names` when present. Composer 1's flat list has no such field, so the tool reports every entry. Check separately for development dependencies that end up in a release.

| Exit code | Meaning |
| --- | --- |
| `0` | The inventory completed and no requested translation raised a flag. An inventory alone never flags a translation. |
| `1` | At least one requested package needs review for copyleft, proprietary or unknown terms. |
| `2` | The file could not be read, the package list was invalid or a requested name was missing. |

The checker treats [Composer license arrays and `OR`](https://getcomposer.org/doc/04-schema.md#license) as alternatives. It reports one option, preferring notice, then weak copyleft, strong copyleft, proprietary and unknown. Verify that your intended use allows that choice. `AND` retains every requirement in the chosen branch. For example, `(MIT OR BSD-3-Clause) AND GPL-3.0-only` still triggers a flag. Unsupported expressions such as `WITH` exceptions and missing declarations require manual review.

## Record the decision

- Read the license, notices and file headers for the exact package version. Record the upstream URL, version, relevant terms and chosen option in the migration plan.
- Confirm the intended use and distribution with the person responsible for licensing. Record any required notices, source availability, linking conditions or permissions before translating.
- Check the application's own code, assets and new Rust dependencies separately. Include any required notices in the release and revisit the decision when a dependency changes.
