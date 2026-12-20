# PHP, Laravel and MySQL compatibility notes

Use this as an optional checklist for a PHP to Rust port. Pick the sections that match the project. A library may need only the value and serialization checks. An API may also need middleware, storage and worker tests.

Some observations come from PHP 8.2.36 and applications using Laravel or Lumen. The examples at the top were also run with PHP 8.5.12 CLI. Verify each applicable rule against your deployed versions and configuration in an isolated test environment. Record the PHP and extension versions, framework lockfile, active middleware, database session settings, locale and time zone with the fixture.

[Requests](#requests) · [Validation](#validation-and-odd-types) · [Responses](#answers) · [Dates](#dates) · [MySQL](#mysql) · [Laravel](#laravels-hidden-behaviour) · [Stored values](#encryption-and-cache) · [Queues](#queues-and-mongodb) · [Money](#money) · [Rust runtime](#the-rust-service-itself)

## Try five cases in plain PHP

Run this block in a shell with PHP CLI. It uses synthetic values and needs no application, network or database.

```sh
php <<'PHP'
<?php
parse_str('product.code=007&labels[]=red&labels=blue', $input);
echo json_encode($input), PHP_EOL;

$items = array_filter(['', 'red', '0', 'blue']);
echo json_encode($items), PHP_EOL;
echo json_encode(array_values($items)), PHP_EOL;

echo json_encode([empty('0'), '1e3' == '1000', (int) '12abc']), PHP_EOL;
echo json_encode([filter_var('07', FILTER_VALIDATE_INT), filter_var(' 7 ', FILTER_VALIDATE_INT)]), PHP_EOL;

$day = DateTimeImmutable::createFromFormat('!d/m/Y', '31/02/2025', new DateTimeZone('UTC'));
echo $day->format('Y-m-d'), PHP_EOL;
PHP
```

Expected output from the tested runtime follows.

```text
{"product_code":"007","labels":"blue"}
{"1":"red","3":"blue"}
["red","blue"]
[true,true,12]
[false,7]
2025-03-03
```

The query parser changes a field name and replaces a list. Filtering drops both the empty string and the string `"0"` while retaining the original keys. Reindexing restores a JSON list. Casting and validating numbers follow different rules. The date parser normalizes an invalid date, so check the application's handling of parser warnings as well.

## Requests

- Trace the route from the web server through middleware to the controller. Compare the raw query, parsed form fields, JSON body and uploaded files separately. If both query and body contain the same key, record which value `$request->input()` returns for the actual method and content type.
- Include dotted names, spaces, repeated keys and bracketed lists. PHP's `parse_str` can replace dots and spaces in names with underscores. The order of repeated fields can change the resulting type.
- Check whether a client uses a form `POST` with `_method` or `X-HTTP-Method-Override` for an update. Test actual multipart requests on the PHP version and framework in use. Compare `$_POST`, `$_FILES` and framework parsing for `POST`, `PUT` and `PATCH`.
- Record the web server and PHP limits, including `max_input_vars`, `post_max_size`, `upload_max_filesize` and `memory_limit`. With small test limits, compare one input just below and another just above each limit. Check how many bytes the application stored.
- Trace side effects even on `GET`. A first read may create defaults, record a view or refresh a cache. Replaying the same request twice can change the baseline.
- When returning early, verify that the actual client receives the expected response. A connection closed before the client finishes its upload can present as a transport error.

## Validation and odd types

### PHP values

| Operation | Cases worth recording |
| --- | --- |
| Loose comparison | On PHP 8, `"abc" == 0` is false, `"1e3" == "1000"` is true and `"1 " == 1` is true. |
| Empty checks | `empty("0")`, `empty("")` and `empty([])` are true. `empty("0.0")` and `empty(" ")` are false. |
| Conversion | Compare the integer cast of `"12abc"` and `"1e3"` with the result of the application's validator. Include the boundaries of `PHP_INT_MAX` on the target platform. |
| Integer validation | Test `" 7 "`, `"+7"`, `"07"` and `"7.0"` with the exact `FILTER_VALIDATE_INT` flags used in the application. |
| Whitespace | Default PHP `trim` preserves a nonbreaking space. Rust `str::trim` removes it. See the [library example](../guides/library.md). |
| Prefix removal | `ltrim("ABBA42", "AB")` produces `"42"` because the second argument specifies a set of characters. A literal prefix operation would leave `"BA42"`. |

### Integer overflow in a cast

Compare the actual input types. A JSON number, a form field and a database decimal can reach the same cast through different PHP types. This probe intentionally produces a warning on PHP 8.5.

```sh
php -r 'printf("%s %d-bit\n", PHP_VERSION, PHP_INT_SIZE * 8); var_dump((int)1e19, (int)"99999999999999999999");'
```

On 64-bit PHP 8.5.12, the float produced `-8446744073709551616` and the decimal string produced `9223372036854775807`. The [PHP integer manual](https://www.php.net/manual/en/language.types.integer.php#language.types.integer.casting) leaves an out-of-range float conversion undefined and documents a warning starting in PHP 8.5. Capture how the application's error handler treats that warning. Choose an explicit Rust range check and agree on the outcome for out-of-range values. The observed negative number is specific to this runtime.

### Framework validation

- Build a small matrix for each optional field using absent, null, empty string, empty array, false, zero and `"0"`. Observe the value after middleware and after validation. Compare the effects of `nullable`, `sometimes`, `required` and `bail` where used.
- Capture the first failing field, message count, order and language. Test a validation rule backed by a database against the same seeded records on each side.
- Check whether an accepted numeric string retains its spelling when concatenated into a display value or a cache key. Include `"+1"`, `"-0"` and `" 1 "`.
- For uploads, compare how `$request->all()`, `input()` and `allFiles()` represent a file and a list of files. In a multipart form, record which value the validator sees and which value the controller eventually reads.
- For pagination, exercise a missing page, zero, a fraction, text and an out-of-range page. Agree on bounded behavior before porting any case that would fetch the entire data set.

### Why a valid CSV can fail Laravel validation

[Laravel's `mimes:csv` rule](https://laravel.com/docs/12.x/validation#rule-mimes) checks the extension inferred from the file contents. CSV parsing, MIME classification and validation of the original filename are three separate operations. In applications using [Symfony's Fileinfo guesser](https://github.com/symfony/mime/blob/7.3/FileinfoMimeTypeGuesser.php), PHP's Fileinfo extension calls its bundled libmagic. Check `php --ri fileinfo` and confirm that the HTTP worker uses the same build as the CLI. [PHP documents which libmagic versions it bundles](https://www.php.net/manual/en/fileinfo.installation.php).

For simple, unquoted rows, these detectors count commas in newline-terminated records. They inspect up to ten such records by default. The count must remain consistent across those records.

| Bundled detector | Minimum completed records | Minimum commas per record |
| --- | ---: | ---: |
| [PHP 8.2 source](https://github.com/php/php-src/blob/PHP-8.2/ext/fileinfo/libmagic/is_csv.c) | 3 | 1 |
| [PHP 8.5 source](https://github.com/php/php-src/blob/PHP-8.5/ext/fileinfo/libmagic/is_csv.c) | 2 | 2 |

This in-memory probe isolates the detector. A header counts as a record. A final line without LF does not add to the completed count.

```sh
php <<'PHP'
<?php
$magic = new finfo(FILEINFO_MIME_TYPE);
foreach ([
    'two columns' => "id,n\n1,a\n2,b\n",
    'two lines'   => "id,n,v\n1,a,2\n",
    'three lines' => "id,n,v\n1,a,2\n2,b,3\n",
    'no final LF' => "id,n,v\n1,a,2\n2,b,3",
    'one column'  => "id\n1\n2\n",
    'semicolon'   => "id;n;v\n1;a;2\n2;b;3\n",
    'blank line'  => "id,n,v\n1,a,2\n\n2,b,3\n",
    'uneven rows' => "id,n,v\n1,a,2\n2,b\n",
] as $label => $bytes) {
    printf("%-14s %s\n", $label, $magic->buffer($bytes));
}
PHP
```

On PHP 8.5.12 with libmagic 5.46, `two lines`, `three lines` and `no final LF` returned `text/csv`. All the other samples returned `text/plain`. A two-column export is an especially useful version check. In the application test, pass the same synthetic bytes through the actual validator and capture the MIME type, guessed extension, rule outcome and number of imported rows. A fake upload configured to return a preset MIME type skips the detector.

### Image rules and filenames

Use inert fixtures in local framework tests. Compare the rule names that failed and their order as well as the final result.

- [Laravel 11's validator](https://github.com/laravel/framework/blob/11.x/src/Illuminate/Validation/Concerns/ValidatesAttributes.php) included SVG in `image` and returned early from `dimensions` for a recognized SVG MIME type. [Laravel 12 changed the default](https://laravel.com/docs/12.x/upgrade#image-validation) to exclude SVG from `image`. Record the exact application rule and compare a plain vector rectangle with a small PNG.
- For a PNG fixture, compare the client filename, inferred extension and image dimensions separately. In [Laravel 12's validation source](https://github.com/laravel/framework/blob/12.x/src/Illuminate/Validation/Concerns/ValidatesAttributes.php), `validateMimes` also consults `shouldBlockPhpUpload`. An inert PNG carrying the client filename `sample.php` fails the usual image allowlist even if the detector identifies PNG bytes. Keep this as a filename-only unit test.

The following results came from a local Laravel 12.77.0 validator on PHP 8.5.12. Each example used a temporary file and an actual MIME detector. Repeat the matrix on the project's pinned versions before relying on it.

| Inert fixture | Detected MIME | Rule | Result |
| --- | --- | --- | --- |
| Three comma-separated columns, three complete rows | `text/csv` | `mimes:csv` | Pass |
| A vector rectangle | `image/svg+xml` | `image` | Fail |
| PNG bytes named `sample.png` | `image/png` | `image` | Pass |
| The same PNG bytes named `sample.php` | `image/png` | `image` | Fail |

## Answers

- Compare status, headers, parsed JSON and wire bytes separately. Default `json_encode` escapes slashes and non-ASCII characters. Check `JSON_UNESCAPED_UNICODE`, `JSON_UNESCAPED_SLASHES`, `JSON_PRESERVE_ZERO_FRACTION`, `serialize_precision` and the configured handling of encoding errors.
- A PHP array with consecutive integer keys starting at zero in iteration order encodes as a list. Filtering or unsetting an element can produce an object. Test empty arrays, empty objects, sparse keys and the order of fields visible to clients.
- For identifiers above the platform integer range, inspect the type after each decoding step. Compare the default result with `JSON_BIGINT_AS_STRING` if the project uses it. Avoid routing exact IDs through a floating-point representation.
- Check the actual error renderer. A request with `Accept: application/json` may receive JSON where a browser receives HTML. Catch-all routes can change a missing path's status from 404 to 405. Include `Allow`, cache headers and pagination link labels when applicable.
- Keep the intended public error shape. If an old response exposes internal diagnostics, agree on a replacement and add a regression case for that decision.

### A byte-level response fixture

Run the following with the serializer settings used by the API. [PHP's JSON encoder](https://www.php.net/manual/en/function.json-encode.php) uses both the supplied flags and `serialize_precision`.

```sh
php -d serialize_precision=-1 <<'PHP'
<?php
$values = [12.0, 1e25, 0.00001, 'é/'];
echo json_encode($values), PHP_EOL;
echo json_encode($values, JSON_PRESERVE_ZERO_FRACTION | JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES), PHP_EOL;
PHP
```

```text
[12,1.0e+25,1.0e-5,"\u00e9\/"]
[12.0,1.0e+25,1.0e-5,"é/"]
```

If Rust emits a different exponent spelling or omits the fractional zero, check the consumer. A client that inspects numeric types may distinguish `12` from `12.0`. Keep the exact bytes alongside the parsed fixture when clients depend on that distinction.

## Dates

- Record the application's time zone, the database session zone and the caller's zone. Compare an Eloquent date cast with a raw query of the same row. A model can serialize a UTC timestamp with microseconds while the raw query returns a local string.
- PHP date parsing without `!` can fill omitted components from the current clock. Try a month-only value such as February on the 31st of another month. For a date without a time, inspect the local calendar date again after UTC conversion.
- Include invalid calendar dates, leap days and month-end arithmetic. For example, adding one month to 31 January 2025 can produce 3 March in PHP. Record parser warnings and application validation outcomes separately.
- Test a skipped and a repeated local hour for applications that observe daylight saving time. Confirm whether scheduled work uses elapsed time or local wall time. Use a controlled clock and check both local midnight and UTC midnight.
- Legacy tables may contain `0000-00-00`. Decide how the Rust driver and public response represent such rows. Preserve precision through report bounds and cursor comparisons.

### Compare the same instant at each boundary

Use a UTC database session and UTC application clock for the first pass. An example row read as `2026-01-15 07:00:00` by a raw query can appear as `2026-01-15T07:00:00.000000Z` in the model response. [Eloquent's default date and datetime casts](https://laravel.com/docs/12.x/eloquent-mutators#date-casting-and-timezones) serialize to UTC with six fractional digits. Inspect custom cast formats, `serializeDate()` and API resources if the final JSON differs.

Change only the database session to UTC+02:00 and reread a pair of columns. [MySQL converts `TIMESTAMP` during retrieval](https://dev.mysql.com/doc/refman/8.4/en/datetime.html) so an instant stored at 07:00 UTC reads as 09:00 in this session. A `DATETIME` stored as 07:00 still reads as 07:00. Record the raw text and how the application interprets it before comparing the serialized result.

## MySQL

### Match the session

Compare effective values on a disposable connection from **each** application. For a pool, inspect a second connection too.

```sql
SELECT VERSION(), @@SESSION.sql_mode, @@SESSION.time_zone,
       @@SESSION.character_set_connection, @@SESSION.collation_connection;
```

- Compare these results with `config/database.php`, explicit connection initialization and any SQLx pool setup. SQL modes can change whether an oversized value is rejected or truncated with a warning.
- Check the character set of each table and connection, including a separate reporting database. Test mixed case, trailing spaces and a four-byte Unicode character. Column collation can change equality, grouping and order.
- Verify `TIMESTAMP` and `DATETIME` reads after a session time zone change. Include fractional seconds if a cursor or export relies on them.
- Record which connection serves reads, writes and reads immediately after a write. Laravel read/write configuration, sticky connections and table prefixes may affect the executed query. For CLI tools, check what happens when an unused connection is unavailable.

### Trace values through the layers

| Column or operation | Compare |
| --- | --- |
| `DECIMAL` | Driver string, model cast, trailing zeros and serialized representation. |
| `TINYINT(1)` | Integer versus boolean at the model and response boundaries. |
| `BIGINT UNSIGNED` | Values near and above the signed 64-bit maximum through PDO, Eloquent, collection deduplication and Rust decoding. |
| `LIKE` | How literal percent and underscore characters in a search term are treated. |
| `GROUP BY` | Database collation versus in-memory grouping, especially mixed-case keys and nulls. |
| Bulk inserts | Column order, placeholder count, batch boundaries, float precision, returned success value and affected row count. |

### Diagnose a mismatch

- Log a synthetic query's structure, parameter types and connection role. An integer bound against a text column can change comparisons. Laravel's table prefix can also affect aliases used alongside raw expressions.
- Add an explicit tie-breaker when order is part of the contract. Check two adjacent pages with equal sort keys. Inspect indexes and execution plans if both implementations are slow.
- A transaction belongs to its connection. A second connection writing the same rows can wait on the first. Capture lock waits, rollback outcomes and which statements ran after a failure.
- For long-running processes, repeat one prepared query before and after a test schema change. Compare statement reuse, reconnect behavior and the phase of failure. Keep connection retries separate from application retries, especially for writes with an unknown commit outcome.
- For one-shot commands, compare elapsed time and exit status when the test database is unavailable. A pool acquisition timeout and a direct connection error may reach the CLI differently.

### Two database fixtures that catch silent differences

- **A legacy parent with ID zero.** When importing a test snapshot into an `AUTO_INCREMENT` table, confirm that a stored zero survives the import. MySQL can generate a new ID for zero depending on [`NO_AUTO_VALUE_ON_ZERO`](https://dev.mysql.com/doc/refman/8.4/en/sql-mode.html#sqlmode_no_auto_value_on_zero). Check the imported IDs and child references before either application runs.
- **A batch that changes its own selection.** Seed five pending rows and process two at a time. Mark each completed row as processed. Offset pagination over the shrinking result set can skip the next pair. Compare the sequence of processed IDs with the original implementation and test the [Laravel `chunkById` pattern](https://laravel.com/docs/12.x/queries#chunking-results) using a stable key.

## Laravel's hidden behaviour

### Models and configuration

- Trace global scopes, soft deletes, casts, appended and hidden fields, timestamps, accessors and mutators. Include `boot()`, observers and middleware that runs after the response.
- Compare a no-op update, a model-level delete and a bulk query delete. Observe affected rows, timestamps, events and file operations. A mutator may modify storage during `fill()` before the SQL transaction completes.
- Some accessors run lazily during serialization. Put an invalid row late in a small export and check whether earlier valid records are already visible when the reader fails.
- Verify effective configuration with the application's normal cache settings. Compare a missing environment variable with one explicitly set to an empty string. Check locale fallback for a missing translation.
- Trace callers in jobs, console commands and HTTP handlers. They may construct requests differently. For Artisan, capture help text, output channels, exit codes and URLs generated from application configuration.

### Configuration cache and missing variables

Use one synthetic setting such as `REPORT_FORMAT=csv` in a disposable application's `.env`. Suppose `config/reports.php` defines `'format' => env('REPORT_FORMAT', 'json')`. Compare these observations in fresh processes with and without the configuration cache.

| State | `config('reports.format')` | `env('REPORT_FORMAT')` called directly |
| --- | --- | --- |
| Only in `.env`, uncached | `csv` | `csv` |
| Cache built with `csv`, no external variable at runtime | `csv` | `null` |
| Same cache, external runtime variable set to `tsv` | `csv` | `tsv` |
| Absent everywhere, uncached | `json` | `null` |

[Laravel's configuration cache](https://laravel.com/docs/12.x/configuration#configuration-caching) prevents ordinary request and Artisan startup from reloading `.env`. Process-level settings remain visible. The [`env()` helper](https://github.com/laravel/framework/blob/12.x/src/Illuminate/Support/helpers.php) defaults to null when the key is missing and no fallback is provided. Include a separate empty-string case. In Rust, preserve the difference between a missing setting, an explicitly empty value and a value already captured when the cache was built.

### Files, imports and outbound calls

- Check the selected filesystem disk and its error policy. In Lumen 9 projects, look for `FILESYSTEM_DISK` in the loaded configuration. A storage call returning false can leave the command's reported status unchanged. Compare normalized paths, public URLs and stored bytes using a local adapter.
- With Laravel Excel or PhpSpreadsheet, record how the reader is chosen from the filename and content. Try a short CSV, alternate delimiter, quoted newline, non-UTF-8 input, leading zeroes, boolean text and a row containing only zero. Record inferred cell types and row numbers after skipped rows.
- For XLSX, compare numeric and text cells, workbook date system, sheet title and visibility of empty rows. Compare the values a consumer reads as well as the generated file. See [file publication](../guides/files.md).
- Point HTTP clients at a local fake. Capture the effective method, query, content negotiation, redirect count and timeout behavior. Compare the results of a successful response with invalid JSON, a 4xx response and a transport failure. An HTTP status check alone says little about parsing or retry behavior.

For a cleanup job, compare deleting one model at a time with deleting a group via a query. [Eloquent mass deletes](https://laravel.com/docs/12.x/eloquent#deleting-models-using-queries) skip per-model deletion events. Include a simulated attachment store or a local audit sink in the comparison so a missing observer effect is visible.

For CSV readers, record the delimiter, enclosure and escape parameter for a quoted field with a comma, a literal backslash, doubled quotes and an embedded newline. Since PHP 8.4, [`fgetcsv` deprecates relying on the default escape parameter](https://www.php.net/manual/en/function.fgetcsv.php). Preserve the application's parsing rule explicitly before comparing a Rust reader.

## Encryption and cache

- For existing encrypted model fields, use the project's supported interfaces and synthetic fixtures. Compare the value each application reads after the other writes. Record whether the model expects a plain string or a serialized value and how it treats null, empty and legacy rows. Keep private material out of fixtures.
- For Redis, inspect the effective prefix, selected client, value representation and expiry. Test with PHP writing and Rust reading, then reverse the roles. Compare behavior on a missing key and an expired key.
- Exercise `Cache::remember` across a sequence of requests. Warm a product price, update the source, read it again and advance the clock past expiry. A clean cache for every request would miss stale data. See [shared caches](../guides/cache.md).

## Queues and MongoDB

- Capture the job name, payload types, priority, headers, routing and acknowledgement timing. If the queue carries serialized framework objects, plan a compatible handoff before replacing the producer. Test pending jobs from the previous release.
- For RabbitMQ, compare queue properties, publisher confirmations, unroutable messages and consumer acknowledgements as distinct observations in a disposable broker. Restart it during a rehearsal and reconcile stored work with completed work.
- Check the downstream response that causes a worker to mark a job complete. Test a temporary refusal followed by success and a repeated delivery. See [worker tests](../guides/workers.md).
- In MongoDB, preserve BSON type information in comparisons. Include integers of different widths, doubles, dates, object IDs and missing versus null fields. Compare the stored representation, the query results and the application's serialized view.

## Money

- Record units, scale, tie-breaking and when rounding occurs. Compare nine units at 0.07 against a balance of 0.63. Use decimal or integer minor-unit calculations when the business contract requires exact arithmetic. See [report fixtures](../guides/reports.md).
- Run two simultaneous reservations against one remaining unit. Check the final state from a fresh connection, including the ledger and any pending event. Use the same lock order across paths that modify the same records.
- Repeat an operation after a lost response and retry a refund while fulfillment is pending. Compare business references and total effects. Reconcile the opening balance plus ledger movements with the closing balance.
- If a change spans several stores, record where the durable decision is made and how incomplete work is recovered. Test interruption before and after that decision. See [transaction cases](../guides/transactions.md).

## The Rust service itself

- Compare first response time, total duration and peak memory on a representative large operation while another small request runs. Test cancellation and shutdown with work in flight.
- Keep errors visible through fallible conversions and explicit results. Inspect `unwrap()` and `expect()` on request and worker paths, particularly after a durable write.
- Check size and offset conversions when writing binary files. Test sparse spreadsheet rows, large quoted CSV fields and partial output writes. Measure the work done per chunk and the memory held between chunks.
- Exercise the actual deployment configuration with synthetic values. Compare quoted settings, empty strings, working directories, locale and stop timeouts. Rehearse a [return to PHP](../guides/recovery.md) using state written by Rust.
