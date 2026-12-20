# Plan a PHP to Rust migration

## Choose one unit

Start with a result a user or another program can observe. For a catalog export, that might mean producing the same CSV from the same inventory snapshot. The HTTP endpoint, console command and scheduled job may share the exporter. List all three entry points before deciding which moves first.

| Decision | Example for a catalog export |
| --- | --- |
| Scope | Move the console export to Rust. Keep the scheduled export on PHP. |
| Baseline | Identify the deployed PHP revision, runtime version, configuration, locale and input schema. |
| Contract | Preserve column order, quoting, newline convention, exit status and output filename. |
| Cases | Include an empty catalog, a quoted product name and a failed write. |
| Effects | Publish one complete file. Preserve the previous export if publication fails. |
| Success | Reproduce every agreed case within the team's runtime and memory budgets. |
| Rollback | Restore the previous command and verify the last complete file remains readable. |

Record who owns the behavior, who can release it and who can stop the rollout. Agree on success thresholds and the observation window before switching traffic. For a moving PHP baseline, record the exact source revision with each test run and repeat affected comparisons after upstream changes.

## Day one inventory

### Record the running application's entry points

Boot a disposable copy at the intended PHP revision with the same routing flags and cache mode. An application can register routes through packages, service providers or configuration. Reading one routes file misses those registrations.

For [Laravel](https://laravel.com/docs/12.x/routing#listing-your-routes), start with the commands the installed framework supports.

```sh
php artisan route:list
php artisan route:list --help
php artisan route:list -vv
php artisan route:list --json > routes.local.json
```

Keep the export in a private workspace. Check support for the last two options before using them. The verbose view expands middleware groups on supported versions. For other frameworks, use their booted router or a local test that prints the route collection. Record the host, HTTP methods, path template, name, handler, middleware order and parameter constraints. Keep the registration order for overlapping routes. Include fallback handlers and routes registered by dependencies that clients actually use.

For a reusable comparison, group each entry by **domain, method and URI**. Preserve the original snapshot as well. Two tenants can use the same path on different domains. A new middleware rule can change the contract without changing the route count. Include implicit HEAD behavior where the framework supplies it. Test an unmatched path and an unsupported method as separate cases.

Inventory console commands, scheduled invocations, queue consumers and any tasks started by deployment configuration. Assign a stable unit ID to each supported entry point in the [coverage inventory](../checks/coverage/README.md). The [inventory draft](../checks/inventory/README.md) lists routes, public methods and autoloaded functions, keeps declared cases and reports what appeared or disappeared. Re-export and compare after each upstream change. A new route, a moved handler and a dropped authorization step all require different follow-up.

### Compare schema metadata before building fixtures

On day one, compare a permitted schema-only export from the target environment with the database used for tests. Migrations alone may miss a manual column change, a missing index or a separate reporting schema. Use an authorized read-only metadata connection or ask for the schema export if access is unavailable. Do not select customer rows. Keep schema names, defaults and generated expressions private.

Run these MySQL queries once per relevant database, with the intended schema selected. The [columns view](https://dev.mysql.com/doc/refman/8.4/en/information-schema-columns-table.html) describes stored types. [Index metadata](https://dev.mysql.com/doc/refman/8.4/en/information-schema-statistics-table.html) records ordering and uniqueness.

```sql
SELECT TABLE_NAME, ORDINAL_POSITION, COLUMN_NAME, COLUMN_TYPE,
       IS_NULLABLE, COLUMN_DEFAULT, EXTRA, COLLATION_NAME,
       DATETIME_PRECISION, GENERATION_EXPRESSION
FROM INFORMATION_SCHEMA.COLUMNS
WHERE TABLE_SCHEMA = DATABASE()
ORDER BY TABLE_NAME, ORDINAL_POSITION;

SELECT TABLE_NAME, INDEX_NAME, NON_UNIQUE, SEQ_IN_INDEX,
       COLUMN_NAME, SUB_PART, COLLATION, INDEX_TYPE
FROM INFORMATION_SCHEMA.STATISTICS
WHERE TABLE_SCHEMA = DATABASE()
ORDER BY TABLE_NAME, INDEX_NAME, SEQ_IN_INDEX;
```

Check that the expected tables appear on both sides. An empty result can mean the connection has no default database or lacks metadata access. Compare sorted results locally with the same output format. Check foreign keys and their delete rules where related writes depend on them. For document stores, compare authorized collection definitions, validators and index metadata. Verify assumed field types against synthetic documents and flag types the metadata cannot establish.

| Difference | A case worth recording |
| --- | --- |
| Signed integer versus unsigned | Bind the highest supported ID and read it back through the application. |
| Optional timestamp versus a generated default | Insert once with the field absent and again with an explicit null. |
| A unique index includes the account ID on one side only | Reuse a synthetic reference in two independent accounts. |
| Case or accent comparison changed | Check lookup, uniqueness and paging order with mixed case and accented text. |

### Check the settings the running process actually sees

List every required setting, especially `env()` calls without a default. Compare missing, empty and populated values using synthetic configuration. Check the active settings after the application boots, both with and without the project's configuration cache. A value supplied to a web process can be absent from a long-running worker. Record which keys are present and which source supplied them, keeping secret values out of reports. See [framework compatibility notes](traps.md).

### Request real examples before writing stubs

Ask the integration owner on day one for **sanitized examples of actual responses** from approved records. Include a success, a business refusal and a temporary failure. For queued work, ask for the later receipt as well. An HTTP 200 response may still mean the provider refused the operation. Keep original records private. Use [the worker guide](workers.md#ask-for-integration-examples-at-kickoff) to turn them into synthetic fixtures and mark anything still based on assumptions.

## Isolate the test environment

Use a disposable database and queue, a separate cache namespace and an empty file store. Replace outbound integrations with local stubs that log synthetic calls. Disable unrelated scheduled tasks. Validate the actual network attachments and destinations before running writes.

For a group of containers, create a dedicated [Docker internal network](https://docs.docker.com/reference/cli/docker/network/create/#network-internal-mode---internal). In a POSIX shell the following prints the network ID and verifies its internal flag.

```sh
test_net=$(docker network create --internal "port-check-$$")
docker network inspect --format '{{.Internal}}' "$test_net"
```

Expect `true`. Attach the test runner, application, local stores and stub **only** to this network with `--network "$test_net"`. A second network, a host service or a mounted host socket can still carry traffic. Do not mount the Docker socket or publish service ports. Confirm that the expected synthetic operation arrives at the stub. Use a controlled local isolation check, never a real provider, to verify the boundary. After removing your own disposable containers, remove only the network you created with `docker network rm "$test_net"`.

### Verify the macOS network restriction

On macOS, `sandbox-exec` is deprecated and may be unavailable. Where installed, test the operation you intend to deny. The example uses Python 3 and PHP CLI. It opens its own temporary listener on the loopback interface, tries the same TCP connection with and without the sandbox, and closes the listener on exit. No public service is contacted.

```sh
python3 - <<'PY'
import shutil, socket, subprocess

client = """
$s = @stream_socket_client($argv[1], $number, $why, 2);
if ($s) { fclose($s); echo "connected"; exit(0); }
if ($number === 1 || $number === 13) { echo "blocked: $why"; exit(3); }
fwrite(STDERR, "unexpected socket error $number: $why");
exit(2);
"""
php = shutil.which("php")
if not php:
    raise SystemExit("PHP CLI is required")
sandbox = ["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)(deny network*)"]
with socket.socket() as listener:
    listener.bind(("127.0.0.1", 0))
    listener.listen(4)
    address = "tcp://127.0.0.1:%d" % listener.getsockname()[1]
    for label, prefix, expected in [("before", [], 0), ("sandbox", sandbox, 3), ("after", [], 0)]:
        result = subprocess.run(prefix + [php, "-n", "-r", client, address],
                                capture_output=True, text=True, timeout=5)
        print(label, result.stdout or result.stderr)
        if result.returncode != expected or not result.stdout:
            raise SystemExit("Isolation check failed or inconclusive")
PY
```

A successful run on macOS with an English locale can look like this.

```text
before connected
sandbox blocked: Operation not permitted
after connected
```

Both control connections must work. Only a permission error in the sandbox counts as a block. A refused connection, a timeout or a missing executable makes the test inconclusive. This confirms the restriction for this PHP process and loopback TCP connection only. The profile still allows file access. Use the isolated container setup for a multi-service run where PHP must reach local stubs. Fix any failed isolation check before running side-effecting cases.

## Build a baseline

1. Inventory routes, commands, workers, timers and shared libraries. Trace one operation through its inputs, stores, outputs and downstream readers.
2. Prepare separate, equivalent test environments with synthetic data. Replace external effects with observable local substitutes. Record the PHP result before writing the Rust version.
3. Compare Rust with both the recorded PHP outcome and the intended behavior. Keep deliberate changes in a decision record with a rationale, owner and regression test.
4. Use the [coverage checker](../checks/coverage/README.md) to see which units ran on Rust at the intended revision. Track remaining PHP paths and missing cases explicitly.

## Hand off a unit

For a small port, the same person can implement, review and verify the change. For parallel work, agree on file ownership and assign one person to coordinate edits to shared entry points. Separate branches or Git worktrees are optional ways to isolate changes.

From this skill's root, run the offline helper with Python 3.9 or later. Replace the sample revision with the PHP baseline you recorded and choose a fresh output directory.

```sh
python3 scripts/package.py --unit 'Export catalog' --revision demo-v1 --out catalog-briefs
```

The helper fills [three templates](../assets/team) with your labels. It reads no project files, runs no external commands and refuses an existing destination. It treats the revision as a label. Verify the actual checkout independently.

- Fill in `brief.txt` with scope, fixtures and acceptance criteria before implementation.
- Give `review.txt` and the comparison results to someone who can reproduce the work.
- Use `fix.txt` to track each finding through a correction, an agreed exception or an unresolved question.

Keep internal briefs and observations in the project workspace. Share only the material needed for that unit.

## Roll out one change at a time

1. **Rehearse a return to PHP.** Test that PHP can read data written by Rust, including pending jobs and files. If a format is incompatible, plan a reversible transition before introducing writes.
2. **Start with a small scope.** Select a controlled group of requests, one batch or one scheduled run. For writes, define a single owner for each operation. Avoid running two publishers for the same output.
3. **Observe the whole operation.** Compare error rates, completion time, backlog and business results with the baseline. Check downstream effects such as rows persisted and files published.
4. **Expand after review.** Record the actual Rust revision, observed counts, exceptions and rollout decision. Keep the previous release available until the rollback window closes.

## Roll back

If an agreed threshold is crossed, stop expanding the rollout. Pause new writes or job intake for the affected scope, identify in-flight operations and reconcile completed effects before replaying anything. Restore the PHP entry point and verify one representative operation end to end. Record outstanding repairs, who owns them and how to confirm recovery.

## Optional contribution

Finish the phase report first. Only when the user explicitly opts in, review the phase once for a reusable lesson and follow [CONTRIBUTING.md](../CONTRIBUTING.md). Keep the draft local until the user authorizes publication.
