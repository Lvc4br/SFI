from fastapi.routing import APIRoute

from sfi_api.dependencies import get_current_user
from sfi_api.main import app


def test_all_personal_finance_routes_require_authentication():
    protected_prefixes = ("/api/v1/finance", "/api/v1/planning")
    protected_routes = [
        route
        for route in app.routes
        if isinstance(route, APIRoute)
        and route.path.startswith(protected_prefixes)
    ]

    assert protected_routes
    missing_auth = [
        f"{','.join(sorted(route.methods or []))} {route.path}"
        for route in protected_routes
        if get_current_user not in {
            dependency.call for dependency in route.dependant.dependencies
        }
    ]

    assert missing_auth == []


def test_sensitive_auth_routes_require_an_authenticated_user():
    sensitive_paths = {
        "/api/v1/auth/me",
        "/api/v1/auth/logout",
        "/api/v1/auth/change-password",
        "/api/v1/auth/logout-all",
    }
    routes = {
        route.path: route
        for route in app.routes
        if isinstance(route, APIRoute) and route.path in sensitive_paths
    }

    assert set(routes) == sensitive_paths
    for route in routes.values():
        assert get_current_user in {
            dependency.call for dependency in route.dependant.dependencies
        }
