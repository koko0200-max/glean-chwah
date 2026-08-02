"""Machine-learning operators: feature importance and clustering."""

from __future__ import annotations

from typing import Any

import numpy as np

from .base import OperatorKind, OperatorResult, register_operator


@register_operator(
    "rf_importance",
    OperatorKind.ML,
    "Random-forest feature importance for a supervised target.",
    inputs=["X", "y"],
    optional_deps=["sklearn"],
)
def rf_importance(X: Any, y: Any, n_estimators: int = 200, seed: int = 0) -> OperatorResult:
    from sklearn.ensemble import RandomForestRegressor

    XX = np.asarray(X, dtype=float)
    yy = np.asarray(y, dtype=float).ravel()
    names = list(getattr(X, "columns", [f"x{i}" for i in range(XX.shape[1])]))
    if len(names) < XX.shape[1]:
        names = [f"x{i}" for i in range(XX.shape[1])]
    model = RandomForestRegressor(n_estimators=n_estimators, random_state=seed, n_jobs=-1)
    model.fit(XX, yy)
    imp = model.feature_importances_
    findings = [{"feature": names[i], "importance": float(imp[i])} for i in np.argsort(imp)[::-1]]
    return OperatorResult(
        operator="rf_importance",
        kind=OperatorKind.ML.value,
        findings=findings,
        metrics={"oob_score": float(getattr(model, "oob_score_", float("nan")))},
        meta={"n_estimators": n_estimators},
    )


@register_operator(
    "kmeans",
    OperatorKind.ML,
    "K-means clustering with silhouette selection.",
    inputs=["X", "k"],
    optional_deps=["sklearn"],
)
def kmeans(X: Any, k: int = 3, seed: int = 0) -> OperatorResult:
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score

    XX = np.asarray(X, dtype=float)
    model = KMeans(n_clusters=k, random_state=seed, n_init=10).fit(XX)
    labels = model.labels_
    try:
        sil = float(silhouette_score(XX, labels))
    except Exception as _exc:
        sil = float("nan")
    findings = [
        {
            "cluster": int(c),
            "size": int((labels == c).sum()),
            "centroid": [float(v) for v in model.cluster_centers_[c]],
        }
        for c in range(k)
    ]
    return OperatorResult(
        operator="kmeans",
        kind=OperatorKind.ML.value,
        findings=findings,
        metrics={"inertia": float(model.inertia_), "silhouette": sil, "k": k},
        meta={},
    )


@register_operator(
    "gmm",
    OperatorKind.ML,
    "Gaussian mixture model clustering (BIC selection).",
    inputs=["X", "k"],
    optional_deps=["sklearn"],
)
def gmm(X: Any, k: int = 3, seed: int = 0) -> OperatorResult:
    from sklearn.mixture import GaussianMixture

    XX = np.asarray(X, dtype=float)
    model = GaussianMixture(n_components=k, random_state=seed, n_init=3).fit(XX)
    labels = model.predict(XX)
    findings = [
        {
            "cluster": int(c),
            "size": int((labels == c).sum()),
            "weight": float(model.weights_[c]),
            "mean": [float(v) for v in model.means_[c]],
        }
        for c in range(k)
    ]
    return OperatorResult(
        operator="gmm",
        kind=OperatorKind.ML.value,
        findings=findings,
        metrics={"bic": float(model.bic(XX)), "aic": float(model.aic(XX)), "k": k},
        meta={},
    )
