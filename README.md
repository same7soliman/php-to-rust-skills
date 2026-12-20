<picture>
  <source media="(max-width: 600px)" srcset="assets/php-to-rust-social.jpg">
  <img src="assets/php-to-rust-banner.jpg" width="100%" alt="PHP → Rust. Same request. Same result? An elephant passes a paper plane to a crab.">
</picture>

# PHP to Rust Migration Skills

Move a **PHP project to Rust** one function, command, endpoint, or background job at a time. The [agent skill](SKILL.md) guides the port. The comparison tools show where the Rust implementation behaves differently, even when both versions report success.

**[Quick start](#quick-start)** · [Use the skill](#use-the-skill) · [Migration playbooks](guides/README.md) · [Contribute a lesson](CONTRIBUTING.md)

## Both versions succeeded. What changed?

| Project | What a passing status can hide | Try it |
| --- | --- | --- |
| Web API | An empty list became an object. The client can no longer call `orders.map()`. | [Compare HTTP replies](references/proof.md) |
| Command-line tool | A discount starts at eleven items instead of ten. | [Run PHP and Rust side by side](checks/cli/README.md) |
| Queue worker | A retry reserved one item but issued two receipts. | [Compare effects](checks/effects/README.md) |
| Shared catalog | A cached description appears in the wrong language. | [Check application rules](checks/policies/README.md) |
| Database | A stock update lost its row lock. | [Compare SQL statements](checks/queries/README.md) |
| PHP codebase | A helper or a package route never made it into the test plan. | [Draft an inventory](checks/inventory/README.md) |
| Composer dependencies | A package chosen for translation has license terms to review. | [Check license declarations](checks/licenses/README.md) |
| Whole application | A request still passes because PHP handled it. | [Review migration coverage](checks/coverage/README.md) |

## Quick start

Use Git and Python 3.9 or later. This first demo runs offline once you have the files.

```sh
git clone https://github.com/same7soliman/php-to-rust-skills.git php-to-rust
cd php-to-rust
python3 scripts/twin.py --demo
```

The demo compares two sample responses, identifies the changed field, then checks the corrected reply.

```text
DIFF list  HTTP 200
  .orders type list/dict  PHP=[]  Rust={}
PASS list  HTTP 200  Both responses now contain an empty array.
```

**Want to run a real port?** With PHP CLI 8+ and Rust 1.58+ on your path, the [pricing exercise](checks/cli/README.md) compiles a Rust program and runs ten cases against the PHP original. It compares output bytes, error messages, and exit codes.

```sh
python3 checks/cli/check.py --demo
```

## Use the skill

Open the cloned folder alongside your PHP project and point your coding agent to [SKILL.md](SKILL.md). If your agent supports skill directories, install the entire folder as `php-to-rust` so the guides and tools stay together. No paid service is required to run the examples.

After installation, invoke the skill with `$php-to-rust` in [Codex](https://developers.openai.com/codex/skills/) or `/php-to-rust` in [Claude Code](https://code.claude.com/docs/en/skills). The examples below use Codex syntax.

**Port one file**

> Use $php-to-rust to port the catalog export command. Record what PHP writes for an empty catalog, quoted product names, and a failed write. Compare the Rust output byte for byte, including the final newline. Verify the old export survives an interrupted run.

**Plan a larger migration**

> Use $php-to-rust to map the entry points, storage, and background jobs in this application. Pick one unit we can verify independently. Show the fixtures, success criteria, and rollback plan before editing code.

The workflow works with plain PHP and frameworks such as Laravel, Lumen, and Symfony. Start with the behavior your callers rely on. Record PHP in isolation, implement the Rust unit, and compare both the visible result and what changed behind it.

## Choose a migration playbook

| Target | Guides |
| --- | --- |
| Functions and commands | [Libraries](guides/library.md) · [CLI](guides/cli.md) · [PHP compatibility notes](references/traps.md) |
| Web applications | [HTTP](guides/http.md) · [Transactions](guides/transactions.md) · [Cache](guides/cache.md) |
| Data processing | [Files](guides/files.md) · [Streams](guides/streams.md) · [Reports](guides/reports.md) |
| Background work | [Workers and schedulers](guides/workers.md) · [Retry and recovery tests](references/workers.md) |
| Larger rewrites | [Planning and team handoff](references/start.md) · [Staged rollout and rollback](guides/recovery.md) |

> [!IMPORTANT]
> Use synthetic data and isolated test systems. Review custom plans before running them. The CLI checker runs the programs you specify, and HTTP plans can send writes or execute database commands.

## Verify the toolkit

```sh
python3 scripts/verify.py
```

The full suite needs Python 3.9+, PHP CLI 8.1+ with the tokenizer extension, and `rustc` 1.58+. It runs the bundled demos and tests, including intentionally incorrect examples. The HTTP tests run on loopback. GitHub submission tests use simulated responses. To run just one checker, see the relevant guide above.

## Optional contributions

**Contributions are optional and off by default.** If you want to share a lesson, ask once at the end of a migration phase. The agent can prepare a synthetic example and a tested fix without sharing your project. Publishing a PR requires your explicit approval. Only [@same7soliman](https://github.com/same7soliman) merges changes.

[Contribution workflow](CONTRIBUTING.md) · [PR template](.github/pull_request_template.md) · [Usage permissions](LICENSE.md)

The bundled [Rust Anything reference](rust-anything/GUIDE.md) is optional and retains its [MIT license](rust-anything/LICENSE-MIT).
