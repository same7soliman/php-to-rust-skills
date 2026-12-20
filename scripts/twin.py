#!/usr/bin/env python3
"""Send the same requests to the PHP and the Rust service and compare what comes back and what stays behind.

    python3 twin.py --demo                    # offline comparison, no servers needed
    python3 twin.py --example > plan.json     # one local GET
    python3 twin.py --example-db > db.json    # synthetic orders and database checks
    python3 twin.py plan.json [--only REGEX] [--values]

For database checks, give each service a separate identical test database. After each sequential write, the
rows named in `rows` are read from both and compared. Use --values only with synthetic inputs.

Plan:
  php, rust   url, and db: a command that reads SQL on stdin and prints a header line and tab-separated rows
              (mysql --batch, or sqlite3 -header -separator $'\\t')
  rows        name -> select, with an ORDER BY
  never       name -> select that must find nothing, e.g. charged and not stored; checked on both after each write
  ids         fields whose value may differ between the two, if the same pair always goes together
  hours       clocks in use, as hours from UTC: a time within two minutes of now on one of them is "now"
  headers     sent with every request;  compare_headers: compared in every answer
  app_key_file  file with Laravel's APP_KEY, to compare encrypted text opened (needs the `cryptography` package)
  timeout     seconds for one request, 60 by default
  requests    name, method, path, headers, body (JSON) or form (text), times (sent at once: rows are then not
              compared. Check `never` queries if provided, otherwise compare status counts only.)

A host that is neither local nor private gets GET requests only, one a second, and never `times`.
"""
import argparse, base64, collections, concurrent.futures, datetime, http.client, ipaddress, json, re, socket, ssl
import subprocess, sys, threading, time, urllib.parse

EXAMPLE = {
    "php": {"url": "http://127.0.0.1:18080"},
    "rust": {"url": "http://127.0.0.1:18081"},
    "requests": [{"name": "list", "method": "GET", "path": "/api/orders"}],
}
EXAMPLE_DB = {
    "php": {"url": "http://127.0.0.1:18080", "db": ["docker", "exec", "-i", "php-db", "mysql", "-uroot", "--batch", "--default-character-set=utf8mb4", "app"]},
    "rust": {"url": "http://127.0.0.1:18081", "db": ["docker", "exec", "-i", "rust-db", "mysql", "-uroot", "--batch", "--default-character-set=utf8mb4", "app"]},
    "headers": {"Accept": "application/json", "Authorization": "Bearer test-token"},
    "rows": {"orders": "select * from orders where account_id = 1 order by id"},
    "never": {"charged, not stored": "select l.id from wallet_logs l left join orders o on o.id = l.order_id where o.id is null"},
    "ids": ["id", "order_id"], "hours": [0, 3],
    "requests": [
        {"name": "list", "path": "/api/orders?page=2"},
        {"name": "no token", "path": "/api/orders", "headers": {"Authorization": ""}},
        {"name": "new order", "method": "POST", "path": "/api/orders", "body": {"item": 1, "amount": 2}},
        {"name": "balance for one, five at once", "method": "POST", "path": "/api/orders", "body": {"item": 1, "amount": 2}, "times": 5}]}
UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", re.I)
TIME = re.compile(r"(\d{4}-\d\d-\d\d)[T ](\d\d:\d\d:\d\d)")


def is_near(host):
    """Local or private, so a test may write to it. Every address of the name has to be."""
    found = {a[4][0].split("%")[0] for a in socket.getaddrinfo(host, None)}
    return all(ipaddress.ip_address(a).is_private or ipaddress.ip_address(a).is_loopback for a in found)


class Side:
    def __init__(self, name, spec, timeout):
        self.name, self.db, self.timeout = name, spec.get("db"), timeout
        self.url = urllib.parse.urlsplit(spec["url"])
        self.near = is_near(self.url.hostname)

    def ask(self, r, headers):
        h = {k: v for k, v in (headers | r.get("headers", {})).items() if v != ""}
        body = r.get("form")
        if "body" in r:
            body = json.dumps(r["body"], ensure_ascii=False)
            h.setdefault("Content-Type", "application/json")
        kind = http.client.HTTPSConnection if self.url.scheme == "https" else http.client.HTTPConnection
        c = kind(self.url.hostname, self.url.port, timeout=self.timeout, **({"context": ssl.create_default_context()} if self.url.scheme == "https" else {}))
        try:
            path = urllib.parse.quote(self.url.path.rstrip("/") + r["path"], safe="%/?&=+,:;@!$'()*~#[]")  # as given, but ASCII
            c.request(r.get("method", "GET"), path, None if body is None else body.encode(), h)
            a = c.getresponse()
            return a.status, {k.lower(): self.unnamed(v) for k, v in a.getheaders()}, self.unnamed(a.read().decode("latin-1")).encode("latin-1")
        except (OSError, http.client.HTTPException) as e:
            return 0, {}, type(e).__name__.encode()
        finally:
            c.close()

    def unnamed(self, text):
        """Links in an answer name the service itself, so its address is no difference."""
        for slash in ("/", "\\/"):
            text = text.replace(f":{slash}{slash}{self.url.netloc}", f":{slash}{slash}this-service")
        return text

    def rows(self, sql):
        p = subprocess.run(self.db, input=sql, capture_output=True, text=True)
        if p.returncode:
            sys.exit(f"{self.name} database: {p.stderr.strip()[-300:]}")
        lines = p.stdout.split("\n")[:-1]
        return [dict(zip(lines[0].split("\t"), l.split("\t"))) for l in lines[1:]]


class Compare:
    def __init__(self, plan):
        self.ids, self.hours, self.pairs = set(plan.get("ids", [])), plan.get("hours", [0]), {}
        self.skipped = collections.Counter()
        self.open = None
        if "app_key_file" in plan:
            from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
            text = open(plan["app_key_file"]).read().strip()
            key = base64.b64decode(text[text.rindex("base64:") + 7:])

            def opened(v):
                p = json.loads(base64.b64decode(v))
                d = Cipher(algorithms.AES(key), modes.CBC(base64.b64decode(p["iv"]))).decryptor()
                raw = d.update(base64.b64decode(p["value"])) + d.finalize()
                return raw[:-raw[-1]]
            self.open = opened

    def same_pair(self, kind, a, b):
        """Two new ids agree if neither was ever seen with another partner."""
        return self.pairs.setdefault((kind, "php", a), b) == b and self.pairs.setdefault((kind, "rust", b), a) == a

    def is_now(self, text):
        m = TIME.match(text)
        if not m:
            return False
        at = datetime.datetime.fromisoformat(f"{m[1]}T{m[2]}") if m[1] > "0001" else datetime.datetime.min
        now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        return any(abs((at - now).total_seconds() - h * 3600) < 120 for h in self.hours)

    def diff(self, a, b, path="", field=""):
        if a == b and type(a) is type(b) and not isinstance(a, (dict, list)):
            return []
        if isinstance(a, dict) and isinstance(b, dict):
            out = [(f"{path}.{k} only in php", a[k], None) for k in a if k not in b] + [(f"{path}.{k} only in rust", None, b[k]) for k in b if k not in a]
            if not out and list(a) != list(b):
                out = [(f"{path or '.'} order of keys", list(a), list(b))]
            return out + [d for k in a if k in b for d in self.diff(a[k], b[k], f"{path}.{k}", k)]
        if isinstance(a, list) and isinstance(b, list):
            if len(a) != len(b):
                return [(f"{path} length {len(a)}/{len(b)}", None, None)]
            return [d for x, y in zip(a, b) for d in self.diff(x, y, path + "[]", field)]
        if type(a) is not type(b):
            return [(f"{path} type {type(a).__name__}/{type(b).__name__}", a, b)]
        if field in self.ids and self.same_pair(field, a, b):
            self.skipped["ids that differ in a consistent way"] += 1
            return []
        if isinstance(a, str):
            if UUID.fullmatch(a) and UUID.fullmatch(b) and self.same_pair("uuid", a, b):
                return []
            if self.is_now(a) and self.is_now(b):
                return []
            if a.startswith("eyJpdiI6") and b.startswith("eyJpdiI6"):
                if not self.open:
                    self.skipped["encrypted values that could not be compared (give app_key_file)"] += 1
                    return []
                if self.open(a) == self.open(b):
                    return []
        return [(path, a, b)]

    def answers(self, x, y, headers):
        if x[0] != y[0]:
            return [(f"status {x[0]}/{y[0]}", x[2][:300], y[2][:300])]
        out = [(f"header {h}", x[1].get(h), y[1].get(h)) for h in headers if x[1].get(h) != y[1].get(h)]
        try:
            a, b = json.loads(x[2]), json.loads(y[2])
        except ValueError:
            return out + ([] if x[2] == y[2] else [("body, not JSON", x[2][:80], y[2][:80])])
        found = self.diff(a, b)
        if not found and a == b and x[2] != y[2]:
            found = [("same values written with other bytes", x[2][:80], y[2][:80])]
        return out + found


def at_once(side, request, headers, n):
    gate = threading.Barrier(n)

    def one(_):
        gate.wait()
        return side.ask(request, headers)[0]
    with concurrent.futures.ThreadPoolExecutor(n) as pool:
        return dict(sorted(collections.Counter(pool.map(one, range(n))).items()))


def demo():
    compare = Compare({})
    php = (200, {}, b'{"orders":[]}')
    rust = (200, {}, b'{"orders":{}}')
    mismatch = compare.answers(php, rust, [])
    if mismatch != [(".orders type list/dict", [], {})]:
        raise ValueError("demo failed to detect the expected array/object difference")
    field, expected, actual = mismatch[0]
    print("DIFF list  HTTP 200")
    print(f"  {field}  PHP={expected}  Rust={actual}")
    corrected = (200, {}, b'{"orders":[]}')
    if compare.answers(php, corrected, []):
        raise ValueError("demo still reports a difference after the correction")
    print("PASS list  HTTP 200  Both responses now contain an empty array.")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plan", nargs="?")
    ap.add_argument("--only", default="", help="names of requests to send, as a regular expression")
    ap.add_argument("--values", action="store_true", help="print the differing values too")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--example", action="store_true", help="print a local GET plan")
    mode.add_argument("--example-db", action="store_true", help="print a plan with database checks")
    mode.add_argument("--demo", action="store_true", help="compare sample replies offline")
    o = ap.parse_args()
    if o.demo or o.example or o.example_db:
        if o.plan or o.only or o.values:
            ap.error("use --demo, --example or --example-db on its own")
        if o.demo:
            return demo()
        print(json.dumps(EXAMPLE_DB if o.example_db else EXAMPLE, indent=2))
        return 0
    if not o.plan:
        ap.error("supply a plan or use --demo, --example or --example-db")
    with open(o.plan, encoding="utf-8") as source:
        plan = json.load(source)
    pattern = re.compile(o.only)
    selected = [r for r in plan["requests"] if pattern.search(r.get("name", r["path"]))]
    if not selected:
        ap.error("no requests selected. Check requests and --only")
    if any(type(r.get("times", 1)) is not int or r.get("times", 1) < 1 for r in selected):
        ap.error("times must be a positive integer")
    sides = [Side(n, plan[n], plan.get("timeout", 60)) for n in ("php", "rust")]
    compare, headers = Compare(plan), plan.get("headers", {})
    shown = [h.lower() for h in plan.get("compare_headers", ["content-type", "location", "allow"])]
    far = [s.name for s in sides if not s.near]
    if far:
        print(f"{' and '.join(far)}: not a local address, so only GET requests, one a second")
    read = all(s.db for s in sides) and not far
    if not read and (plan.get("rows") or plan.get("never")):
        ap.error("rows and never require two local or private hosts with db commands")
    statuses, same, different, skipped = collections.Counter(), 0, 0, 0

    def state():
        if not read:
            return []
        out = []
        for name, sql in plan.get("rows", {}).items():
            out += [(f"rows {name}{p}", a, b) for p, a, b in compare.diff(*(s.rows(sql) for s in sides))]
        return out

    def broken():
        return [(f"{s.name}: {name}: {len(r)} rows", None, None) for name, sql in plan.get("never", {}).items() if read for s in sides if (r := s.rows(sql))]

    if start := state():
        print("the two databases differ before the first request:", sorted({d[0] for d in start})[:8])
        return 2
    for i, r in enumerate(selected):
        name, method, n = r.get("name", r["path"]), r.get("method", "GET").upper(), r.get("times", 1)
        if far and (method != "GET" or n > 1):
            skipped += 1
            continue
        if n > 1:
            got = [at_once(s, r, headers, n) for s in sides]
            for side, counts in zip(sides, got):
                if 0 in counts:
                    raise ValueError(f"{name}: {counts[0]} HTTP connection error(s) on {side.name}")
            statuses.update(got[0])
            note = f"  answers php {got[0]} rust {got[1]}"
            if plan.get("never"):
                found = broken()
                note += "  (never queries only)"
            else:
                found = [] if got[0] == got[1] else [("status counts", got[0], got[1])]
                note += "  (status counts only, no database checks)"
        else:
            time.sleep(1 if far and i else 0)
            got = [s.ask(r, headers) for s in (sides if i % 2 else sides[::-1])]  # neither always meets a warm database
            x, y = got if i % 2 else got[::-1]
            for side, response in zip(sides, (x, y)):
                if response[0] == 0:
                    raise ValueError(f"{name}: HTTP connection error on {side.name} ({response[2].decode()})")
            statuses[x[0]] += 1
            found = compare.answers(x, y, shown) + ([] if method in ("GET", "HEAD") else state() + broken())
            note = f"  {x[0]}"
        same, different = same + (not found), different + bool(found)
        print(("ok  " if not found else "DIFF"), name + note)
        for what in list(dict.fromkeys(f[0] for f in found))[:12]:
            _, a, b = next(f for f in found if f[0] == what)
            print("      " + what + (f": php {a!s:.300} rust {b!s:.300}" if o.values and (a is not None or b is not None) else ""))
    print(f"\n{same} the same, {different} different, {skipped} not sent; PHP's answers by status: {dict(sorted(statuses.items()))}")
    for what, n in compare.skipped.items():
        print(f"{n} {what}")
    if not statuses:
        print("No requests sent. Check the selected methods and hosts.")
        return 2
    if not any(200 <= s < 300 for s in statuses):
        print("No request succeeded. Check the token, the host and the settings of both services: this compares nothing yet.")
        return 2
    return int(different > 0)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, TypeError, KeyError, re.error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(2)
