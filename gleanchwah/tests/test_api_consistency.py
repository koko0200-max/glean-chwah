"""Ensure the SDK API and Desktop API stay in sync on shared core routes.

This test is the CI check-item for the dual-API architecture: whenever a new
shared router (health, hub, registry, workflow, observability, dashboard,
metrics) is added, both entry points must expose it.
"""

from __future__ import annotations

import pytest

CORE_ROUTES = {
    "/",
    "/docs",
    "/redoc",
    "/openapi.json",
    "/metrics",
    "/api/health",
    "/api/ready",
    "/api/health/full",
    "/api/hub/stats",
    "/api/hub/search",
    "/api/hub/list",
    "/api/registry/skills",
    "/api/workflows",
    "/api/observability/status",
    "/api/dashboard/metrics",
}


def _route_paths(app) -> set[str]:
    return {r.path for r in app.routes if hasattr(r, "path")}


@pytest.fixture
def sdk_app():
    from gleanchwah.api import app

    return app


@pytest.fixture
def desktop_app():
    from desktop.server.api import app

    return app


def test_sdk_api_includes_core_routes(sdk_app):
    """SDK/headless API must expose all shared core routes."""
    paths = _route_paths(sdk_app)
    missing = CORE_ROUTES - paths
    assert not missing, f"SDK API missing core routes: {missing}"


def test_desktop_api_includes_core_routes(desktop_app):
    """Desktop API must expose all shared core routes."""
    paths = _route_paths(desktop_app)
    missing = CORE_ROUTES - paths
    assert not missing, f"Desktop API missing core routes: {missing}"


def test_desktop_api_is_superset_of_sdk_api(sdk_app, desktop_app):
    """Desktop API should be a strict superset of the SDK API shared routes."""
    sdk_paths = _route_paths(sdk_app)
    desktop_paths = _route_paths(desktop_app)
    missing_in_desktop = CORE_ROUTES - desktop_paths
    assert not missing_in_desktop
    # Desktop adds auth/chat/agents/skills etc., so it must have strictly more.
    assert len(desktop_paths) > len(sdk_paths), "desktop API should have more routes than SDK API"


def test_both_apis_share_version(sdk_app, desktop_app):
    """Both entry points must report the same package version."""
    from gleanchwah import __version__

    assert sdk_app.version == __version__
    assert desktop_app.version == __version__
