# HTTP requests and partial updates

Suppose a project management API accepts `PATCH /projects/7`. The stored project starts with `{"title":"Atlas","note":"draft"}`. A client may change only the title, explicitly clear the note or save an empty note.

## Caller permissions

Agree on the expected outcome for each caller before comparing PHP with Rust. Use synthetic accounts and a fixed clock in an isolated application test. Represent the caller with a test identity and a known permission state. Keep tokens and customer data out of fixtures.

In this example, account A owns Atlas. Account B owns a separate project. The operation changes the title to `Atlas II`. Reset both projects before each case. The example API hides projects outside a caller's account.

| Caller state | Project ID in the route | Expected HTTP status | Result code | Project effects |
| --- | --- | --- | --- | --- |
| Active editor in A | A's project | 200 | `updated` | One title change and one update event |
| No token | A's project | 401 | `authentication_required` | None |
| Expired token | A's project | 401 | `token_expired` | None |
| Suspended account | A's project | 403 | `account_suspended` | None |
| Restricted subaccount with read-only access | A's project | 403 | `edit_forbidden` | None |
| Active editor in A | B's project | 404 | `not_found` | None |
| Active editor in A | Missing project | 404 | `not_found` | None |

**Decide between 403 and 404 explicitly.** [HTTP semantics](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.4) allow a server to conceal a forbidden resource with 404. A different API may deliberately return 403. Record the approved status and public error body for your application. When concealment is part of the contract, compare the foreign and missing project responses against the same expected shape. For [401 responses](https://www.rfc-editor.org/rfc/rfc9110.html#section-15.5.2), also check the `WWW-Authenticate` challenge. Record only its expected scheme in test notes.

For each refusal, verify both stored projects remain unchanged, no project record appears in the response, and no update job or event is emitted. Check required audit events separately. For the restricted subaccount, include one allowed read to show that read and edit permissions remain distinct.

Run the [offline caller fixtures](../checks/policies/fixtures/callers.json) from the skill root.

```sh
python3 checks/policies/check.py checks/policies/fixtures/callers.json
```

The checker compares recorded outcomes only. Replace `observed` with each implementation's synthetic test results in separate copies. To verify the comparison, change the sixth observed status from 404 to 403 in a scratch copy. The checker should report `DIFF  case 6 (caller): status` and exit with code 1.

## Replay one field at a time

Reset the record before every row. These outcomes describe the sample API.

| Request body | Status | Stored note | Other effect |
| --- | --- | --- | --- |
| `{"title":"Atlas II"}` | 200 | `"draft"` | Title changes. |
| `{"note":null}` | 200 | `null` | Note is cleared. |
| `{"note":""}` | 200 | `""` | Empty string is stored. |
| `{"note":"0"}` | 200 | `"0"` | String type survives. |
| `{"title":"Atlas II","note":[]}` | 422 | `"draft"` | Title stays `"Atlas"`. |

Observe the HTTP status, the response body and content type, a fresh database read and any emitted change events. Use a second read through the public API to catch response caches or serializers that hide a persisted difference.

## Find where information disappeared

1. Compare the parsed request before and after PHP middleware. Some applications normalize empty text before validation.
2. For a decoded PHP array, `array_key_exists('note', $body)` distinguishes a present null from an absent key. In Rust, represent the three operations explicitly, for example `Keep`, `Clear` and `Set(String)`. Test the decoder that constructs them.
3. If both decoders agree, inspect the columns included in the update. Then inspect serialization of nullable fields.
4. Replay a successful patch twice. Check the application's rule for version numbers, timestamps and duplicate events even if both responses match.

For a read-only endpoint, begin with an empty collection and one item. Compare the JSON type of the collection, the pagination fields and the ordering of tied records.
