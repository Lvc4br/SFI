import os
import socket
import uuid
from dataclasses import dataclass
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


@dataclass(frozen=True)
class WorkerSettings:
    database_url: str
    worker_id: str
    poll_interval_seconds: float = 1.0
    lease_seconds: int = 60
    pool_min_size: int = 1
    pool_max_size: int = 5

    @classmethod
    def from_env(cls) -> "WorkerSettings":
        database_url = os.environ.get("SFI_WORKER_DATABASE_URL", "").strip()
        if not database_url:
            raise RuntimeError("SFI_WORKER_DATABASE_URL não configurada.")

        database_url = database_url.replace("postgresql+asyncpg://", "postgresql://", 1)
        parsed_url = urlsplit(database_url)
        query = dict(parse_qsl(parsed_url.query, keep_blank_values=True))
        sslmode = query.pop("sslmode", None)
        if sslmode and "ssl" not in query:
            query["ssl"] = sslmode
        query.pop("channel_binding", None)
        database_url = urlunsplit(
            (
                parsed_url.scheme,
                parsed_url.netloc,
                parsed_url.path,
                urlencode(query),
                parsed_url.fragment,
            )
        )
        worker_id = os.environ.get(
            "SFI_WORKER_ID", f"{socket.gethostname()}-{uuid.uuid4().hex[:12]}"
        ).strip()
        poll_interval = float(os.environ.get("SFI_WORKER_POLL_INTERVAL", "1"))
        lease_seconds = int(os.environ.get("SFI_WORKER_LEASE_SECONDS", "60"))
        pool_min_size = int(os.environ.get("SFI_WORKER_POOL_MIN_SIZE", "1"))
        pool_max_size = int(os.environ.get("SFI_WORKER_POOL_MAX_SIZE", "5"))

        if not worker_id or len(worker_id) > 120:
            raise ValueError("SFI_WORKER_ID deve conter de 1 a 120 caracteres.")
        if not 0.1 <= poll_interval <= 60:
            raise ValueError("SFI_WORKER_POLL_INTERVAL deve estar entre 0.1 e 60 segundos.")
        if not 10 <= lease_seconds <= 3600:
            raise ValueError("SFI_WORKER_LEASE_SECONDS deve estar entre 10 e 3600 segundos.")
        if not 1 <= pool_min_size <= pool_max_size <= 20:
            raise ValueError("Tamanho do pool inválido.")

        return cls(
            database_url=database_url,
            worker_id=worker_id,
            poll_interval_seconds=poll_interval,
            lease_seconds=lease_seconds,
            pool_min_size=pool_min_size,
            pool_max_size=pool_max_size,
        )
