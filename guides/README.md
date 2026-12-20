# PHP to Rust migration playbooks

Start with the boundary a caller can observe. A user of a command sees its exit status and output streams. A user of a checkout service also sees a reservation and a receipt. Choose the smallest set of guides that covers those effects.

| What are you porting? | First experiment |
| --- | --- |
| [A PHP library function](library.md) | Keep the string `"0"` distinct from a missing value. |
| [A command-line tool](cli.md) | Compare exit status, stdout and stderr as three independent results. |
| [A JSON API](http.md) | Distinguish omitted, null and empty fields in a partial update. |
| [A database transaction](transactions.md) | Have two customers reserve the last available seat. |
| [A background job](workers.md) | Deliver a job again after a worker stops before acknowledgement. |
| [A stream reader](streams.md) | Split a UTF-8 record at every byte boundary. |
| [A file exporter](files.md) | Interrupt publication and inspect the last complete export. |
| [A financial report](reports.md) | Reconcile midnight boundaries, rounding and tie order. |
| [A shared cache](cache.md) | Resume a delayed fill after a newer value is published. |
| [A staged release](recovery.md) | Send Rust output back through the PHP reader before switching traffic. |

## Run a case

1. Pick one observable rule. Record the PHP revision, configuration, clock, input and starting state that exercise it.
2. Run PHP in a disposable environment. Capture the result and the effects a downstream caller can see.
3. Restore the same starting state for Rust. Compare both runs using the checks in the guide.
4. Change one relevant result in a copy of the fixture. Check that the test fails for the intended reason.
5. Save the smallest failing case as a regression test. If the behavior should change, record the decision and test the new rule explicitly.

The playbooks use invented business rules and synthetic data. Replace their expected values with observations from your application. Run examples against local copies with outbound integrations replaced by fakes.

For a file import command that queues work, combine the [CLI](cli.md), [streams](streams.md) and [workers](workers.md) guides. A successful exit can hide a truncated final record or a duplicate job.
