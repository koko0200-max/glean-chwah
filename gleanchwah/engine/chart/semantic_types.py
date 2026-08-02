"""Semantic type system — Flint-compatible type inference.

Ports the core of Flint's 70+ semantic type system to Python.  Each
semantic type carries hints about how a data column should be encoded
(scale type, sort order, aggregation, format).

When ``flint-py`` is released, this module can be replaced by importing
Flint's native type registry.  Until then, this Python re-implementation
covers the most common 40+ types and provides an extensible registry.

Reference: https://microsoft.github.io/flint-chart/
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


# ── Type categories ─────────────────────────────────────────────────────────

CATEGORY_QUANTITATIVE = "quantitative"
CATEGORY_TEMPORAL = "temporal"
CATEGORY_ORDINAL = "ordinal"
CATEGORY_NOMINAL = "nominal"


# ── Type hint ───────────────────────────────────────────────────────────────


@dataclass
class TypeHint:
    """Layout/encoding hints derived from a semantic type.

    Attributes:
        scale: Recommended scale type (``linear``, ``log``, ``band``,
            ``time``, ``point``).
        sort: Default sort order (``ascending``, ``descending``,
            ``nominal``).
        aggregate: Default aggregation function (``sum``, ``mean``,
            ``count``, ``none``).
        format: Number/date format string (e.g. ``"$,.2f"``, ``"%Y-%m-%d"``).
        category: High-level category for layout decisions.
    """

    scale: str = "linear"
    sort: str = "nominal"
    aggregate: str = "none"
    format: str = ""
    category: str = CATEGORY_NOMINAL


# ── Registry ────────────────────────────────────────────────────────────────


class SemanticTypeRegistry:
    """Registry of semantic types with field-name inference.

    The registry maps semantic type *names* (e.g. ``"Quantity"``,
    ``"Price"``, ``"Country"``) to :class:`TypeHint` instances.  It also
    provides ``infer_from_field_name()`` which guesses the semantic type
    of a data column from its name — this is the Python port of Flint's
    automatic semantic type detection.

    Usage::

        reg = SemanticTypeRegistry()
        hint = reg.get_hint("Price")
        # → TypeHint(scale="linear", format="$,.2f", category="quantitative")

        stype = reg.infer_from_field_name("revenue")
        # → "Price"
    """

    # ── Core type definitions ───────────────────────────────────────────
    # Keyed by semantic type name.  Each entry is a TypeHint.
    _TYPES: dict[str, TypeHint] = {
        # ── Quantitative ──────────────────────────────────────────────
        "Quantity": TypeHint(scale="linear", aggregate="sum", category=CATEGORY_QUANTITATIVE),
        "Price": TypeHint(
            scale="linear", aggregate="sum", format="$,.2f", category=CATEGORY_QUANTITATIVE
        ),
        "Cost": TypeHint(
            scale="linear", aggregate="sum", format="$,.2f", category=CATEGORY_QUANTITATIVE
        ),
        "Revenue": TypeHint(
            scale="linear", aggregate="sum", format="$,.2f", category=CATEGORY_QUANTITATIVE
        ),
        "Profit": TypeHint(
            scale="linear", aggregate="sum", format="$,.2f", category=CATEGORY_QUANTITATIVE
        ),
        "Temperature": TypeHint(
            scale="linear", aggregate="mean", format=".1f°", category=CATEGORY_QUANTITATIVE
        ),
        "Percentage": TypeHint(
            scale="linear", aggregate="mean", format=".1f%", category=CATEGORY_QUANTITATIVE
        ),
        "Probability": TypeHint(
            scale="linear", aggregate="mean", format=".2f", category=CATEGORY_QUANTITATIVE
        ),
        "Ratio": TypeHint(
            scale="linear", aggregate="mean", format=".2f", category=CATEGORY_QUANTITATIVE
        ),
        "Count": TypeHint(
            scale="linear", aggregate="sum", format=",.0f", category=CATEGORY_QUANTITATIVE
        ),
        "Amount": TypeHint(
            scale="linear", aggregate="sum", format=",.2f", category=CATEGORY_QUANTITATIVE
        ),
        "Area": TypeHint(
            scale="linear", aggregate="sum", format=",.2f", category=CATEGORY_QUANTITATIVE
        ),
        "Volume": TypeHint(
            scale="linear", aggregate="sum", format=",.2f", category=CATEGORY_QUANTITATIVE
        ),
        "Distance": TypeHint(
            scale="linear", aggregate="sum", format=",.2f", category=CATEGORY_QUANTITATIVE
        ),
        "Weight": TypeHint(
            scale="linear", aggregate="sum", format=",.2f", category=CATEGORY_QUANTITATIVE
        ),
        "Speed": TypeHint(
            scale="linear", aggregate="mean", format=",.1f", category=CATEGORY_QUANTITATIVE
        ),
        "Score": TypeHint(
            scale="linear", aggregate="mean", format=".1f", category=CATEGORY_QUANTITATIVE
        ),
        "Duration": TypeHint(scale="linear", aggregate="sum", category=CATEGORY_QUANTITATIVE),
        # ── Temporal ──────────────────────────────────────────────────
        "Date": TypeHint(scale="time", category=CATEGORY_TEMPORAL, format="%Y-%m-%d"),
        "Time": TypeHint(scale="time", category=CATEGORY_TEMPORAL, format="%H:%M:%S"),
        "DateTime": TypeHint(scale="time", category=CATEGORY_TEMPORAL, format="%Y-%m-%d %H:%M"),
        "Timestamp": TypeHint(scale="time", category=CATEGORY_TEMPORAL, format="%Y-%m-%d %H:%M:%S"),
        "Month": TypeHint(scale="band", category=CATEGORY_TEMPORAL),
        "Quarter": TypeHint(scale="band", category=CATEGORY_TEMPORAL),
        "Year": TypeHint(scale="band", category=CATEGORY_TEMPORAL),
        "DayOfWeek": TypeHint(scale="band", category=CATEGORY_TEMPORAL),
        "Hour": TypeHint(scale="band", category=CATEGORY_TEMPORAL),
        # ── Ordinal ───────────────────────────────────────────────────
        "Rank": TypeHint(scale="band", sort="ascending", category=CATEGORY_ORDINAL),
        "Rating": TypeHint(scale="band", sort="ascending", category=CATEGORY_ORDINAL),
        "Level": TypeHint(scale="band", sort="ascending", category=CATEGORY_ORDINAL),
        "Priority": TypeHint(scale="band", sort="ascending", category=CATEGORY_ORDINAL),
        "Grade": TypeHint(scale="band", sort="ascending", category=CATEGORY_ORDINAL),
        "Age": TypeHint(scale="linear", aggregate="mean", category=CATEGORY_QUANTITATIVE),
        # ── Nominal ───────────────────────────────────────────────────
        "Category": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "Country": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "State": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "City": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "Region": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "Name": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "Label": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "Type": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "Group": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "Status": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "Gender": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "Department": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "Product": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "Brand": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "SKU": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        # ── Geographic ────────────────────────────────────────────────
        "Latitude": TypeHint(scale="linear", category=CATEGORY_QUANTITATIVE),
        "Longitude": TypeHint(scale="linear", category=CATEGORY_QUANTITATIVE),
        "ZipCode": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        # ── Identifier ────────────────────────────────────────────────
        "ID": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "UUID": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "URL": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "Email": TypeHint(scale="band", category=CATEGORY_NOMINAL),
        "Phone": TypeHint(scale="band", category=CATEGORY_NOMINAL),
    }

    # ── Field-name → semantic type mapping ─────────────────────────────
    # Keys are lowercased field names; values are semantic type names.
    _FIELD_HINTS: dict[str, str] = {
        # Quantitative
        "weight": "Weight",
        "height": "Quantity",
        "length": "Distance",
        "width": "Distance",
        "size": "Quantity",
        "amount": "Amount",
        "quantity": "Quantity",
        "total": "Quantity",
        "sum": "Quantity",
        "avg": "Quantity",
        "average": "Quantity",
        "mean": "Quantity",
        "min": "Quantity",
        "max": "Quantity",
        "median": "Quantity",
        "count": "Count",
        "num": "Count",
        "number": "Count",
        "volume": "Volume",
        "area": "Area",
        "distance": "Distance",
        "speed": "Speed",
        "velocity": "Speed",
        # Price / monetary
        "price": "Price",
        "cost": "Cost",
        "revenue": "Revenue",
        "profit": "Profit",
        "income": "Price",
        "expense": "Price",
        "budget": "Price",
        "salary": "Price",
        "fee": "Price",
        "tax": "Price",
        "discount": "Price",
        "margin": "Percentage",
        "rate": "Percentage",
        "ratio": "Ratio",
        "percent": "Percentage",
        "percentage": "Percentage",
        "probability": "Probability",
        # Temporal
        "date": "Date",
        "time": "Time",
        "datetime": "DateTime",
        "timestamp": "Timestamp",
        "month": "Month",
        "quarter": "Quarter",
        "year": "Year",
        "day": "DayOfWeek",
        "hour": "Hour",
        "created_at": "DateTime",
        "updated_at": "DateTime",
        "start_date": "Date",
        "end_date": "Date",
        # Ordinal
        "rank": "Rank",
        "rating": "Rating",
        "level": "Level",
        "priority": "Priority",
        "grade": "Grade",
        "score": "Score",
        "age": "Age",
        # Nominal
        "category": "Category",
        "type": "Type",
        "group": "Group",
        "label": "Label",
        "name": "Name",
        "title": "Name",
        "status": "Status",
        "gender": "Gender",
        "sex": "Gender",
        "department": "Department",
        "product": "Product",
        "brand": "Brand",
        "sku": "SKU",
        "country": "Country",
        "nation": "Country",
        "city": "City",
        "state": "State",
        "region": "Region",
        "latitude": "Latitude",
        "lat": "Latitude",
        "longitude": "Longitude",
        "lng": "Longitude",
        "lon": "Longitude",
        "zipcode": "ZipCode",
        "postal": "ZipCode",
        "id": "ID",
        "uuid": "UUID",
        "url": "URL",
        "email": "Email",
        "phone": "Phone",
        # Supply-chain specific
        "base": "Category",
        "warehouse": "Category",
        "supplier": "Name",
        "customer": "Name",
        "shortage_rate": "Percentage",
        "freight_cost": "Price",
        "cost_per_unit": "Price",
        "inventory": "Quantity",
        "order_qty": "Quantity",
        "shipment_qty": "Quantity",
        "sales": "Quantity",
        "profit_margin": "Percentage",
        "growth_rate": "Percentage",
    }

    # ── Inference cache (invalidated on register / register_field_hint) ──
    _inference_cache: dict[str, str] = {}

    # ── Chinese aliases ────────────────────────────────────────────────
    _CN_FIELD_HINTS: dict[str, str] = {
        "价格": "Price",
        "成本": "Cost",
        "收入": "Revenue",
        "利润": "Profit",
        "金额": "Amount",
        "数量": "Quantity",
        "总数": "Count",
        "日期": "Date",
        "时间": "Time",
        "月份": "Month",
        "季度": "Quarter",
        "年份": "Year",
        "排名": "Rank",
        "评分": "Rating",
        "等级": "Level",
        "优先级": "Priority",
        "类别": "Category",
        "类型": "Type",
        "名称": "Name",
        "状态": "Status",
        "性别": "Gender",
        "部门": "Department",
        "产品": "Product",
        "品牌": "Brand",
        "国家": "Country",
        "城市": "City",
        "省份": "State",
        "地区": "Region",
        "基地": "Category",
        "仓库": "Category",
        "供应商": "Name",
        "客户": "Name",
        "缺货率": "Percentage",
        "运费": "Price",
        "单件成本": "Price",
        "库存": "Quantity",
        "订单量": "Quantity",
        "发货量": "Quantity",
        "温度": "Temperature",
        "百分比": "Percentage",
        "比例": "Ratio",
        "得分": "Score",
        "年龄": "Age",
        "面积": "Area",
        "体积": "Volume",
        "距离": "Distance",
        "速度": "Speed",
        "重量": "Weight",
        # 业务特定 (中财管道等制造业)
        "总部": "Category",
        "总部名称": "Category",
        "片区": "Region",
        "片区名称": "Region",
        "机构": "Department",
        "机构名称": "Department",
        "机构代码": "ID",
        "客户名称": "Name",
        "客户代码": "ID",
        "物料名称": "Product",
        "物料代码": "ID",
        "物料编号": "ID",
        "物料编码": "ID",
        "规格": "Label",
        "规格型号": "Label",
        "报价": "Price",
        "出厂价": "Price",
        "出库价": "Price",
        "折扣": "Percentage",
        "下浮": "Percentage",
        "折前金额": "Amount",
        "折后金额": "Amount",
        "B端报价": "Price",
        "运费单号": "ID",
        "运单号": "ID",
        "省": "State",
        "市": "City",
        "区": "Region",
        "县": "Region",
        "地址": "Label",
        "到货地址": "Label",
        "发货基地": "Category",
        "发货类型": "Type",
        "订单类型": "Type",
        "订单编号": "ID",
        "订单号": "ID",
        "出库单编号": "ID",
        "出库日期": "Date",
        "业务日期": "Date",
        "原始订单日期": "Date",
        "缺货次数": "Count",
        "缺货占比": "Percentage",
        "占比": "Percentage",
        "开机率": "Percentage",
        "产能": "Quantity",
        "销量": "Quantity",
        "销售额": "Revenue",
        "发货数量": "Quantity",
        "规格数": "Count",
        "应用分类": "Category",
        "产销类别": "Category",
        "物料类别": "Category",
        "价格书产品": "Label",
        "备注": "Label",
    }

    @classmethod
    def get_hint(cls, semantic_type: str) -> TypeHint:
        """Get the :class:`TypeHint` for a semantic type name."""
        return cls._TYPES.get(semantic_type, TypeHint())

    @classmethod
    def infer_from_field_name(cls, field_name: str) -> str:
        """Infer the semantic type from a field name.

        Tries exact match, then substring match, then Chinese match.
        Returns ``"Category"`` as the default fallback.

        Results are cached; the cache is invalidated when
        :meth:`register` or :meth:`register_field_hint` is called.
        """
        if not field_name:
            return "Category"

        cached = cls._inference_cache.get(field_name)
        if cached is not None:
            return cached

        result = cls._infer_uncached(field_name)
        cls._inference_cache[field_name] = result
        return result

    @classmethod
    def _infer_uncached(cls, field_name: str) -> str:
        """Infer semantic type without consulting the cache."""
        # Exact English match
        key = field_name.lower().strip()
        if key in cls._FIELD_HINTS:
            return cls._FIELD_HINTS[key]

        # Chinese exact match
        if field_name in cls._CN_FIELD_HINTS:
            return cls._CN_FIELD_HINTS[field_name]

        # Substring match (English) — longer keys first for specificity
        for needle in sorted(cls._FIELD_HINTS, key=len, reverse=True):
            if needle in key:
                return cls._FIELD_HINTS[needle]

        # Substring match (Chinese) — longer keys first
        for cn in sorted(cls._CN_FIELD_HINTS, key=len, reverse=True):
            if cn in field_name:
                return cls._CN_FIELD_HINTS[cn]

        return "Category"

    @classmethod
    def infer_for_data(cls, data: list[dict[str, Any]]) -> dict[str, str]:
        """Infer semantic types for all fields in a dataset.

        Args:
            data: List of dict records.

        Returns:
            Mapping of field name → semantic type name.
        """
        if not data:
            return {}
        result: dict[str, str] = {}
        for key in data[0]:
            result[key] = cls.infer_from_field_name(key)
        return result

    @classmethod
    def register(cls, name: str, hint: TypeHint) -> None:
        """Register a custom semantic type."""
        cls._TYPES[name] = hint
        cls._inference_cache.clear()

    @classmethod
    def register_field_hint(cls, field_name: str, semantic_type: str) -> None:
        """Register a custom field-name → semantic type mapping."""
        cls._FIELD_HINTS[field_name.lower()] = semantic_type
        cls._inference_cache.clear()

    @classmethod
    def all_type_names(cls) -> list[str]:
        """List all registered semantic type names."""
        return sorted(cls._TYPES.keys())
