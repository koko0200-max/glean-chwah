"""测试 gleanchwah.data.repository — 统一 CRUD 层。"""

from __future__ import annotations

import pytest

from gleanchwah.data.schema import auto_migrate


@pytest.fixture
def repo(tmp_path):
    """创建测试用 Repository，带已迁移的数据库。"""
    from gleanchwah.data.repository import Repository

    db_path = str(tmp_path / "test_business.db")
    auto_migrate(db_path)
    repo = Repository(db_path)
    yield repo
    repo.close()


# ── 查询 ──────────────────────────────────────────────────────────────────


def test_query_returns_list(repo):
    """测试 query 返回字典列表。"""
    rows = repo.query("SELECT table_name FROM schema_registry")
    assert isinstance(rows, list)
    assert len(rows) > 0
    assert isinstance(rows[0], dict)


def test_query_one_returns_dict(repo):
    """测试 query_one 返回单个字典。"""
    row = repo.query_one("SELECT table_name FROM schema_registry WHERE table_name = ?", ("bases",))
    assert row is not None
    assert isinstance(row, dict)
    assert row["table_name"] == "bases"


def test_query_one_returns_none(repo):
    """测试 query_one 无结果时返回 None。"""
    row = repo.query_one("SELECT * FROM schema_registry WHERE table_name = ?", ("nonexistent",))
    assert row is None


# ── 写入 ──────────────────────────────────────────────────────────────────


def test_insert_rows(repo):
    """测试批量插入。"""
    rows = [
        {"code": "TEST1", "name": "测试基地1", "region": "华东"},
        {"code": "TEST2", "name": "测试基地2", "region": "华南"},
    ]
    count = repo.insert_rows("bases", rows)
    assert count == 2

    # 验证插入成功
    result = repo.query("SELECT name FROM bases WHERE code LIKE 'TEST%'")
    assert len(result) == 2


def test_insert_empty_rows(repo):
    """测试插入空列表返回 0。"""
    count = repo.insert_rows("bases", [])
    assert count == 0


def test_upsert_rows(repo):
    """测试 upsert（插入或更新）。"""
    rows = [{"code": "UP", "name": "更新基地", "region": "西南"}]
    # 第一次插入
    count = repo.upsert_rows("bases", rows, conflict_cols=["code"])
    assert count >= 1

    # 第二次插入相同 code 应更新
    rows[0]["name"] = "已更新基地"
    count = repo.upsert_rows("bases", rows, conflict_cols=["code"])
    assert count >= 1

    result = repo.query_one("SELECT name FROM bases WHERE code = ?", ("UP",))
    assert result["name"] == "已更新基地"


def test_upsert_empty_rows(repo):
    """测试 upsert 空列表返回 0。"""
    count = repo.upsert_rows("bases", [], conflict_cols=["code"])
    assert count == 0


def test_execute_direct_sql(repo):
    """测试直接执行 SQL。"""
    repo.execute(
        "INSERT INTO bases (code, name, region) VALUES (?, ?, ?)",
        ("EXEC", "直接执行", "华东"),
    )
    row = repo.query_one("SELECT name FROM bases WHERE code = ?", ("EXEC",))
    assert row["name"] == "直接执行"


# ── 事务 ──────────────────────────────────────────────────────────────────


def test_transaction_commit(repo):
    """测试事务提交。"""
    with repo.transaction() as tx:
        tx.execute(
            "INSERT INTO bases (code, name, region) VALUES (?, ?, ?)", ("TX1", "事务1", "华北")
        )
        tx.execute(
            "INSERT INTO bases (code, name, region) VALUES (?, ?, ?)", ("TX2", "事务2", "华北")
        )

    # 事务提交后数据应存在
    result = repo.query("SELECT name FROM bases WHERE code LIKE 'TX%'")
    assert len(result) == 2


def test_transaction_rollback(repo):
    """测试事务回滚。"""
    try:
        with repo.transaction() as tx:
            tx.execute(
                "INSERT INTO bases (code, name, region) VALUES (?, ?, ?)", ("ROLL", "回滚", "华北")
            )
            raise RuntimeError("模拟错误")
    except RuntimeError:
        pass

    # 事务回滚后数据不应存在
    row = repo.query_one("SELECT name FROM bases WHERE code = ?", ("ROLL",))
    assert row is None


# ── 表发现 ───────────────────────────────────────────────────────────────


def test_tables(repo):
    """测试列出所有注册的表。"""
    tables = repo.tables()
    assert len(tables) > 0
    table_names = [t["table_name"] for t in tables]
    assert "bases" in table_names
    assert "products" in table_names
    assert "shipments" in table_names


def test_columns(repo):
    """测试获取表的列信息。"""
    columns = repo.columns("bases")
    assert len(columns) > 0
    col_names = [c["name"] for c in columns]
    assert "code" in col_names
    assert "name" in col_names


def test_columns_nonexistent_table(repo):
    """测试获取不存在表的列信息返回空列表。"""
    columns = repo.columns("nonexistent_table")
    assert columns == []


# ── 导出 ──────────────────────────────────────────────────────────────────


def test_export_csv(repo):
    """测试导出 CSV。"""
    repo.insert_rows("bases", [{"code": "CSV1", "name": "CSV导出", "region": "华东"}])
    csv_str = repo.export_csv("SELECT code, name, region FROM bases WHERE code = ?", ("CSV1",))
    assert "CSV导出" in csv_str
    assert csv_str.startswith("code,name,region")


def test_export_csv_empty(repo):
    """测试空结果导出 CSV 返回空字符串。"""
    csv_str = repo.export_csv("SELECT * FROM bases WHERE code = ?", ("NONEXISTENT",))
    assert csv_str == ""


# ── 标识符验证 ────────────────────────────────────────────────────────────


def test_invalid_table_identifier(repo):
    """测试注入式的表名被拒绝。"""
    with pytest.raises(ValueError, match="Invalid table identifier"):
        repo.insert_rows("bases; DROP TABLE bases;--", [{"code": "X"}])

    with pytest.raises(ValueError, match="Invalid column identifier"):
        repo.insert_rows("bases", [{"code);--": "X"}])


def test_empty_insert_rows_skips_validation(repo):
    """测试空行插入跳过列验证。"""
    count = repo.insert_rows("bases", [])
    assert count == 0
