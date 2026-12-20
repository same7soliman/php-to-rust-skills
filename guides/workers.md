# Queue workers and scheduled jobs

An online course issues a certificate when a learner finishes a class. The queue can deliver the same event more than once. In this example the business key is the pair of learner and course IDs. A delivery attempt has its own ID.

## Drive the worker one step at a time

Use a controllable clock, a local queue and a fake certificate store that records every call and the final documents. Save the serialized job that PHP actually emitted. Run it through both workers, resetting all state between runs.

| Moment | Test action | Evidence to collect |
| --- | --- | --- |
| Before storage | Make the store temporarily unavailable. | Attempt count, next eligible time and absence of a completed record. |
| After storage | Stop the worker before queue acknowledgement. | Published certificate key and outstanding job. |
| On redelivery | Deliver the same event with a new attempt ID. | One logical certificate, a completed record and eventual acknowledgement. |
| After the retry limit | Keep the fake unavailable until retries end. | Final queue destination, failure reason and no later attempts. |

Count calls as well as unique documents. Two successful writes to the same key can leave one document while billing the producer twice. If the downstream service cannot deduplicate an operation, document the unresolved outcome and the reconciliation step.

## Scheduled work

For a daily completion summary, record the business date and time zone as well as the actual firing time. Move the fake clock across a skipped or repeated local hour. Restart the scheduler after a missed run. Check whether the PHP scheduler catches up, skips the date or runs once per elapsed interval.

If only mixed deployments fail, compare the job type name, payload version, defaults and timestamp units. Include a queued PHP job in the [rollback rehearsal](recovery.md).
