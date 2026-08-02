"""Seed data — initialise dimension tables with default values.

Run once after migration to populate bases and products with 中财
baseline data.
"""

from __future__ import annotations

SEED_BASES: list[dict] = [
    {"code": "GD", "name": "广东", "region": "华南"},
    {"code": "FJ", "name": "福建", "region": "华南"},
    {"code": "ZJ", "name": "浙江", "region": "华东"},
    {"code": "JS", "name": "江苏", "region": "华东"},
    {"code": "SD", "name": "山东", "region": "华北"},
    {"code": "AH", "name": "安徽", "region": "华东"},
    {"code": "TJ", "name": "天津", "region": "华北"},
]

SEED_PRODUCTS: list[dict] = [
    {"sku": "GC-PVC-001", "name": "PVC管材", "category": "管材", "unit": "米"},
    {"sku": "GJ-PVC-001", "name": "PVC管件", "category": "管件", "unit": "个"},
    {"sku": "XC-PE-001", "name": "PE型材", "category": "型材", "unit": "米"},
    {"sku": "GC-PPR-001", "name": "PPR管材", "category": "管材", "unit": "米"},
    {"sku": "GJ-PPR-001", "name": "PPR管件", "category": "管件", "unit": "个"},
    {"sku": "GC-PE-001", "name": "PE管材", "category": "管材", "unit": "米"},
    {"sku": "GC-PE-RT-001", "name": "PE-RT地源热泵管", "category": "管材", "unit": "米"},
]
