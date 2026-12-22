"""Privacy-safe, optional diagnostics boundary for SFI services.

This module deliberately contains no native runtime, persistence, network client,
or third-party dependency. Production integrations must implement DiagnosticsPort
behind this boundary and preserve the non-blocking/degraded-mode contract.
"""
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from uuid import UUID


class DiagnosticsSeverity(StrEnum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class DiagnosticsEventCode(StrEnum):
    API_REQUEST_COMPLETED = "API_REQUEST_COMPLETED"
    FINANCIAL_OPERATION_COMPLETED = "FINANCIAL_OPERATION_COMPLETED"
    WORKER_JOB_COMPLETED = "WORKER_JOB_COMPLETED"
    SECURITY_EVENT_RECORDED = "SECURITY_EVENT_RECORDED"


class DiagnosticsOperationCode(StrEnum):
    API_REQUEST = "API_REQUEST"
    FINANCE_TRANSACTION_CREATE = "FINANCE_TRANSACTION_CREATE"
    WEALTH_DEBT_PAYMENT = "WEALTH_DEBT_PAYMENT"
    WEALTH_GOAL_CONTRIBUTION = "WEALTH_GOAL_CONTRIBUTION"
    WORKER_JOB_PROCESS = "WORKER_JOB_PROCESS"
    AUTHENTICATION = "AUTHENTICATION"


class DiagnosticsEmitResult(StrEnum):
    DISABLED = "DISABLED"
    ACCEPTED = "ACCEPTED"
    DROPPED = "DROPPED"


@dataclass(frozen=True, slots=True)
class DiagnosticsEvent:
    """Allowlisted operational facts only; never attach domain or personal payloads."""

    event_code: DiagnosticsEventCode
    severity: DiagnosticsSeverity
    operation_code: DiagnosticsOperationCode
    result_code: int
    duration_ms: int | None = None
    correlation_id: UUID | None = None

    def __post_init__(self) -> None:
        enum_fields = (
            ("event_code", self.event_code, DiagnosticsEventCode),
            ("severity", self.severity, DiagnosticsSeverity),
            ("operation_code", self.operation_code, DiagnosticsOperationCode),
        )
        for field_name, value, expected_type in enum_fields:
            if not isinstance(value, expected_type):
                raise TypeError(f"{field_name} deve usar {expected_type.__name__}.")
        if isinstance(self.result_code, bool) or not isinstance(self.result_code, int):
            raise TypeError("result_code deve ser um inteiro.")
        if not -32768 <= self.result_code <= 32767:
            raise ValueError("result_code deve estar entre -32768 e 32767.")
        if self.duration_ms is not None:
            if isinstance(self.duration_ms, bool) or not isinstance(self.duration_ms, int):
                raise TypeError("duration_ms deve ser um inteiro.")
            if not 0 <= self.duration_ms <= 86_400_000:
                raise ValueError("duration_ms deve estar entre 0 e 86400000.")
        if self.correlation_id is not None and not isinstance(self.correlation_id, UUID):
            raise TypeError("correlation_id deve ser um UUID opaco.")


class DiagnosticsPort(Protocol):
    """Non-blocking boundary; implementations must never affect business outcomes."""

    def emit(self, event: DiagnosticsEvent) -> DiagnosticsEmitResult:
        """Attempt to enqueue one allowlisted event without blocking the caller."""
        ...


class NullDiagnostics:
    """Default adapter: diagnostics are disabled and business flow is unaffected."""

    __slots__ = ()

    def emit(self, event: DiagnosticsEvent) -> DiagnosticsEmitResult:
        del event
        return DiagnosticsEmitResult.DISABLED


def get_diagnostics_port() -> DiagnosticsPort:
    """Return the safe default until an explicitly configured adapter is approved."""
    return NullDiagnostics()
