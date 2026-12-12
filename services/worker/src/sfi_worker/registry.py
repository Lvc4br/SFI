from collections.abc import Awaitable, Callable
from typing import Any

from sfi_worker.queue import ClaimedJob

JobHandler = Callable[[ClaimedJob], Awaitable[None]]

_HANDLERS: dict[str, JobHandler] = {}


def register_handler(task_type: str, handler: JobHandler) -> None:
    if not task_type or len(task_type) > 100:
        raise ValueError("Identificador de tarefa inválido.")
    if task_type in _HANDLERS:
        raise ValueError(f"Handler já registrado: {task_type}")
    _HANDLERS[task_type] = handler


def get_handler(task_type: str) -> JobHandler | None:
    return _HANDLERS.get(task_type)


def clear_handlers_for_tests() -> None:
    _HANDLERS.clear()
