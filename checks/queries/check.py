#!/usr/bin/env python3
"""Compare the SQL one request ran on PHP and on Rust by statement shape, not by text."""

from collections import Counter
import difflib
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
# PHP opens a connection per request and a Rust pool does not, so session setup is left out.
# Compare session settings once, as references/traps.md describes.
SETUP = re.compile(r"(set|show|use)\b|select (@@|version\(\)|database\(\)|connection_id\(\))")
TRANSACTION = [
    (re.compile(r"(begin|start transaction)\b"), "begin"),
    (re.compile(r"commit\b"), "commit"),
    (re.compile(r"rollback to\b"), "rollback to savepoint"),
    (re.compile(r"rollback\b"), "rollback"),
    (re.compile(r"release savepoint\b"), "release savepoint"),
    (re.compile(r"savepoint\b"), "savepoint"),
]
OPERATOR = r"(?:<=>|<=|>=|<>|!=|=|<|>|\bnot (?:in|like|between)\b|\bin\b|\bis\b|\blike\b|\bbetween\b)"
IDENT = r"(?:[a-z_][\w$]*|`[a-z_][\w$]*`)"
QUALIFIED = rf"{IDENT}(?:\.{IDENT})*"
COLUMN = re.compile(rf"(?<![\w`$])({QUALIFIED}) ?" + OPERATOR)
LOCK = re.compile(
    r"\b(for update|for share|lock in share mode)\b"
    rf"(?: of ({QUALIFIED}(?: *, *{QUALIFIED})*))?"
    r"(?: (nowait|skip locked)\b)?")
KEYWORDS = {"and", "or", "not", "on", "when", "then", "else", "case", "end", "null", "exists"}
TOKEN = re.compile(
    r"""'(?:[^'\\]|\\.|'')*'|"(?:[^"\\]|\\.|"")*"|`[^`]*`"""
    r"""|/\*.*?\*/|--(?=\s|$)[^\n]*|#[^\n]*|/\*|['"`]""", re.S)
CLAUSE = re.compile(
    r"[()]|(?<![`.])\b(?:where|select|order by|group by|having|limit|window|union|intersect|except"
    r"|for update|for share|lock in share mode|returning|on duplicate key update)\b")


def replace_token(match):
    token = match.group()
    if token.startswith("/*!"):
        raise ValueError("executable comments are unsupported")
    if token.startswith(("#", "--", "/*")) and token != "/*":
        return " "
    if len(token) == 1 or token == "/*":
        raise ValueError("unterminated quote or comment")
    # Some application traces also quote simple table and column identifiers.
    if token.startswith('"') and re.fullmatch(r"[a-zA-Z_][\w$]*", token[1:-1]):
        before, after = match.string[:match.start()], match.string[match.end():]
        if (re.search(r"\b(?:from|join|into|update)\s*$", before, re.I)
                or re.match(r"\s*" + OPERATOR, after, re.I)):
            return "`" + token[1:-1] + "`"
    if token.startswith("`"):
        if not re.fullmatch(r"[a-zA-Z_][\w$]*", token[1:-1]):
            raise ValueError("unsupported quoted identifier")
        # Keep the quotes until after parsing so `limit` never ends a WHERE clause.
        return token
    return "?"


def normalize(line):
    # Undo the escapes mysql --batch prints: \n, \t, \0 and a doubled backslash.
    sql = re.sub(r"\\([nt0\\])", lambda m: {"n": "\n", "t": " ", "0": ""}.get(m.group(1), "\\"), line)
    # A quoted comment marker is data. A quote inside a comment is inert.
    sql = TOKEN.sub(replace_token, sql)
    sql = re.sub(r"\$\d+|\b\d+(?:\.\d+)?(?:e[+-]?\d+)?\b", "?", sql, flags=re.I)
    return " ".join(sql.lower().split())


def operation(sql):
    """Skip complete CTE bodies, preserving their contents for table and filter checks."""
    if not re.match(r"with\b", sql):
        return sql
    rest = re.sub(r"^with (?:recursive )?", "", sql)
    while True:
        head = re.match(IDENT + r" *(?:\([^()]*\) *)?as *\(", rest)
        if not head:
            raise ValueError("unsupported WITH clause")
        depth = 1
        for i in range(head.end(), len(rest)):
            if rest[i] == "(":
                depth += 1
            elif rest[i] == ")":
                depth -= 1
                if not depth:
                    rest = rest[i+1:].lstrip()
                    break
        else:
            raise ValueError("unclosed WITH body")
        if not rest.startswith(","):
            if not re.match(r"(?:select|update|delete|insert|replace)\b", rest):
                raise ValueError("unsupported statement after WITH")
            return rest
        rest = rest[1:].lstrip()


def filters(sql):
    # Grouped predicates inherit WHERE, nested queries start their own clauses.
    active, columns, start = [False], set(), 0
    for token in CLAUSE.finditer(sql):
        if active[-1]:
            columns.update(COLUMN.findall(sql[start:token.start()]))
        start = token.end()
        if token.group() == "(":
            active.append(active[-1])
        elif token.group() == ")":
            if len(active) == 1:
                raise ValueError("unbalanced parentheses")
            active.pop()
        else:
            active[-1] = token.group() == "where"
    if len(active) != 1:
        raise ValueError("unbalanced parentheses")
    if active[-1]:
        columns.update(COLUMN.findall(sql[start:]))
    names = {c.split(".")[-1] for c in columns} - KEYWORDS
    return {name.strip("`") for name in names}


def shape(sql):
    """Kind, tables, filtered columns and lock clause. Values and column order are left out."""
    for pattern, name in TRANSACTION:
        if pattern.match(sql):
            return name, True
    main = operation(sql)
    kind = main.split(" ", 1)[0]
    target = re.match(r"(?:update(?: low_priority| ignore)* |delete from |(?:insert|replace)\b.*?\binto )"
                      rf"({QUALIFIED})", main)
    if main != sql and kind != "select" and not target:
        raise ValueError("unsupported write target after WITH")
    tables = {t.replace("`", "") for t in re.findall(rf"\b(?:from|join) ({QUALIFIED})", sql)}
    # Place the write target first so reversing a source and destination differs.
    names = sorted(tables)
    if target:
        destination = target.group(1).replace("`", "")
        names = [destination] + sorted(tables - {destination})
    locks = LOCK.findall(sql)
    text = f"{kind} {', '.join(names) or '-'} [{', '.join(sorted(filters(sql)))}]"
    for mode, targets, wait in locks:
        text += " for share" if "share" in mode else " for update"
        if targets:
            text += " of " + ", ".join(t.strip().replace("`", "") for t in targets.split(","))
        if wait:
            text += " " + wait
    # Writes, locks and anything unusual keep their order: it decides lock waits and deadlocks.
    return text, kind != "select" or bool(locks)


def read(path):
    statements = [normalize(line) for line in Path(path).read_text(encoding="utf-8").splitlines()]
    statements = [s for s in statements if s]
    setup = [s for s in statements if SETUP.match(s)]
    shapes = [shape(s) for s in statements if not SETUP.match(s)]
    return {"total": len(statements), "setup": len(setup),
            "ordered": [text for text, ordered in shapes if ordered],
            "reads": Counter(text for text, ordered in shapes if not ordered)}


def compare(php_path, rust_path):
    php, rust = read(php_path), read(rust_path)
    if php["total"] - php["setup"] + rust["total"] - rust["setup"] == 0:
        raise ValueError("no statements on either side: check the capture before comparing")
    issues = []
    for signature in sorted(php["reads"].keys() | rust["reads"].keys()):
        if php["reads"][signature] != rust["reads"][signature]:
            issues.append(f"reads  {signature}: PHP {php['reads'][signature]}, Rust {rust['reads'][signature]}")
    matcher = difflib.SequenceMatcher(a=php["ordered"], b=rust["ordered"], autojunk=False)
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            continue
        issues += [f"order  PHP #{i + 1} missing in Rust: {php['ordered'][i]}" for i in range(i1, i2)]
        issues += [f"order  Rust #{j + 1} extra: {rust['ordered'][j]}" for j in range(j1, j2)]
    return php, rust, issues


def summary(php, rust):
    return (f"PHP {php['total']} statements, Rust {rust['total']} "
            f"(session setup left out: PHP {php['setup']}, Rust {rust['setup']})")


def demo():
    fixtures = HERE / "fixtures"
    _, _, same = compare(fixtures / "php.sql", fixtures / "rust-fixed.sql")
    _, _, drift = compare(fixtures / "php.sql", fixtures / "rust.sql")
    expected = [
        "reads  select labels [item_id]: PHP 1, Rust 3",
        "reads  select shelves [account_id, deleted_at, id]: PHP 1, Rust 0",
        "reads  select shelves [account_id, id]: PHP 0, Rust 1",
        "order  PHP #2 missing in Rust: select stock [shelf_id, sku] for update",
        "order  PHP #3 missing in Rust: select stock [shelf_id, sku] for update",
        "order  PHP #4 missing in Rust: update stock [id]",
        "order  PHP #5 missing in Rust: update stock [id]",
        "order  Rust #2 extra: update stock [shelf_id, sku]",
        "order  Rust #3 extra: update stock [shelf_id, sku]",
    ]
    if same or drift != expected:
        print("FAIL  unexpected comparison of the sample statements")
        return 1
    print("PASS  same shapes despite different values, quoting, placeholders and line breaks")
    print("PASS  detected an N+1 read: labels loaded once in PHP, three times in Rust")
    print("PASS  detected a missing soft-delete filter on shelves")
    print("PASS  detected missing row locks before the stock updates")
    return 0


def main(args):
    if args in (["--help"], ["-h"]) or len(args) not in (1, 2) or (len(args) == 1) != (args[0] == "--demo"):
        print("Usage: python3 check.py --demo | PHP.sql RUST.sql")
        return 0 if args in (["--help"], ["-h"]) else 2
    if args == ["--demo"]:
        return demo()
    try:
        php, rust, issues = compare(*args)
    except (OSError, UnicodeError):
        print("Cannot read both inputs as UTF-8 text.", file=sys.stderr)
        return 2
    except ValueError as exc:
        print(f"Invalid input: {exc}", file=sys.stderr)
        return 2
    print(summary(php, rust))
    for issue in issues:
        print(f"DIFF  {issue}")
    print(f"{len(issues)} differences" if issues else "PASS  same statement shapes")
    return int(bool(issues))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
