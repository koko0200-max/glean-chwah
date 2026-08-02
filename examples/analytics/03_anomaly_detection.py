"""Multi-method anomaly detection — z-score, rules, isolation forest.

Demonstrates: ``AnomalyDetector.add_rule()`` + ``detect()`` combining
statistical (zscore), rule-based, and ML (isolation_forest) methods.
Expected output: a summary dict and one line per detected anomaly.

Run (requires pandas; isolation_forest also needs scikit-learn):
    python examples/analytics/03_anomaly_detection.py
"""

import pandas as pd
from gleanchwah.engine.anomaly import AnomalyDetector


def sample_data() -> pd.DataFrame:
    """Normal values around 5%, with two planted anomalies."""
    rows = [{"base": f"base-{i}", "shortage_rate": 4.0 + (i % 3)}
            for i in range(20)]
    rows.append({"base": "base-X", "shortage_rate": 42.0})   # extreme spike
    rows.append({"base": "base-Y", "shortage_rate": 31.5})   # rule breach
    return pd.DataFrame(rows)


def main() -> None:
    detector = AnomalyDetector()

    # Business rules: pandas-query-style condition + severity.
    detector.add_rule("high_shortage", "shortage_rate > 30", "critical")
    detector.add_rule("elevated_shortage", "shortage_rate > 10", "warning")

    df = sample_data()

    # Run all three engines; drop "isolation_forest" if sklearn is absent.
    methods = ["zscore", "rules", "isolation_forest"]
    try:
        report = detector.detect(df, methods=methods)
    except ImportError:
        print("scikit-learn missing — falling back to zscore + rules")
        report = detector.detect(df, methods=["zscore", "rules"])

    print("Summary:", report.summary())

    for a in report.anomalies:
        print(f"[{a.severity:>8}] {a.method:<16} metric={a.metric} "
              f"value={a.value:.1f} expected≈{a.expected:.1f} "
              f"deviation={a.deviation:.2f} {a.rule_name}")


if __name__ == "__main__":
    try:
        main()
        print("\n✅ 03_anomaly_detection finished")
    except Exception as exc:
        print(f"❌ Failed: {exc}")
