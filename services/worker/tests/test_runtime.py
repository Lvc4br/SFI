import pytest

from sfi_worker.main import retry_delay
from sfi_worker.registry import clear_handlers_for_tests, get_handler, register_handler


@pytest.fixture(autouse=True)
def reset_registry():
    clear_handlers_for_tests()
    yield
    clear_handlers_for_tests()


@pytest.mark.parametrize(("attempt", "expected"), [(1, 1), (2, 2), (3, 4), (4, 8), (9, 256), (10, 256)])
def test_retry_delay_grows_exponentially_and_is_capped(monkeypatch, attempt, expected):
    monkeypatch.setattr("sfi_worker.main.random.uniform", lambda low, high: 1.0)
    assert retry_delay(attempt) == expected


@pytest.mark.asyncio
async def test_handler_registry_requires_explicit_versioned_registration():
    async def handler(job):
        return None

    assert get_handler("bank_statement.pdf.extract.v1") is None
    register_handler("bank_statement.pdf.extract.v1", handler)
    assert get_handler("bank_statement.pdf.extract.v1") is handler

    with pytest.raises(ValueError, match="já registrado"):
        register_handler("bank_statement.pdf.extract.v1", handler)


def test_retry_delay_applies_jitter_without_exceeding_cap(monkeypatch):
    monkeypatch.setattr("sfi_worker.main.random.uniform", lambda low, high: 1.2)
    assert retry_delay(10) == 300
