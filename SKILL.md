---
name: php-to-rust
description: Plan, implement, test, or review a PHP to Rust migration. Use for porting functions, libraries, command-line programs, HTTP APIs, queue workers, data pipelines, or whole applications, including Laravel, Lumen, Symfony, and plain PHP. Compare observable behavior and side effects before cutover.
---

# PHP to Rust

Start with what callers depend on. A compatible port of a formatter may need one fixture file. A checkout service may need to preserve transactions and jobs across a rolling upgrade. Choose the smallest workflow that answers the user's question.

## Establish the contract

1. Identify the requested deliverable. For a plan or review, return the analysis without starting a rewrite. For an implementation, work in the requested repository and follow its build and test conventions.
2. Find the actual entry point and one caller. Inspect the PHP runtime, extensions, framework version, locale, time zone, storage, and dependencies that can affect this path. Record the source revision or a snapshot identifier. Ask only about decisions the project cannot answer.
3. Before running project code, understand what it can change and [isolate the test environment](references/start.md#isolate-the-test-environment). Use synthetic inputs, isolated stores, temporary files, and local substitutes for external services. Keep live traffic, deployment, and real deliveries outside local tests.
4. For an application, [inventory its entry points and schemas](references/start.md#day-one-inventory) before estimating coverage, and [draft the unit list](checks/inventory/README.md) from the source and router. Compare the loaded router, active settings, and database metadata with the isolated fixtures. Before translating a Composer package, [check its license](checks/licenses/README.md). For external integrations, [request sanitized success and refusal examples](references/workers.md#ask-for-integration-examples-at-kickoff) at kickoff. For a single function, use its actual callers and inputs.
5. Choose one observable unit. Record an ordinary case, a boundary case, and a failure from PHP in an isolated fixture. Capture returned data or errors **and** state changes. Include a retry if the operation has a lasting effect. Keep a separate expectation for each business rule where both implementations could be wrong.

## Pick a path

Follow links relative to this file. Read the relevant guide, then the applicable sections of [PHP behavior notes](references/traps.md). Skip infrastructure that the project does not use.

| Porting target | Start here | Compare first |
| --- | --- | --- |
| Function, method, or library | [Library contracts](guides/library.md) | Input types, return types, exceptions, mutated arguments |
| CLI or scheduled command | [Commands](guides/cli.md) · [CLI runner](checks/cli/README.md) | stdout, stderr, exit status, output files |
| HTTP API | [Caller matrix](guides/http.md#caller-permissions) · [HTTP comparison](references/proof.md) | Caller permissions, status, headers, body, durable effects |
| Database or cache | [Transactions](guides/transactions.md) · [Cache](guides/cache.md) · [Statement shapes](checks/queries/README.md) | Reads after writes, rollback, expiration, concurrent outcomes, filters and locks per statement |
| Worker or scheduler | [Jobs](references/workers.md) · [Effect checks](checks/effects/README.md) | Redelivery, restart, committed results |
| Import, export, or stream | [Files](guides/files.md) · [Reports](guides/reports.md) · [Streams](guides/streams.md) | Encoding, record boundaries, totals, interrupted output |
| Application rules | [Policy checks](checks/policies/README.md) | Declared expectations for visibility, retention, and audit outcomes |
| Whole application | [Plan and handoff](references/start.md) · [Recovery](guides/recovery.md) | Inventory, dependencies, unported paths, fallback, rollback |

## Port one unit at a time

- Preserve the interface clients use. Keep PHP in service for unfinished units when the design permits. For a standalone rewrite, keep PHP as a test reference. State explicitly which path ran in comparisons.
- Implement idiomatic Rust behind that boundary. Make conversions deliberate for numeric strings, absent versus null fields, list versus map shapes, dates, decimal units, and error ordering. Use existing project dependencies where practical.
- Run the same fixtures on Rust. Compare outputs **and** effects against fresh, equivalent starting states. Test shared storage compatibility separately if both versions will use it. For races, check allowed outcomes and invariants instead of forcing a specific winner.
- Diagnose a mismatch by reducing it to the smallest failing input. Check the environment and fixture first. Fix the implementation or record an intentional difference with its rationale and a regression case. Keep the original observation intact.
- Recheck the source revision before relying on old recordings. Check the built target independently of any PHP fallback. Measure performance only when relevant, with identical workloads and success criteria.

## Use the bundled tools selectively

Run commands from the skill directory, passing absolute paths to project fixtures. Each demo uses synthetic data. A passing demo verifies the tool only.

- `python3 scripts/twin.py --demo` compares two HTTP replies offline. For local services, inspect `--example` and read [comparison rules](references/proof.md) before supplying a trusted plan.
- `python3 checks/cli/check.py --demo` runs real PHP and Rust programs. It needs PHP and rustc.
- `python3 checks/effects/check.py --demo` and `python3 checks/policies/check.py --demo` check observations from fixtures.
- `python3 checks/queries/check.py --demo` compares the SQL one request sent on each side. Capture it only on a disposable database.
- `python3 checks/inventory/check.py --demo` drafts the unit list with PHP 8.1+ and its tokenizer extension. Add missing runtime entry points and cases by hand.
- `python3 checks/licenses/check.py --demo` reads Composer's license records. Confirm the terms of the exact package version before translating it.
- For multi-unit work, [track coverage](checks/coverage/README.md) against the source revision. Use [a handoff brief](references/start.md) when multiple contributors share the port.

## Report the result

Identify the unit, source revision, commands, cases executed, and remaining differences. Separate verified paths, approved changes, skipped checks, and missing evidence. If PHP cannot run, identify inferred behavior and supply a reproducible check for it. A green build alone cannot establish compatibility. Use the user's language for the report.

## Optional contribution at a milestone

Contributions are off by default. Complete the migration and its report without any contribution prompts, per-file reviews for upstream lessons, GitHub checks, or uploads. Do not treat use of this skill as permission to share anything.

Only if the user asks to contribute, review the completed phase once. Group repeated findings by cause, select a reusable gap, and follow [the contribution guide](CONTRIBUTING.md) to prepare one focused, synthetic regression example. Stop at a local draft unless the user explicitly approves public submission of the reviewed change. Only the repository owner merges. Skip the contribution if nothing new emerged.
