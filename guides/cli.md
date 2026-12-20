# Command-line interfaces

An inventory import command reads one SKU per line, writes accepted values to stdout and sends diagnostics to stderr. Another process consumes stdout directly. A new progress message on that channel can corrupt the next import.

## Capture the process contract

Record the exact argument array, working directory, input bytes, environment settings that affect output, exit status and both output streams. Use separate disposable workspaces if the command writes files. Include a case with no final newline.

For a read-only example, replace the two command arrays below with local PHP and Rust entry points. Run the script with Python 3 from the project root. A timeout or a missing executable fails the run.

```python
import subprocess

php = ["php", "bin/catalog.php", "validate"]
rust = ["target/debug/catalog", "validate"]

def run(command, payload):
    result = subprocess.run(command, input=payload, capture_output=True, timeout=5)
    return result.returncode, result.stdout, result.stderr

for case, payload in enumerate([b"", b"007\n", b"A\r\nB", b"A\n!\n"]):
    left, right = run(php, payload), run(rust, payload)
    for name, a, b in zip(("exit", "stdout", "stderr"), left, right):
        if a != b:
            raise SystemExit(f"case {case} differs on {name}")
```

## Check the caller's expectations

- For a known valid input, assert the expected successful exit and exact records. This catches two commands that both fail to start their application.
- For a failure on line two, record whether the first record is already visible. Match the line number, exit status and output channel.
- Exercise `--help`, an unknown flag and a filename containing spaces. Pass each path as a single argument.

If comparisons fail only in a pipeline, inspect terminal detection, buffering, color and trailing newlines. For large inputs use separate output files and stream the comparison. The example keeps both outputs in memory.
