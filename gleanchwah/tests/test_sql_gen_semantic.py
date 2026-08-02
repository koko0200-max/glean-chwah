"""Tests — SQLGenerator schema-driven semantic parsing (F6 closure)."""

from gleanchwah.engine.sql_gen import SQLGenerator

SCHEMA = {
    "sales": {
        "description": "销售事实表 sales fact table",
        "columns": [
            {"name": "amount", "type": "real", "comment": "销售额/金额", "is_measure": True},
            {"name": "quantity", "type": "integer", "comment": "数量", "is_measure": True},
            {"name": "region", "type": "text", "comment": "地区"},
            {"name": "product_line", "type": "text", "comment": "产品线"},
            {"name": "month", "type": "text", "comment": "月份"},
        ],
    }
}


def _gen(query, **kw):
    return SQLGenerator(schema=SCHEMA, **kw).generate(query)


def test_english_aggregation_and_group():
    res = _gen("average sales amount by region")
    assert res.validated
    assert "AVG(amount)" in res.sql, res.sql
    assert "GROUP BY region" in res.sql, res.sql
    assert res.tables_used == ["sales"]
    assert res.confidence >= 0.6, res.confidence


def test_chinese_aggregation_and_group():
    res = _gen("按地区统计销售额总和")
    assert res.validated
    assert "SUM(amount)" in res.sql, res.sql
    assert "GROUP BY region" in res.sql, res.sql
    assert res.confidence >= 0.6, res.confidence


def test_count_by_dimension():
    res = _gen("count of records by product_line")
    assert "COUNT(*) as count" in res.sql, res.sql
    assert "GROUP BY product_line" in res.sql, res.sql


def test_filter_extraction():
    res = _gen("sales where region = 'east'")
    assert "WHERE region = 'east'" in res.sql, res.sql


def test_order_and_limit():
    res = _gen("show top 10 amount")
    assert "ORDER BY amount DESC" in res.sql, res.sql
    assert "LIMIT 10" in res.sql, res.sql


def test_numeric_filter_comparison():
    res = _gen("sales where quantity > 100")
    assert "WHERE quantity > 100" in res.sql, res.sql


def test_no_false_aggregation_english():
    res = _gen("show admin accounts")
    assert "MIN(" not in res.sql, res.sql
    assert "COUNT(" not in res.sql, res.sql
    assert "AVG(" not in res.sql, res.sql


def test_no_false_aggregation_chinese():
    res = _gen("列出所有管理员账户")
    assert "MIN(" not in res.sql, res.sql
    assert "COUNT(" not in res.sql, res.sql
    assert "AVG(" not in res.sql, res.sql


def test_select_specific_columns_without_aggregation():
    res = _gen("show region and product_line")
    assert "region" in res.sql and "product_line" in res.sql, res.sql
    assert res.validated


def test_blocked_keyword_still_blocked():
    res = _gen("drop table sales")
    assert res.validated is False
    assert "BLOCKED" in res.sql
