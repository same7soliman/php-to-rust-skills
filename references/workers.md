# Background work and scheduled tasks

Start with a [job rehearsal](../guides/workers.md). Follow a synthetic operation from its trigger through the consumer, durable state, downstream effects and final acknowledgement. A successful enqueue covers only the first step.

## Ask for integration examples at kickoff

Before implementing a response parser, ask each integration owner for approved, sanitized examples of actual responses from existing records. Adapt this request to the operation you are porting.

> Can you share a representative success, a business refusal (including one returned with HTTP 200 if applicable), and a temporary failure or timeout? For asynchronous work, please include the initial acknowledgement and a later receipt. For each case, identify the expected action, relevant headers, typical delay and any missing fields.

Use only examples the owner has cleared for this purpose. Do not capture live traffic, send a test request to the provider or copy original material into the repository. Build a synthetic local fixture for each outcome.

1. Select the fixture by scenario and attempt number. Preserve the status, relevant header names and formats, content type, field types, and distinctions between absent, null and empty values. Replace identifiers consistently so related receipts still match.
2. Reproduce the delay with a test clock or local stub. For a timeout, withhold the reply past the configured deadline. Record separately whether the stub accepted the operation. For an asynchronous result, deliver the receipt as a separate event.
3. Mark each behavior as **observed**, **documented** or **simulated**. Label invented timings separately. If an example is missing, record the open question and keep the simulated case out of claims about observed behavior.

For example, a synthetic stock service returns HTTP 200 with `Content-Type: application/json` and `{"accepted":false,"reason":"out_of_stock","sku":"007"}`. Keep `false` a boolean and `"007"` a string. If the agreed outcome is a final refusal, verify both workers record that reason, issue no picking instruction and schedule no retry. Run the success fixture against the same input to confirm the worker can also proceed.

## Record the handoff

Inventory the processes that declare queues, produce work, claim it, update the same records, publish results and release delayed jobs. A later consumer may translate an external receipt into the final status. Include that reader in the rehearsal or mark it as untested.

For each supported job version, record the following details from an isolated PHP run.

- Keep the logical operation ID stable across retries. Record each delivery ID, attempt number and worker claim separately.
- Capture the payload before decoding and the values the handler sees after defaults and casts. Include a numeric string, a number, a missing field and an explicit null where the contract permits them.
- Record the queue namespace, routing key, priority, reservation timeout, retry delays, attempt limit, acknowledgement point and final destination for failed work.
- Capture the before and after state of each store, including any retry marker, cancellation, pending publication and downstream receipt.

Use a disposable broker, separate synthetic stores and a local receiver that records **every attempt** as well as the effects it accepts. Prevent external deliveries at the test environment boundary. Confirm the worker is using the test queue and the stub before enqueuing anything. Start once with an empty broker to check which process declares each queue and whether the first submitted job survives startup.

## Rehearse an interrupted reservation

An inventory job starts with four items available. It reserves one, issues one receipt and creates one picking instruction. The agreed result after any number of deliveries of this same operation is three available, one reserved, one receipt and one picking instruction. A second independent reservation for the same item should still succeed.

```sh
python3 checks/effects/check.py checks/effects/fixtures/reservation.json
```

This command runs the [effect checker](../checks/effects/README.md) on saved observations. It starts no workers and sends no signals. To exercise your own recovery code, collect fresh snapshots using the procedure below.

### Make each interruption reproducible

1. Start a fresh fixture for **each checkpoint**. Run the same case uninterrupted first. Record the PHP revision, Rust build, fixture, worker count, queue settings and test deadline.
2. Have a test supervisor launch **one new disposable worker it owns** in an isolated environment. Keep the child process handle. Disable automatic restarts for this run. Leave the broker, receiver and durable stores alive.
3. Add a test-only barrier at the chosen checkpoint. Have the worker signal the supervisor with the run ID, operation ID and checkpoint, then wait for release. For a lost reply, have the receiver record acceptance and withhold its response. Wait for that specific signal. A fixed sleep cannot establish which step ran.
4. Run a graceful test first. Request the worker's documented shutdown, release the barrier, and check whether it drains or relinquishes the claim within the agreed deadline. Record whether it accepted new work during shutdown.
5. In a **separate fresh run**, wait for the same barrier. Simulate abrupt termination only on the still-running, directly spawned test child using its process handle. On Linux this is the [`kill -9` signal](https://man7.org/linux/man-pages/man1/kill.1.html). [`SIGKILL` cannot be handled by the worker](https://docs.python.org/3/library/signal.html#signal.SIGKILL), so this tests recovery without shutdown callbacks. Never select a process by name, by an old PID or by process group. If ownership or checkpoint identity is uncertain, abort the test.
6. Confirm the child exited and record the state **before recovery**. Restart one replacement against the same fixture. Let the configured mechanism reclaim or redeliver the job. Record whether recovery came from broker redelivery, lease expiry or a reconciliation task. Test each recovery path separately where possible.
7. Wait for the agreed terminal state and observe through the next relevant retry opportunity. Check every store, pending queue, receiver record and worker error log. Count how many runs actually reached the checkpoint. An unreached barrier or expired deadline is incomplete evidence.

| Checkpoint | Evidence to collect after restart |
| --- | --- |
| Claim acquired, before commit | Unfinished work becomes eligible again. No partial reservation survives. |
| Commit sent, outcome unknown | Check the durable operation record before retrying. Exercise both a committed transaction with a lost reply and a rolled-back transaction. |
| Commit complete, publication pending | Restart finds the pending publication and completes it without reserving another item. |
| Receiver accepted, reply lost | Match the original operation to its receipt. Report repeated calls and duplicate accepted effects separately. |
| Part of a batch completed | Persisted successes stay complete. Only unresolved entries need reconciliation. |
| Final effect persisted, before acknowledgement | Redelivery of the same job leaves all four reservation counts unchanged. |
| Retry requested, before rescheduling | The retry intent survives restart and leads to one eligible job at the agreed time. |

Use a test double that can commit and then suppress the reply to reproduce an uncertain commit. Killing a worker near a commit alone does not establish the outcome. A worker exit also leaves the broker and database running. Record their failure modes as separate scenarios.

## Check ownership and duplicate handling

- **Two workers, one job.** Release both claim attempts together. Check that only the winner starts a new effect. After claim expiry, let another worker take ownership and resume the old worker. A stale completion must update zero records and trigger reconciliation. Check the ownership marker on every update and deletion.
- **Slow receiver.** Delay a reply past a normal heartbeat, then interrupt lease renewal. Compare the remaining lease time with the longest permitted call and recovery margin. When ownership becomes uncertain, stop starting new effects. Verify how already-running calls are reconciled.
- **Separate stores.** Where possible, commit the business change and a pending publication record together. Force the second store to reject a write. Check that the pending record survives until the downstream result is durable. Preserve each batch result before advancing.
- **Cancellation during retry.** Cancel a pending reservation, interrupt cleanup and advance the test clock past the original retry time. Confirm the reservation was released once and a stale job cannot issue a new picking instruction.

An operation key can protect local writes while a remote receipt remains uncertain. If the receiver offers neither deduplication nor a way to look up the first outcome, record the ambiguous operation for reconciliation. Do not claim exactly-once delivery from local counts alone.

## Exercise retry timing and queue progress

Use a controlled clock where possible. Record the selected delay, scheduled retry instant and actual start for each attempt. Test immediately before the deadline, at the deadline and after restart with overdue work. Include the allowed range for randomized delays.

| Synthetic response | What to verify |
| --- | --- |
| Temporary outage followed by success | The next attempt respects the configured delay. Successful recovery clears the pending retry. |
| Permanent rejection | The recorded reason matches the contract. A valid job behind it can still complete. |
| Persistent failure | Attempt counts survive restart. Exhaustion leads to the agreed terminal state or failed queue. |
| Mixed batch with missing, repeated or unrelated entries | Apply each confirmed result to its requested item only. Keep unresolved items visible. |
| Truncated or unreadable reply | Preserve uncertainty about acceptance until a lookup or approved retry resolves it. |

For scheduled work, test the next due instant in the configured time zone, a missed run, overlapping executions and a restart during release. If local clocks change seasonally, include a repeated and a skipped local time. Record which occurrence the PHP scheduler selected and the behavior the owner expects.

## Measure the right interval

Record queue wait, processing, downstream wait and final visibility separately. Compare identical batches, concurrency, retry rules and simulated receiver latency. Report successful logical operations per second, total attempts, oldest pending job and time to the last completed effect. Label all simulated delays.

Run one quiet queue beside a continuously busy queue. Track waiting time per priority and partition, then vary one resource at a time. Compare worker concurrency with total database connections across processes, pool wait, broker prefetch, lock contention and receiver capacity. Keep capacity for foreground work. If more workers increase retries or delay the quiet queue, record the trade-off before changing concurrency.

## Retire the old worker

1. Replay old pending payloads against Rust. Test PHP producers with Rust consumers and Rust producers with PHP consumers wherever those combinations can occur, including rollback. Include delayed work, serialized object fields and partially processed batches.
2. Where formats differ, prepare a versioned adapter or retain the old producer until its pending work drains. If PHP and Rust cannot recognize each other's claims, partition or drain ownership before switching. Keep a single active scheduler unless coordination has been tested.
3. Rehearse pausing intake, finishing or reclaiming in-flight jobs and switching one queue at a time. Record the last old claim and first new claim, pending counts, retry deadlines and downstream receipts.
4. Rehearse the reverse switch with Rust-created work still pending. Verify PHP can finish it without repeating effects. Keep incompatible jobs isolated for reconciliation and document the limits in the [recovery plan](../guides/recovery.md).
