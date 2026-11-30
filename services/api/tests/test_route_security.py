from fastapi.routing import APIRoute

from sfi_api.dependencies import get_current_user
from sfi_api.routers.auth import router as auth_router
from sfi_api.routers.dashboard import router as dashboard_router
from sfi_api.routers.finance import router as finance_router
from sfi_api.routers.planning import router as planning_router
from sfi_api.routers.privacy import router as privacy_router
from sfi_api.routers.recurrence import router as recurrence_router
from sfi_api.routers.transfer_history import router as transfer_history_router


def test_all_personal_finance_routes_require_authentication():
    protected_routes = [
        route
        for router in (
            finance_router,
            planning_router,
            privacy_router,
            recurrence_router,
            transfer_history_router,
            dashboard_router,
        )
        for route in router.routes
        if isinstance(route, APIRoute)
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
        "/auth/me",
        "/auth/logout",
        "/auth/change-password",
        "/auth/logout-all",
    }
    routes = {
        route.path: route
        for route in auth_router.routes
        if isinstance(route, APIRoute) and route.path in sensitive_paths
    }

    assert set(routes) == sensitive_paths
    for route in routes.values():
        assert get_current_user in {
            dependency.call for dependency in route.dependant.dependencies
        }
