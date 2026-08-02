"""Regression guard for the engine ``__init__`` implementation split.

The OLAP / forecasting implementations moved out of their package
``__init__.py`` files into :mod:`gleanchwah.engine.olap.cube` and
:mod:`gleanchwah.engine.forecasting.trend`. This test pins the public API so a
future re-inlining would break loudly.
"""

from gleanchwah.engine.forecasting import BacktestReport, ForecastResult, TrendForecaster
from gleanchwah.engine.forecasting.trend import (
    BacktestReport as _BR,
)
from gleanchwah.engine.forecasting.trend import (
    ForecastResult as _FR,
)
from gleanchwah.engine.forecasting.trend import (
    TrendForecaster as _T,
)
from gleanchwah.engine.olap import DataCube, OLAPResult
from gleanchwah.engine.olap.cube import DataCube as _CubeDataCube
from gleanchwah.engine.olap.cube import OLAPResult as _CubeOLAPResult


def test_olap_split_resolves_to_same_objects():
    assert DataCube is _CubeDataCube
    assert OLAPResult is _CubeOLAPResult


def test_forecasting_split_resolves_to_same_objects():
    assert TrendForecaster is _T
    assert ForecastResult is _FR
    assert BacktestReport is _BR
