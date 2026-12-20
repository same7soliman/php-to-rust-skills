# Library functions and data types

A warehouse client treats a blank shelf label as missing. Labels can include leading zeroes. Before porting the function, decide which callers pass strings and which supply nulls or numbers. Run the test through the public entry point so that any PHP argument conversion is visible.

## Example contract

This example takes valid UTF-8 strings or null. It preserves the distinction between an empty result and a string containing zero.

```php
<?php
declare(strict_types=1);

function shelfLabel(?string $raw): ?string
{
    $label = trim($raw ?? '');
    return $label === '' ? null : $label;
}
```

The Rust version can return a borrowed slice. The explicit character set mirrors the trimming rule in this example.

```rust
fn shelf_label(raw: Option<&str>) -> Option<&str> {
    let label = raw?.trim_matches(|c| {
        matches!(c, ' ' | '\t' | '\n' | '\r' | '\0' | '\u{b}')
    });
    (!label.is_empty()).then_some(label)
}
```

| Input in JSON notation | Expected result |
| --- | --- |
| `null`, `""` or `" \t"` | `null` |
| `"0"` | `"0"` |
| `" 007\n"` | `"007"` |
| `"\u0000A\u000b"` | `"A"` |
| `"\u00a0A\u00a0"` | `"\u00a0A\u00a0"` |

## Locate a mismatch

If the last row changes, compare the characters each implementation removes. If `"0"` disappears, inspect truthiness checks in both the function and the caller. If a real caller supplies arbitrary bytes, keep a byte-oriented input boundary and add a separate invalid-encoding case before adopting `&str`.

Also compare error types and mutations of caller-owned data when the original function has those effects. A value-only fixture cannot catch a change in a by-reference argument.
