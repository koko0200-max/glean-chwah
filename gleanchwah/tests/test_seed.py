"""测试 gleanchwah.data.seed — 种子数据定义。"""

from __future__ import annotations

from gleanchwah.data.seed import SEED_BASES, SEED_PRODUCTS

# ── SEED_BASES ─────────────────────────────────────────────────────────────


def test_seed_bases_not_empty():
    """测试种子基地数据不为空。"""
    assert len(SEED_BASES) > 0


def test_seed_bases_structure():
    """测试每个基地记录包含必需字段。"""
    required_keys = {"code", "name", "region"}
    for base in SEED_BASES:
        assert required_keys.issubset(base.keys()), f"基地 {base} 缺少必需字段"


def test_seed_bases_unique_codes():
    """测试基地 code 唯一。"""
    codes = [b["code"] for b in SEED_BASES]
    assert len(codes) == len(set(codes))


def test_seed_bases_regions_valid():
    """测试基地区域值在有效范围内。"""
    valid_regions = {"华南", "华东", "华北", "华中", "西南", "西北", "东北"}
    for base in SEED_BASES:
        assert base["region"] in valid_regions, f"基地 {base['code']} 区域值无效: {base['region']}"


def test_seed_bases_codes_format():
    """测试基地 code 为两位数大写字母。"""
    for base in SEED_BASES:
        assert len(base["code"]) == 2
        assert base["code"].isupper()
        assert base["code"].isalpha()


# ── SEED_PRODUCTS ──────────────────────────────────────────────────────────


def test_seed_products_not_empty():
    """测试种子产品数据不为空。"""
    assert len(SEED_PRODUCTS) > 0


def test_seed_products_structure():
    """测试每个产品记录包含必需字段。"""
    required_keys = {"sku", "name", "category", "unit"}
    for product in SEED_PRODUCTS:
        assert required_keys.issubset(product.keys()), f"产品 {product} 缺少必需字段"


def test_seed_products_unique_sku():
    """测试产品 SKU 唯一。"""
    skus = [p["sku"] for p in SEED_PRODUCTS]
    assert len(skus) == len(set(skus))


def test_seed_products_sku_format():
    """测试产品 SKU 格式（GC-PVC-001 样式）。"""
    import re

    pattern = re.compile(r"^[A-Z]{2,3}(-[A-Z]+)+-\d{3}$")
    for product in SEED_PRODUCTS:
        assert pattern.match(product["sku"]), f"SKU 格式无效: {product['sku']}"


def test_seed_products_status_default():
    """测试产品默认状态为 active。"""
    for product in SEED_PRODUCTS:
        assert product.get("status", "active") == "active"
