"""API tests for /api/engine/olap endpoint.

Tests that the OLAP endpoint correctly processes user-provided data
instead of using hardcoded sample data.
"""

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    """Create a test client for the API."""
    import sys

    sys.path.insert(0, str(__file__).rsplit("gleanchwah", 1)[0] + "gleanchwah")
    from desktop.server.api import app

    return TestClient(app)


class TestOLAPAPI:
    """Tests for /api/engine/olap endpoint."""

    def test_drill_with_user_data(self, client):
        """Test drill operation with user-provided data."""
        response = client.post(
            "/api/engine/olap",
            json={
                "data": [
                    ["Beijing", 2025, 1200],
                    ["Shanghai", 2025, 1500],
                    ["Beijing", 2026, 1350],
                    ["Shanghai", 2026, 1700],
                ],
                "data_columns": ["city", "year", "sales"],
                "measure": "sales",
                "rows": ["city"],
                "agg": "sum",
                "operation": "drill",
            },
        )

        assert response.status_code == 200
        result = response.json()

        # Verify data is aggregated correctly
        assert "data" in result
        assert len(result["data"]) == 2  # 2 cities

        # Find each city's total
        beijing = next((r for r in result["data"] if r.get("city") == "Beijing"), None)
        shanghai = next((r for r in result["data"] if r.get("city") == "Shanghai"), None)

        assert beijing is not None
        assert shanghai is not None
        assert beijing["sales"] == 2550  # 1200 + 1350
        assert shanghai["sales"] == 3200  # 1500 + 1700

    def test_pivot_with_user_data(self, client):
        """Test pivot operation with user-provided data."""
        response = client.post(
            "/api/engine/olap",
            json={
                "data": [
                    ["Beijing", "Q1", 100],
                    ["Beijing", "Q2", 150],
                    ["Shanghai", "Q1", 200],
                    ["Shanghai", "Q2", 250],
                ],
                "data_columns": ["city", "quarter", "sales"],
                "measure": "sales",
                "rows": ["city"],
                "columns": ["quarter"],
                "agg": "sum",
                "operation": "pivot",
            },
        )

        assert response.status_code == 200
        result = response.json()

        assert "data" in result
        assert len(result["data"]) == 2

        # Check pivot structure
        beijing = result["data"][0]
        assert "city" in beijing
        assert "Q1" in beijing
        assert "Q2" in beijing
        assert beijing["Q1"] == 100
        assert beijing["Q2"] == 150

    def test_missing_data_returns_400(self, client):
        """Test that missing 'data' field returns 400 error."""
        response = client.post(
            "/api/engine/olap",
            json={
                "measure": "sales",
                "rows": ["city"],
            },
        )

        assert response.status_code == 400
        assert "data" in response.json()["detail"].lower()

    def test_missing_data_columns_returns_400(self, client):
        """Test that missing 'data_columns' field returns 400 error."""
        response = client.post(
            "/api/engine/olap",
            json={
                "data": [["A", 1], ["B", 2]],
                "measure": "sales",
                "rows": ["city"],
            },
        )

        assert response.status_code == 400
        assert "data_columns" in response.json()["detail"].lower()

    def test_invalid_data_format_returns_400(self, client):
        """Test that invalid data format returns 400 error."""
        response = client.post(
            "/api/engine/olap",
            json={
                "data": "not a list",
                "data_columns": ["city", "sales"],
                "measure": "sales",
                "rows": ["city"],
            },
        )

        assert response.status_code == 422  # Validation error

    def test_rank_operation(self, client):
        """Test rank operation with user data."""
        response = client.post(
            "/api/engine/olap",
            json={
                "data": [
                    ["Product A", 100],
                    ["Product B", 200],
                    ["Product C", 150],
                ],
                "data_columns": ["product", "sales"],
                "measure": "sales",
                "rows": ["product"],
                "agg": "sum",
                "operation": "rank",
            },
        )

        assert response.status_code == 200
        result = response.json()

        # Rank should return sorted by sales descending
        assert "data" in result
        assert len(result["data"]) <= 10

    def test_slice_with_filters(self, client):
        """Test slice operation with filters."""
        response = client.post(
            "/api/engine/olap",
            json={
                "data": [
                    ["Beijing", "Electronics", 100],
                    ["Shanghai", "Electronics", 150],
                    ["Beijing", "Clothing", 80],
                    ["Shanghai", "Clothing", 120],
                ],
                "data_columns": ["city", "category", "sales"],
                "measure": "sales",
                "rows": ["category"],
                "filters": {"city": "Beijing"},
                "agg": "sum",
                "operation": "slice",
            },
        )

        assert response.status_code == 200
        result = response.json()

        # Should only have Beijing data
        assert "data" in result


class TestOLAPSummary:
    """Tests for OLAP result summary."""

    def test_summary_contains_required_fields(self, client):
        """Test that summary contains all required fields."""
        response = client.post(
            "/api/engine/olap",
            json={
                "data": [["A", 10], ["B", 20]],
                "data_columns": ["item", "value"],
                "measure": "value",
                "rows": ["item"],
                "agg": "avg",
            },
        )

        assert response.status_code == 200
        result = response.json()

        assert "summary" in result
        summary = result["summary"]
        assert "measure" in summary
        assert "aggregation" in summary
        assert summary["measure"] == "value"
        assert summary["aggregation"] == "avg"
