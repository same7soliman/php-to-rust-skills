# Streaming records

A catalog feed emits newline-delimited UTF-8 records. The example reader accepts LF and CRLF and emits a final nonempty record at end of input. A transport can split a character or the two bytes of a CRLF pair across reads.

## Vary the chunks while keeping the bytes fixed

Store the exact byte sequence alongside the expected decoded records. In the example below, `decode` is your adapter. It accepts a sequence of byte chunks, signals end of input once and yields the decoded strings.

```python
def check_reader(decode):
    data = "tea\r\ncafé\nrice 🍚".encode("utf-8")
    expected = ["tea", "café", "rice 🍚"]
    layouts = [[data], [data[i:i+1] for i in range(len(data))]]
    layouts.extend([data[:i], data[i:]] for i in range(1, len(data)))
    for case, chunks in enumerate(layouts):
        if list(decode(chunks)) != expected:
            raise AssertionError(f"chunk layout {case} changed the records")
```

Run the same layouts against both adapters. To force these boundaries, feed the decoder directly. Socket writes can be merged or split by the operating system.

## Extend the fixture

- End immediately after LF, with two consecutive LFs, and halfway through a multibyte character. Record the empty-line and incomplete-input rules separately.
- Feed a record at the size limit and another one byte longer. Compare the error position and whether earlier records remain visible.
- Pause consumption after record one. Inspect how far the producer reads ahead and whether cancellation releases the input. Use a generated large feed to measure peak memory separately from the small correctness fixture.

If only single-byte reads fail, inspect the carry buffer for partial characters and delimiters. If the last record appears only with a newline, inspect the end-of-input flush.
