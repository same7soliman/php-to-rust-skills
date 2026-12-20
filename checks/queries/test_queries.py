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

    def pair(self, php, rust, status, *, ansi=False):
        with tempfile.TemporaryDirectory() as tmp:
            paths = [Path(tmp) / "php.sql", Path(tmp) / "rust.sql"]
            for path, lines in zip(paths, (php, rust)):
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            flags = ["--ansi-quotes"] if ansi else []
            return self.call(*flags, *paths, status=status)

    def test_samples(self):
        self.call("--demo", status=0)
        self.assertIn("PASS  same statement shapes",
                      self.call(FIXTURES / "php.sql", FIXTURES / "rust-fixed.sql", status=0))
        self.assertIn("9 differences", self.call(FIXTURES / "php.sql", FIXTURES / "rust.sql", status=1))

    def test_placeholders_values_and_quoting_do_not_matter(self):
        php = ["select * from `orders` where `id` = 5 and `note` = 'x = 1 and y in (2)'"]
        for rust in ("SELECT * FROM orders WHERE id = ? AND note = ?",
                     "select * from orders where id = $1 and note = $2",
                     # mysql --batch prints the literal 'a\'b = 1' with its backslash doubled
                     "SELECT * FROM orders WHERE id = '5' AND note = 'a\\\\'b = 1'"):
            with self.subTest(rust=rust):
                self.pair(php, [rust], 0)
        self.pair(php, ['SELECT * FROM "orders" WHERE "id" = 9 AND "note" = \'it\'\'s\''], 0, ansi=True)

    def test_double_quotes_follow_the_capture_mode(self):
        quoted = ['select * from t where "active" = status']
        literal = ["select * from t where 'active' = status"]
        self.pair(quoted, literal, 0)
        self.pair(quoted, literal, 1, ansi=True)
        self.pair(quoted, ["select * from t where `active` = status"], 0, ansi=True)

    def test_filters_inside_literals_are_ignored(self):
        out = self.pair(["select * from t where a = 'b = 1'"], ["select * from t where a = 'x' and b = 1"], 1)
        self.assertIn("select t [a, b]: PHP 0, Rust 1", out)

    def test_lock_clause_is_part_of_the_shape(self):
        out = self.pair(["select * from seats where id = 1 for update skip locked"],
                        ["select * from seats where id = 1 lock in share mode"], 1)
        self.assertIn("PHP #1 missing in Rust: select seats [id] for update skip locked", out)
        self.assertIn("Rust #1 extra: select seats [id] for share", out)

    def test_joined_locks_keep_targets_and_each_wait_policy(self):
        query = "select * from stock s join orders o on s.id=o.item_id "
        original = query + "for update of s nowait for share of o skip locked"
        for changed in ("for update of o nowait for share of s skip locked",
                        "for update of s nowait for share of s skip locked",
                        "for update of s skip locked for share of o nowait",
                        "for update nowait for share of o skip locked"):
            self.pair([original], [query + changed], 1)
        self.pair([query + "FOR UPDATE OF `s`, `o` NOWAIT"], [query + "for update of s,o nowait"], 0)
        self.pair([query + "for update of s,o"], [query + "for update of s"], 1)

    def test_quoted_keywords_are_identifiers_until_the_clause_ends(self):
        part = "select * from items"
        full = part + " where `limit` = 10 and account_id = 1 limit 20"
        self.assertIn("select items [account_id, limit]", self.pair([full], [part], 1))
        self.pair([full], [part + ' where "limit" = ? and `account_id` = ? limit 5'], 0, ansi=True)
        self.pair([full], [part + " where `limit` = ?"], 1)
        self.pair([part + " where items.`select` = ? and `or` = ?"], [part], 1)
        self.pair(["select * from `app`.`where` where `items`.`limit`=1"],
                  ["select * from `app`.`where`"], 1)

    def test_double_quoted_lock_targets_keep_the_wait_policy(self):
        query = "select * from stock s join orders o on s.id=o.item_id for update"
        one = query + ' of "s" nowait'
        self.assertIn("for update of s nowait", self.pair([one], [query], 1, ansi=True))
        self.assertIn("--ansi-quotes", self.pair([one], [query], 2))
        many = query + ' of s, "o" nowait'
        self.pair([many], [query + " of `s`, o nowait"], 0, ansi=True)
        self.pair([many], [query + " of s,o skip locked"], 1, ansi=True)
        self.pair([one], [query + ' of "o" nowait'], 1, ansi=True)
        self.pair([many], [query + " of s"], 2)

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

    def test_savepoint_reference_changes_the_rollback(self):
        prefix = ["begin", "savepoint first_write", "update stock set n=1", "savepoint second_write"]
        first = prefix + ["rollback to first_write", "commit"]
        self.pair(first, prefix + ["ROLLBACK WORK TO SAVEPOINT `first_write`", "commit"], 0)
        out = self.pair(first, prefix + ["rollback to savepoint second_write", "commit"], 1)
        self.assertIn("rollback to savepoint first_write", out)
        self.pair(prefix + ["release savepoint first_write"], prefix + ["release savepoint second_write"], 1)
        self.pair(["savepoint first_write"], ["savepoint second_write"], 1)
        self.pair(["rollback to first_write"], ["rollback to ?"], 2)

    def test_dollar_digits_in_an_identifier_survive_placeholder_normalization(self):
        self.pair(["savepoint sp$1", "update t set n=$1 where id=$2", "rollback to `sp$1`"],
                  ["savepoint `sp$1`", "update t set n=? where id=7", "rollback to sp$1"], 0)
        self.pair(["savepoint sp$1"], ["savepoint sp$2"], 1)
        self.pair(["select * from t$1 where id=$1"], ["select * from t$2 where id=? "], 1)

    def test_session_setup_is_counted_but_not_compared(self):
        out = self.pair(["SET NAMES utf8mb4", "select @@session.time_zone", "select * from t where id = 1"],
                        ["select * from t where id = 2"], 0)
        self.assertIn("session setup left out: PHP 2, Rust 0", out)

    def test_only_standalone_session_reads_are_ignored(self):
        base = ["select * from stock"]
        self.pair(["select version(), @@session.time_zone;", "select connection_id()"] + base, base, 0)
        for read in ("select version(), id from items", "select @@session.time_zone from items",
                     "select database() from items where enabled = 1", "select connection_id(), id from items"):
            with self.subTest(read=read):
                self.assertIn("select items", self.pair(base + [read], base, 1))

    def test_compared_columns_on_either_side(self):
        base = "select * from t"
        self.pair([base + " where 1=id"], [base], 1)
        self.pair([base + " where 1=id and ? < `price`"], [base + " where id=? and price>2"], 0)
        self.pair([base + " where a=b"], [base + " where a=c"], 1)

    def test_join_predicate_keeps_the_owner_of_the_column(self):
        base = "select * from items i join orders o on o.id=i.order_id where "
        self.pair([base + "i.tenant_id = 1"], [base + "o.tenant_id = 1"], 1)
        self.pair([base + "1=`i`.`tenant_id`"], [base + "i.tenant_id = ?"], 0)

    def test_comments_and_quoted_values_do_not_create_filters_or_locks(self):
        base = "select * from items where label = ?"
        for literal in ('"for update"', "'/*'", "'# -- text'", '"it""s for update"'):
            self.pair([base], [base.replace("?", literal)], 0)
        for comment in ("-- and deleted_at is null", "# and deleted_at is null",
                        "/* receiver's filter: and deleted_at is null */"):
            self.pair([base + " and deleted_at is null"], [base + " " + comment], 1)
        self.pair([base + " for update"], [base.replace("?", '"for update"')], 1)
        self.pair([base + " and id=1"], [base + r" -- ignore\n and id=1"], 0)

    def test_sort_expression_cannot_stand_in_for_a_filter(self):
        base = "select * from items where account_id=4"
        sorted_items = base + " order by deleted_at is null, id"
        self.pair([base], [sorted_items], 0)
        self.pair([base + " and deleted_at is null"], [sorted_items], 1)
        self.pair([base + " and (id in (select id from t where live=1 order by n is null))"],
                  [base + " and id in (select id from t where live=1)"], 0)

    def test_cte_write_kind_target_and_order(self):
        prefix = "with ids as (select id from staging), more as (select id from ids) "
        update = prefix + "update stock set n=1 where id in (select id from more)"
        other = update.replace("stock", "orders")
        self.assertIn("update stock", self.pair([update], [other], 1))
        self.pair([update, other], [other, update], 1)
        self.pair([update], [update.replace("n=1", "x=3")], 0)
        self.pair([update], [prefix + "delete from stock where id in (select id from more)"], 1)
        self.pair([update], [prefix + "unsupported operation"], 2)
        self.pair([update], ["with ids as (select id from staging"], 2)

    def test_table_qualifiers_matter(self):
        self.pair(["select * from archive.items"], ["select * from main.items"], 1)
        self.pair(["update archive.items set n=1"], ["update main.items set n=1"], 1)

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
