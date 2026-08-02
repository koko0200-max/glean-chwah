"""Regression tests for SQLGenerator EXPLAIN precheck + schema whitelist (§5.2)."""

import sqlite3

from gleanchwah.engine.sql_gen import SQLGenerator


def test_explain_check_valid():
    gen = SQLGenerator(schema={"sales": {"columns": ["amount"]}})
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE sales (amount REAL)")
    ok, err = gen.explain_check("SELECT amount FROM sales LIMIT 10", conn)
    assert ok is True
    assert err == ""


def test_explain_check_malformed_sql():
    gen = SQLGenerator(schema={})
    conn = sqlite3.connect(":memory:")
    ok, err = gen.explain_check("SELECT FROM WHERE", conn)
    assert ok is False
    assert err  # non-empty error message


def test_explain_check_blocked_keyword():
    gen = SQLGenerator(schema={})
    conn = sqlite3.connect(":memory:")
    ok, err = gen.explain_check("DROP TABLE x", conn)
    assert ok is False
    assert "BLOCKED" in err


def test_validate_schema_access_table_whitelist():
    gen = SQLGenerator(schema={})
    ok, _ = gen.validate_schema_access("SELECT * FROM sales", {"sales"}, None)
    assert ok is True
    ok2, msg2 = gen.validate_schema_access("SELECT * FROM secret", {"sales"}, None)
    assert ok2 is False
    assert "secret" in msg2


def test_validate_schema_access_column_whitelist():
    gen = SQLGenerator(schema={})
    ok, _ = gen.validate_schema_access(
        "SELECT * FROM sales WHERE region = 'x'",
        {"sales"},
        {"region", "amount"},
    )
    assert ok is True
    ok2, msg2 = gen.validate_schema_access(
        "SELECT * FROM sales WHERE forbidden = 'x'",
        {"sales"},
        {"region", "amount"},
    )
    assert ok2 is False
    assert "forbidden" in msg2
