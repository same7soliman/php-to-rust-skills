# What survived the retry?

Start with four items in stock. A worker reserves one, records a receipt and a picking instruction, then stops before acknowledging the job. After the retry there should be three available items, one reservation, one receipt and one picking instruction. A second receipt is a failure even if both stock counts look right.

Run the synthetic examples from the repository root with Python 3.9+ and its standard library.

```sh
python3 checks/effects/check.py --demo
python3 checks/effects/check.py checks/effects/fixtures/reservation.json
```

The [reservation](fixtures/reservation.json) passes because the two independent effects can arrive in either order. The [drift examples](fixtures/drift.json) include a duplicate receipt, a double decrement shared by both implementations, and a batch archived before closure. Running the checker directly on that second file returns **1**. The demo returns **0** when it detects all three differences and accepts the reservation.

## Capture a scenario

1. Copy the reservation fixture. Set a unique case `id`, write the approved `expected` result first, and set `ordered` to `true` if consumers depend on the sequence.
2. Run PHP and Rust on separate copies of the same synthetic starting data. In each test harness, pause at the same checkpoint, retry the job, then wait for the same completion condition.
3. Fill in `php` and `rust`. Each snapshot has a `state` object and an `effects` array. Record the final state and **every externally visible effect across all attempts** from a local fake consumer. Keep duplicates. Use an empty array when no effects should occur.
4. Give each effect a nonblank `kind` and stable fields identifying the logical operation. Exclude transport timestamps and random delivery IDs unless they matter to your contract.

The checker compares each side with the approved expectation. It ignores object key order and preserves array order, except for the outer `effects` list when `ordered` is false. Duplicates count either way. JSON booleans, integers, floats and strings remain distinct. Use strings for exact decimal amounts.

The checker reads local observations only. It cannot trigger retries or detect events your recorder missed. Exit codes are **0** for a match, **1** for differences and **2** for malformed or unreadable input. Run the tests with `python3 -m unittest discover -s checks/effects`.
