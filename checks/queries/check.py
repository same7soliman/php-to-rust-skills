#!/usr/bin/env python3
"""Compare the SQL one request ran on PHP and on Rust by statement shape, not by text."""

import argparse
from collections import Counter
import difflib
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
TRANSACTION = [
    (re.compile(r"(begin|start transaction)\b"), "begin"),
    (re.compile(r"commit\b"), "commit"),
    (re.compile(r"rollback\b"), "rollback"),
]
COMPARISON = r"(?:<=>|<=|>=|<>|!=|=|<|>)"
OPERATOR = rf"(?:{COMPARISON}|\bnot (?:in|like|between)\b|\bin\b|\bis\b|\blike\b|\bbetween\b)"
IDENT = r"(?:[a-z_][\w$]*|`[a-z_][\w$]*`)"
SAVEPOINT = re.compile(r"(savepoint|release savepoint|rollback(?: work)? to(?: savepoint)?)\b")
QUALIFIED = rf"{IDENT}(?:\.{IDENT})*"
# Compare session settings separately. A SELECT that also reads application data stays in the trace.
SESSION_VALUE = rf"(?:@@{QUALIFIED}|(?:version|database|connection_id)\(\))"
SETUP = re.compile(rf"(?:set|show|use)\b|select {SESSION_VALUE}(?: *, *{SESSION_VALUE})* *;?$")
COLUMN = re.compile(rf"(?<![\w`$])({QUALIFIED}) ?" + OPERATOR)
RIGHT_COLUMN = re.compile(rf"{COMPARISON} ?({QUALIFIED})(?![\w`$])")
LOCK = re.compile(
    r"\b(for update|for share|lock in share mode)\b"
    rf"(?: of ({QUALIFIED}(?: *, *{QUALIFIED})*))?"
    r"(?: (nowait|skip locked)\b)?")
KEYWORDS = {"and", "or", "not", "on", "when", "then", "else", "case", "end", "null", "exists",
            "true", "false", "unknown"}
TOKEN = re.compile(
    r"""'(?:[^'\\]|\\.|'')*'|"(?:[^"\\]|\\.|"")*"|`[^`]*`"""
    r"""|/\*.*?\*/|--(?=\s|$)[^\n]*|#[^\n]*|/\*|['"`]""", re.S)
CLAUSE = re.compile(
    r"[()]|(?<![`.])\b(?:where|select|order by|group by|having|limit|window|union|intersect|except"
    r"|for update|for share|lock in share mode|returning|on duplicate key update)\b")


def replace_token(match, ansi_quotes):
    token = match.group()
    if token.startswith("/*!"):
        raise ValueError("executable comments are unsupported")
    if token.startswith(("#", "--", "/*")) and token != "/*":
        return " "
    if len(token) == 1 or token == "/*":
        raise ValueError("unterminated quote or comment")
    # Preserve simple quoted names in every identifier position, including OF lists.
    # Keeping the quotes prevents a name such as `limit` from ending a WHERE clause.
    if token.startswith("`") or (ansi_quotes and token.startswith('"')):
        if not re.fullmatch(r"[a-zA-Z_][\w$]*", token[1:-1]):
            raise ValueError("unsupported quoted identifier")
        return "`" + token[1:-1] + "`"
    return "?"


def normalize(line, ansi_quotes=False):
    # Undo the escapes mysql --batch prints: \n, \t, \0 and a doubled backslash.
    sql = re.sub(r"\\([nt0\\])", lambda m: {"n": "\n", "t": " ", "0": ""}.get(m.group(1), "\\"), line)
    # A quoted comment marker is data. A quote inside a comment is inert.
    sql = TOKEN.sub(lambda match: replace_token(match, ansi_quotes), sql)
    sql = re.sub(r"(?<![\w$])(?:\$\d+|\d+(?:\.\d+)?(?:e[+-]?\d+)?)(?![\w$])", "?", sql, flags=re.I)
    sql = " ".join(sql.lower().split())
    # Avoid silently losing part of an OF list if the capture uses ANSI_QUOTES.
    if re.search(rf"\bfor (?:update|share) of (?:{QUALIFIED} *, *)*\?", sql):
        raise ValueError("expected an identifier, check the capture and --ansi-quotes setting")
    return sql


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

    def collect(fragment):
        columns.update(COLUMN.findall(fragment))
        columns.update(RIGHT_COLUMN.findall(fragment))

    for token in CLAUSE.finditer(sql):
        if active[-1]:
            collect(sql[start:token.start()])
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
        collect(sql[start:])
    # A single table may be qualified on only one side. A join needs the owner.
    joined = re.search(r"\bjoin ", sql)
    return {(c if joined else c.split(".")[-1]).replace("`", "") for c in columns - KEYWORDS}


def shape(sql):
    """Kind, tables, filtered columns and lock clause. Values and column order are left out."""
    action = SAVEPOINT.match(sql)
    if action:
        name = re.fullmatch(rf" ({IDENT}) *;?", sql[action.end():])
        if not name:
            raise ValueError("expected a simple savepoint name")
        verb = "rollback to savepoint" if sql.startswith("rollback") else action.group()
        return verb + " " + name[1].strip("`"), True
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


def read(path, ansi_quotes=False):
    statements = [normalize(line, ansi_quotes) for line in Path(path).read_text(encoding="utf-8").splitlines()]
    statements = [s for s in statements if s]
    setup = [s for s in statements if SETUP.match(s)]
    shapes = [shape(s) for s in statements if not SETUP.match(s)]
    return {"total": len(statements), "setup": len(setup),
            "ordered": [text for text, ordered in shapes if ordered],
            "reads": Counter(text for text, ordered in shapes if not ordered)}


def compare(php_path, rust_path, ansi_quotes=False):
    php = read(php_path, ansi_quotes)
    rust = read(rust_path, ansi_quotes)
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
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--demo", action="store_true", help="run the bundled examples")
    parser.add_argument("--ansi-quotes", action="store_true",
                        help="interpret double quotes as identifiers in both traces (default: strings)")
    parser.add_argument("paths", metavar="TRACE", nargs="*", help="PHP.sql followed by Rust.sql")
    options = parser.parse_args(args)
    if options.demo:
        if options.paths or options.ansi_quotes:
            parser.error("use --demo on its own")
        return demo()
    if len(options.paths) != 2:
        parser.error("provide PHP.sql and Rust.sql")
    try:
        php, rust, issues = compare(*options.paths, ansi_quotes=options.ansi_quotes)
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
