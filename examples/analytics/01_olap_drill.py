"""OLAP operations — drill, pivot and rank on a DataFrame.

Demonstrates: ``DataCube`` from ``gleanchwah.engine.olap`` — the same
engine the analytics agent uses for multi-dimensional analysis.
Expected output: three small result tables (drill / pivot / rank).

Run (no API key needed, requires pandas):
    python examples/analytics/01_olap_drill.py
"""

import pandas as pd
from gleanchwah.engine.olap import DataCube


def sample_data() -> pd.DataFrame:
    """Monthly shortage rates per base and product."""
    return pd.DataFrame({
        "base":     ["北京", "北京", "上海", "上海", "广州", "广州"] * 2,
        "product":  ["A", "B"] * 6,
        "month":    ["2026-01"] * 6 + ["2026-02"] * 6,
        "shortage_rate": [5.2, 7.1, 3.8, 12.4, 6.6, 4.9,
                          5.9, 8.3, 4.1, 15.2, 7.0, 5.3],
    })


def main() -> None:
    cube = DataCube(data=sample_data())
    print("Cube:", cube.describe())

    # 1. Drill-down: average shortage rate by base, then base × product.
    r1 = cube.drill(measure="shortage_rate", rows=["base", "product"],
                    agg="avg")
    print(f"\n[drill] {r1.rows}x{r1.columns}\n{r1.data}")

    # 2. Pivot: bases as rows, months as columns (crosstab).
    r2 = cube.pivot(measure="shortage_rate", rows=["base"],
                    columns="month", agg="avg")
    print(f"\n[pivot]\n{r2.data}")

    # 3. Rank: top-2 worst bases by average shortage rate.
    r3 = cube.rank(measure="shortage_rate", group_by="base",
                   top_n=2, ascending=False, agg="avg")
    print(f"\n[rank] top offenders\n{r3.data}")

    # DataCube also accepts a SQL connection string:
    #   DataCube(conn_string="sqlite:///business.db", table_name="shortages")


if __name__ == "__main__":
    try:
        main()
        print("\n✅ 01_olap_drill finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
