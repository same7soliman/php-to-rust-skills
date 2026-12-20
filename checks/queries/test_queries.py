"""Tests for the statement-shape comparison."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"


class QueryTests(unittest.TestCase):
    def call(self, *args, status):
        proc = subprocess.run([sys.executable, str(HERE / "check.py"), *map(str, args)],
                              capture_output=True, text=True, timeout=10)
        out = proc.stdout + proc.stderr
        self.assertEqual(proc.returncode, status, out)
        self.assertNotIn("Traceback", out)
        return out

    def pair(self, php, rust, status):
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp) / "php.sql", Path(tmp) / "rust.sql"]
            for path, lines in zip(paths, (php, rust)):
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return self.call(*paths, status=status)

    def test_samples(self):
        self.call("--demo", status=0)
        self.assertIn("PASS  same statement shapes",
                      self.call(FIXTURES / "php.sql", FIXTURES / "rust-fixed.sql", status=0))
        self.assertIn("9 differences", self.call(FIXTURES / "php.sql", FIXTURES / "rust.sql", status=1))

    def test_placeholders_values_and_quoting_do_not_matter(self):
        php = ["select * from `orders` where `id` = 5 and `note` = 'x = 1 and y in (2)'"]
        for rust in ("SELECT * FROM orders WHERE id = ? AND note = ?",
                     "select * from orders where id = $1 and note = $2",
                     'SELECT * FROM "orders" WHERE "id" = 9 AND "note" = \'it\'\'s\'',
                     # mysql --batch prints the literal 'a\'b = 1' with its backslash doubled
                     "SELECT * FROM orders WHERE id = '5' AND note = 'a\\\\'b = 1'"):
            with self.subTest(rust=rust):
                self.pair(php, [rust], 0)

    def test_filters_inside_literals_are_ignored(self):
        out = self.pair(["select * from t where a = 'b = 1'"], ["select * from t where a = 'x' and b = 1"], 1)
        self.assertIn("select t [a, b]: PHP 0, Rust 1", out)

    def test_lock_clause_is_part_of_the_shape(self):
        out = self.pair(["select * from seats where id = 1 for update skip locked"],
                        ["select * from seats where id = 1 lock in share mode"], 1)
        self.assertIn("PHP #1 missing in Rust: select seats [id] for update skip locked", out)
        self.assertIn("Rust #1 extra: select seats [id] for share", out)

    def test_write_order_matters_and_read_order_does_not(self):
        reads = ["select * from a where id = 1", "select * from b where id = 2"]
        self.pair(reads, reads[::-1], 0)
        writes = ["update accounts set n = 1 where id = 1", "update orders set n = 1 where id = 2"]
        out = self.pair(writes, writes[::-1], 1)
        self.assertIn("update orders [id]", out)

    def test_savepoints_and_transaction_spelling(self):
        self.pair(["START TRANSACTION", "insert into t (a) values (1)", "COMMIT"],
                  ["begin", "INSERT INTO t (a) VALUES ($1)", "commit"], 0)
        out = self.pair(["begin", "SAVEPOINT trans2", "insert into t (a) values (1)",
                         "RELEASE SAVEPOINT trans2", "commit"],
                        ["begin", "insert into t (a) values (1)", "commit"], 1)
        self.assertIn("PHP #2 missing in Rust: savepoint", out)
        self.assertIn("PHP #4 missing in Rust: release savepoint", out)

    def test_session_setup_is_counted_but_not_compared(self):
        out = self.pair(["SET NAMES utf8mb4", "select @@session.time_zone", "select * from t where id = 1"],
                        ["select * from t where id = 2"], 0)
        self.assertIn("session setup left out: PHP 2, Rust 0", out)

    def test_invalid_input(self):
        self.call(status=2)
        self.call("--demo", "extra", status=2)
        self.call(FIXTURES / "php.sql", status=2)
        self.assertIn("Cannot read", self.call(FIXTURES / "php.sql", FIXTURES / "missing.sql", status=2))
        self.assertIn("check the capture", self.pair(["SET NAMES utf8mb4"], [""], 2))
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "log.sql"
            binary.write_bytes(b"select \xff from t")
            self.call(FIXTURES / "php.sql", binary, status=2)


if __name__ == "__main__":
    unittest.main()
