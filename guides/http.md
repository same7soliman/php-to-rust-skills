# HTTP requests and partial updates

Suppose a project management API accepts `PATCH /projects/7`. The stored project starts with `{"title":"Atlas","note":"draft"}`. A client may change only the title, explicitly clear the note or save an empty note.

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
