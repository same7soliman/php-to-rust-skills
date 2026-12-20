# Transactions and concurrent writes

A booking service has one seat left in workshop 42. Requests A and B represent different customers. Each successful booking must decrement availability once and create a reservation with a durable reference.

## Race for the last seat

Use the database engine and isolation level of the application. Seed two independent test databases from the same fixture. On each service, prepare two distinct connections and release both callers together. Repeat the experiment with the callers reversed.

For this contract, check the final state after both transactions settle.

| Observation | Expected |
| --- | --- |
| Customer outcomes | One confirmation and one sold-out response |
| Remaining seats | Zero |
| Committed reservations | Exactly one, belonging to the confirmed customer |
| Confirmation event | One durable event referring to the committed reservation |

Either customer may win. Match the relationships within each run. Comparing literal reservation IDs across runs can hide a duplicate or flag a harmless difference.

A single request can also show the cause before any race does. [Compare its statement shapes](../checks/queries/README.md) to find a missing `FOR UPDATE`, a changed lock order or a filter the framework added.

## Test the boundary of a commit

1. Stop a test transaction after decrementing the seat count and before inserting the reservation. Roll it back. A fresh connection should see the original seat and no reservation or event.
2. Let the next attempt commit, then have the test harness discard its response. Retry with the same booking key. If the API promises idempotency, expect the original reference and one total booking.
3. Inspect the state after a retry with a different payload under that key. Record the API's conflict rule.

If both customers win, inspect where availability is checked relative to the update and whether all statements use the same connection. If state is correct but a confirmation is missing, follow the handoff to the [worker](workers.md). Preserve any database constraint that enforces the rule during a mixed PHP and Rust deployment.
