# Mixed deployments and rollback

A subscription service moves renewals to Rust while PHP still handles cancellations. Both versions read the same records. Rehearse the transition on a disposable copy with a fake billing adapter, including a return to PHP after Rust has written data.

## Check the handoffs

| Producer | Consumer | Example to replay |
| --- | --- | --- |
| PHP | PHP | Renew and cancel one subscription to capture the baseline. |
| PHP | Rust | Load an older subscription with no optional renewal date and process a queued renewal. |
| Rust | PHP | Read a newly renewed record, display its date and cancel it through PHP. |
| Rust | Rust | Redeliver the renewal and verify the agreed billing and notification counts. |

For each row start from its own fixture. Compare the business status, next billing date, persisted event version and calls reaching the fake adapter. Include a boundary case where the billing day falls beyond the end of the next month.

## Rehearse a rollback

1. Record the exact PHP revision and the last completed job. Keep a snapshot of the initial fixture for repeatable tests.
2. Switch one test cohort to Rust and process one renewal. Leave another job pending.
3. Stop assigning new work to Rust. Account for in-flight work, resume PHP and drain the pending job using the state Rust left behind.
4. Reconcile unique renewal keys, fake billing calls and the final subscription state. Verify that PHP can continue serving subsequent requests.

If rollback requires restoring a snapshot and losing acknowledged work, mark it as blocked. Identify the first incompatible field or event and introduce a reader that understands both versions before switching writers. Recheck the fixture whenever upstream PHP changes the affected behavior.
