# Compare PHP and Rust command-line programs

A shop charges 1,250 cents per item. At ten items the price drops to 1,000 cents **for every item**. A port that uses `> 10` instead of `>= 10` overcharges a customer ordering exactly ten items by 2,500 cents.

## Run the exercise

From the repository root on macOS or Linux, use Python 3.9+, PHP CLI 8.0+ and Rust 1.58+ (`rustc`) on your PATH. No packages or network access are needed.

```sh
python3 checks/cli/check.py --demo
```

The checker builds [quote.rs](quote.rs) in a temporary directory and runs it alongside [quote.php](quote.php). Each program reads a quantity from the command line and an item name from standard input. The [ten cases](plan.json) cover the discount boundary, Unicode, line endings, invalid quantities and malformed names. A successful run ends with `10 cases, 0 failed`.

**Try breaking the port.** Make a scratch copy of this directory. In its [quote.rs](quote.rs), change `quantity >= 10` to `quantity > 10` and run `python3 check.py --demo` from the copy. Look for `FAIL discount starts at ten`. Restore the comparison and rerun to check the fix.

## Bring your own programs

Save a JSON plan beside your PHP script and compiled Rust binary. This example `prices.json` assumes both tools take a product ID and read a quantity from stdin.

```json
{
  "php": ["php", "{root}/price.php"],
  "rust": ["{root}/price"],
  "cases": [
    {
      "name": "ten mugs",
      "args": ["MUG"],
      "stdin": "10\n",
      "expect": {"exit": 0, "stdout": "10000\n", "stderr": ""}
    }
  ]
}
```

Run the checker with Python alone plus the runtimes your own commands need.

```sh
python3 checks/cli/check.py --plan /path/to/prices.json --timeout 5
```

- **Commands** are arrays of literal arguments. `{root}` expands to the plan's directory in each command. The checker appends the case's `args` without invoking a shell.
- **Cases** need unique names. Omitted `args` and `stdin` mean no extra arguments and empty input. Input text is encoded as UTF-8 with no extra newline.
- **Expectations** are optional. The checker always compares exit codes and the exact bytes of stdout and stderr, including final newlines. Add `expect` with all three fields to catch both programs returning the same wrong result. Nonzero exits are valid test outcomes.
- **Failures** show the case, stream, zero-based byte offset and up to 32 bytes from each side. Exit code `0` means every case matched, `1` means a mismatch, and `2` means a plan or execution error. The timeout defaults to five seconds per invocation.

Run trusted commands on small synthetic inputs. Each invocation gets a fresh temporary working directory and inherits your environment. Programs can still access external files, databases and the network. The checker holds output in memory and displays excerpts on failure.

## Test the checker

```sh
python3 checks/cli/test_check.py -v
```

These Python-only tests include an intentional price mismatch, a missing newline, a changed exit code, a timeout and a pair of programs that agree on the wrong answer.
