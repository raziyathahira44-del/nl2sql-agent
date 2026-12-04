"""The SQL validator is the second safety layer after the SELECT-only database user."""
import pytest

import config
import nl2sql
from nl2sql import UnsafeSQL, validate


@pytest.mark.parametrize("sql", [
    "SELECT * FROM orders LIMIT 10",
    "select name from products limit 5",
    "WITH t AS (SELECT 1 AS x) SELECT x FROM t LIMIT 1",
])
def test_allows_read_only_queries(sql):
    assert validate(sql) == sql


def test_adds_limit_when_missing():
    assert validate("SELECT * FROM orders") == f"SELECT * FROM orders LIMIT {config.MAX_ROWS}"


def test_keeps_existing_limit():
    assert validate("SELECT * FROM orders LIMIT 3").endswith("LIMIT 3")


def test_strips_trailing_semicolon_and_whitespace():
    assert validate("  SELECT 1 LIMIT 1;  ") == "SELECT 1 LIMIT 1"


@pytest.mark.parametrize("sql", ["", "   ", ";"])
def test_rejects_empty_query(sql):
    with pytest.raises(UnsafeSQL, match="Empty"):
        validate(sql)


def test_rejects_multiple_statements():
    with pytest.raises(UnsafeSQL, match="Multiple statements"):
        validate("SELECT 1; DROP TABLE orders")


@pytest.mark.parametrize("sql", [
    "DELETE FROM orders",
    "UPDATE products SET price = 0",
    "SHOW TABLES",
    "EXPLAIN SELECT 1",
])
def test_rejects_non_select_statements(sql):
    with pytest.raises(UnsafeSQL, match="Only SELECT"):
        validate(sql)


@pytest.mark.parametrize("sql", [
    "SELECT SLEEP(10)",
    "SELECT BENCHMARK(1000000, MD5('a'))",
    "SELECT LOAD_FILE('/etc/passwd')",
    "SELECT * FROM orders INTO OUTFILE '/tmp/x'",
    "WITH x AS (SELECT 1) DELETE FROM orders",
])
def test_rejects_forbidden_keywords_inside_select(sql):
    with pytest.raises(UnsafeSQL, match="Forbidden keyword"):
        validate(sql)


def test_keyword_check_uses_whole_words():
    # Column names that merely contain a forbidden word must still be allowed.
    sql = "SELECT created_at, updated_by FROM orders LIMIT 5"
    assert validate(sql) == sql


@pytest.mark.parametrize("sql, expected", [
    ("SELECT 1; SELECT 2", "SELECT 1"),
    ("SELECT 1;", "SELECT 1"),
    ("SELECT 'a;b' AS x; SELECT 2", "SELECT 'a;b' AS x"),
    ("SELECT 'it''s; fine' AS x", "SELECT 'it''s; fine' AS x"),
    ('SELECT "x;y" AS v', 'SELECT "x;y" AS v'),
])
def test_first_statement_ignores_semicolons_inside_strings(sql, expected):
    assert nl2sql.first_statement(sql) == expected


def test_first_statement_never_lets_a_second_statement_through():
    kept = nl2sql.first_statement("SELECT 1; DROP TABLE orders")
    assert kept == "SELECT 1"
    assert validate(kept) == f"SELECT 1 LIMIT {config.MAX_ROWS}"


@pytest.mark.parametrize("func", ["CURDATE()", "curdate( )", "NOW()", "CURRENT_DATE", "CURRENT_DATE()",
                                  "CURRENT_TIMESTAMP()", "SYSDATE()"])
def test_pin_today_replaces_real_clock_with_reference_date(func):
    sql = f"SELECT 1 FROM orders WHERE order_date >= DATE_SUB({func}, INTERVAL 1 YEAR)"
    assert nl2sql.pin_today(sql, "2026-11-30") == (
        "SELECT 1 FROM orders WHERE order_date >= DATE_SUB(DATE('2026-11-30'), INTERVAL 1 YEAR)")


def test_pin_today_leaves_columns_with_similar_names_alone():
    sql = "SELECT current_date_label, now_playing FROM t"
    assert nl2sql.pin_today(sql, "2026-11-30") == sql
