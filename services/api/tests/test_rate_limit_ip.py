import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from sfi_api.config import Settings
from sfi_api.models.rate_limit_bucket import RateLimitBucket
from sfi_api.rate_limit import enforce_rate_limit, request_client_identifier


def make_request(peer: str, forwarded_for: str | None = None) -> Request:
    headers = []
    if forwarded_for is not None:
        headers.append((b"x-forwarded-for", forwarded_for.encode("ascii")))
    return Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": headers,
            "client": (peer, 12345),
            "server": ("api", 8000),
        }
    )


def test_forwarded_header_is_ignored_when_peer_is_not_trusted(monkeypatch):
    monkeypatch.setattr(
        "sfi_api.rate_limit.get_settings",
        lambda: Settings(trusted_proxy_ips="10.0.0.0/8"),
    )
    request = make_request("203.0.113.8", "198.51.100.9")
    assert request_client_identifier(request) == "203.0.113.8"


def test_trusted_proxy_chain_returns_first_untrusted_hop(monkeypatch):
    monkeypatch.setattr(
        "sfi_api.rate_limit.get_settings",
        lambda: Settings(trusted_proxy_ips="10.0.0.0/8,2001:db8:abcd::/48"),
    )
    request = make_request(
        "10.0.0.10",
        "198.51.100.7, 10.0.0.20",
    )
    assert request_client_identifier(request) == "198.51.100.7"


def test_client_supplied_forwarded_prefix_does_not_override_edge_peer(monkeypatch):
    monkeypatch.setattr(
        "sfi_api.rate_limit.get_settings",
        lambda: Settings(trusted_proxy_ips="10.0.0.0/8"),
    )
    request = make_request("10.0.0.10", "192.0.2.55, 198.51.100.44")
    # The edge proxy appends the real peer to the right of any client-supplied prefix.
    # Walking from the right skips trusted proxies and selects the nearest untrusted hop.
    assert request_client_identifier(request) == "198.51.100.44"


def test_malformed_forwarded_header_falls_back_to_trusted_peer(monkeypatch):
    monkeypatch.setattr(
        "sfi_api.rate_limit.get_settings",
        lambda: Settings(trusted_proxy_ips="10.0.0.0/8"),
    )
    request = make_request("10.0.0.10", "not-an-ip")
    assert request_client_identifier(request) == "10.0.0.10"


def test_missing_client_returns_unknown(monkeypatch):
    monkeypatch.setattr(
        "sfi_api.rate_limit.get_settings",
        lambda: Settings(trusted_proxy_ips="10.0.0.0/8"),
    )
    request = make_request("10.0.0.10")
    request.scope["client"] = None
    assert request_client_identifier(request) == "unknown"


def test_invalid_trusted_proxy_network_is_rejected():
    with pytest.raises(ValueError):
        Settings(trusted_proxy_ips="not-a-network")


def test_globally_trusted_proxy_network_is_rejected():
    with pytest.raises(ValueError):
        Settings(trusted_proxy_ips="0.0.0.0/0")


def test_globally_trusted_ipv6_network_is_rejected():
    with pytest.raises(ValueError):
        Settings(trusted_proxy_ips="::/0")


def test_trusted_ipv6_proxy_chain_returns_ipv6_client(monkeypatch):
    monkeypatch.setattr(
        "sfi_api.rate_limit.get_settings",
        lambda: Settings(trusted_proxy_ips="2001:db8:abcd::/48"),
    )
    request = make_request(
        "2001:db8:abcd::10",
        "2001:db8:ffff::7, 2001:db8:abcd::20",
    )
    assert request_client_identifier(request) == "2001:db8:ffff::7"


def test_untrusted_ipv6_peer_cannot_spoof_forwarded_for(monkeypatch):
    monkeypatch.setattr(
        "sfi_api.rate_limit.get_settings",
        lambda: Settings(trusted_proxy_ips="2001:db8:abcd::/48"),
    )
    request = make_request("2001:db8:ffff::8", "2001:db8:abcd::99")
    assert request_client_identifier(request) == "2001:db8:ffff::8"


def test_trusted_ipv4_peer_can_forward_ipv6_client(monkeypatch):
    monkeypatch.setattr(
        "sfi_api.rate_limit.get_settings",
        lambda: Settings(trusted_proxy_ips="10.0.0.0/8"),
    )
    request = make_request("10.0.0.10", "2001:db8:ffff::42")
    assert request_client_identifier(request) == "2001:db8:ffff::42"


def test_mixed_forwarded_chain_skips_trusted_ipv4_and_ipv6_hops(monkeypatch):
    monkeypatch.setattr(
        "sfi_api.rate_limit.get_settings",
        lambda: Settings(
            trusted_proxy_ips="10.0.0.0/8,2001:db8:abcd::/48"
        ),
    )
    request = make_request(
        "2001:db8:abcd::10",
        "2001:db8:ffff::7, 10.0.0.20",
    )
    assert request_client_identifier(request) == "2001:db8:ffff::7"



def test_rate_limit_cleanup_removes_expired_buckets(monkeypatch):
    monkeypatch.setattr(
        "sfi_api.rate_limit.get_settings",
        lambda: Settings(jwt_secret_key="test-only-secret-key-with-at-least-32-bytes"),
    )

    async def scenario():
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as connection:
            await connection.run_sync(RateLimitBucket.__table__.create)

        factory = async_sessionmaker(engine, expire_on_commit=False)
        expired_at = datetime.now(UTC) - timedelta(minutes=5)
        async with factory() as session:
            session.add(
                RateLimitBucket(
                    key_hash="f" * 64,
                    window_start=expired_at,
                    hits=1,
                    expires_at=expired_at,
                )
            )
            await session.commit()

            await enforce_rate_limit(
                session,
                scope="login",
                identifier="cleanup-test@example.com",
                limit=10,
                window_seconds=60,
            )

            buckets = (await session.scalars(select(RateLimitBucket))).all()
            assert len(buckets) == 1
            assert buckets[0].key_hash != "f" * 64

        await engine.dispose()

    asyncio.run(scenario())


def test_rate_limit_bucket_uses_scoped_hmac_without_raw_identifiers(monkeypatch):
    secret = "test-only-secret-key-with-at-least-32-bytes"
    monkeypatch.setattr(
        "sfi_api.rate_limit.get_settings",
        lambda: Settings(jwt_secret_key=secret),
    )

    async def scenario():
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as connection:
            await connection.run_sync(RateLimitBucket.__table__.create)

        factory = async_sessionmaker(engine, expire_on_commit=False)
        identifier = "Private.User@example.com"
        async with factory() as session:
            await enforce_rate_limit(
                session,
                scope="login",
                identifier=identifier,
                limit=10,
                window_seconds=60,
            )
            await enforce_rate_limit(
                session,
                scope="login",
                identifier=f"  {identifier.lower()}  ",
                limit=10,
                window_seconds=60,
            )
            await enforce_rate_limit(
                session,
                scope="password_reset",
                identifier=identifier,
                limit=10,
                window_seconds=60,
            )

            buckets = (await session.scalars(select(RateLimitBucket))).all()
            assert len(buckets) == 2
            assert sorted(bucket.hits for bucket in buckets) == [1, 2]
            hashes = {bucket.key_hash for bucket in buckets}
            assert len(hashes) == 2
            assert all(len(value) == 64 for value in hashes)
            assert all(value != identifier for value in hashes)
            assert all(identifier.lower() not in value.lower() for value in hashes)

        await engine.dispose()

    asyncio.run(scenario())
