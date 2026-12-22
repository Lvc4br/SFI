from uuid import uuid4

import pytest

from sfi_api.diagnostics import (
    DiagnosticsEmitResult,
    DiagnosticsEvent,
    DiagnosticsEventCode,
    DiagnosticsOperationCode,
    DiagnosticsSeverity,
    NullDiagnostics,
    get_diagnostics_port,
)


def valid_event(**overrides):
    values = {
        "event_code": DiagnosticsEventCode.FINANCIAL_OPERATION_COMPLETED,
        "severity": DiagnosticsSeverity.INFO,
        "operation_code": DiagnosticsOperationCode.FINANCE_TRANSACTION_CREATE,
        "result_code": 0,
        "duration_ms": 12,
        "correlation_id": uuid4(),
    }
    values.update(overrides)
    return DiagnosticsEvent(**values)


def test_diagnostics_event_contains_only_allowlisted_operational_fields():
    event = valid_event()

    assert event.event_code is DiagnosticsEventCode.FINANCIAL_OPERATION_COMPLETED
    assert event.operation_code is DiagnosticsOperationCode.FINANCE_TRANSACTION_CREATE
    assert event.result_code == 0
    assert event.duration_ms == 12
    assert isinstance(event.correlation_id, type(uuid4()))
    assert not hasattr(event, "user_id")
    assert not hasattr(event, "payload")
    assert not hasattr(event, "message")


def test_diagnostics_event_rejects_boolean_result_code():
    with pytest.raises(TypeError, match="inteiro"):
        valid_event(result_code=True)


@pytest.mark.parametrize("duration", [-1, 86_400_001, True, 1.5])
def test_diagnostics_event_rejects_invalid_duration(duration):
    with pytest.raises((TypeError, ValueError)):
        valid_event(duration_ms=duration)


def test_diagnostics_event_rejects_non_uuid_correlation_identifier():
    with pytest.raises(TypeError, match="UUID"):
        valid_event(correlation_id="request-123")


def test_null_diagnostics_is_safe_default_and_never_claims_acceptance():
    adapter = get_diagnostics_port()

    assert isinstance(adapter, NullDiagnostics)
    assert adapter.emit(valid_event()) is DiagnosticsEmitResult.DISABLED

@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("event_code", "FINANCIAL_OPERATION_COMPLETED"),
        ("severity", "INFO"),
        ("operation_code", "FINANCE_TRANSACTION_CREATE"),
    ],
)
def test_diagnostics_event_rejects_untyped_enum_values(field, value):
    with pytest.raises(TypeError, match=field):
        valid_event(**{field: value})
