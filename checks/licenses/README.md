# May you translate this package?

A class-by-class port is a translation of the PHP code, and a translation carries the original license. A package you replace with an existing crate is not translated. A package whose PHP you rewrite line by line in Rust is. This check lists the license Composer recorded for every package and flags the ones you plan to translate.

## Try the sample

Use Python 3.9+ from the repository root.

```sh
python3 checks/licenses/check.py --demo
python3 checks/licenses/check.py checks/licenses/fixtures/composer.lock acme/money acme/dual acme/sanitizer
```

The [sample lock file](fixtures/composer.lock) holds invented packages. The second command lists all seven by category, then reports one flag and exits with code `1`.

```text
OK    translate acme/money 2.1.0 (MIT): keep the copyright line and license text with the Rust crate
OK    translate acme/dual 1.0.0 (MIT): keep the copyright line and license text with the Rust crate
FLAG  translate acme/sanitizer 4.19.1 (LGPL-2.1-or-later): the translated crate keeps this license; decide on linking before translating
```

## Check your project

Pass `composer.lock`, or `vendor/composer/installed.json` when the project has no lock file, then the packages you will translate. With no package names the command only prints the report. Development packages are left out because they do not ship.

| Category | Licenses | Before translating |
| --- | --- | --- |
| notice | MIT, BSD, Apache-2.0, ISC, PHP-3.01 and similar | Keep the copyright line and license text. Apache-2.0 also keeps its `NOTICE` and marks changed files. |
| weak copyleft | LGPL, MPL, EPL, CDDL | The translated crate keeps the license and its source stays available. Rust links crates statically, which makes LGPL's relinking terms harder to meet in a distributed binary. |
| strong copyleft | GPL, AGPL, EUPL, OSL | The combined program may have to use the same license when distributed. AGPL also applies when users reach the program over a network. |
| proprietary, unknown | `proprietary` or nothing declared | Find the owner and get written permission first. |

Composer reads a list of licenses, or `or`, as a choice, so the report picks the least demanding option and names it. `and` needs every part, so the most demanding part decides. The categories say what to check, not what the law requires in your situation. Get a decision from whoever is responsible for licensing before translating anything outside the notice category.

## Keep the notices with the port

- Put each translated package in its own crate. Copy the upstream copyright line and license text into the crate folder and set `license` in its `Cargo.toml` to the SPDX identifier.
- List each translated package with its version, upstream address and license in a third-party notices file at the repository root.
- Serve front-end assets, templates and language files under their original licenses. Downloading the original packages at install time avoids keeping modified copies in the repository.
- Check the root `composer.json` and who owns the application's own code. Code written for a client may belong to the client.
- Record the licenses of the crates the Rust side adds as well. `cargo deny check licenses` from [cargo-deny](https://github.com/EmbarkStudios/cargo-deny) can enforce a list.
