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
    storage_endpoint_url: str | None = None
    storage_bucket: str | None = None
    storage_region: str = "us-east-1"
    storage_access_key_id: str | None = None
    storage_secret_access_key: str | None = None
    storage_max_file_bytes: int = 20 * 1024 * 1024
    pdf_sandbox_endpoint_url: str | None = None
    pdf_sandbox_bearer_token: str | None = None
    pdf_sandbox_timeout_seconds: float = 35.0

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
        storage_endpoint_url = os.environ.get("SFI_STORAGE_ENDPOINT_URL", "").strip() or None
        storage_bucket = os.environ.get("SFI_STORAGE_BUCKET", "").strip() or None
        storage_region = os.environ.get("SFI_STORAGE_REGION", "us-east-1").strip()
        storage_access_key_id = os.environ.get("SFI_STORAGE_ACCESS_KEY_ID", "").strip() or None
        storage_secret_access_key = os.environ.get("SFI_STORAGE_SECRET_ACCESS_KEY", "").strip() or None
        storage_max_file_bytes = int(os.environ.get("SFI_STORAGE_MAX_FILE_BYTES", str(20 * 1024 * 1024)))
        pdf_sandbox_endpoint_url = os.environ.get("SFI_PDF_SANDBOX_ENDPOINT_URL", "").strip() or None
        pdf_sandbox_bearer_token = os.environ.get("SFI_PDF_SANDBOX_BEARER_TOKEN", "").strip() or None
        pdf_sandbox_timeout_seconds = float(os.environ.get("SFI_PDF_SANDBOX_TIMEOUT_SECONDS", "35"))

        if not worker_id or len(worker_id) > 120:
            raise ValueError("SFI_WORKER_ID deve conter de 1 a 120 caracteres.")
        if not 0.1 <= poll_interval <= 60:
            raise ValueError("SFI_WORKER_POLL_INTERVAL deve estar entre 0.1 e 60 segundos.")
        if not 10 <= lease_seconds <= 3600:
            raise ValueError("SFI_WORKER_LEASE_SECONDS deve estar entre 10 e 3600 segundos.")
        if not 1 <= pool_min_size <= pool_max_size <= 20:
            raise ValueError("Tamanho do pool inválido.")
        storage_values = (storage_endpoint_url, storage_bucket, storage_access_key_id, storage_secret_access_key)
        if any(storage_values) and not all(storage_values):
            raise ValueError("Configuração de storage do worker incompleta.")
        if not 1 <= storage_max_file_bytes <= 100 * 1024 * 1024:
            raise ValueError("SFI_STORAGE_MAX_FILE_BYTES deve estar entre 1 byte e 100 MiB.")
        if not 1 <= pdf_sandbox_timeout_seconds <= 60:
            raise ValueError("SFI_PDF_SANDBOX_TIMEOUT_SECONDS deve estar entre 1 e 60 segundos.")
        if bool(pdf_sandbox_endpoint_url) != bool(pdf_sandbox_bearer_token):
            raise ValueError("Configuração do sandbox PDF incompleta.")
        if pdf_sandbox_endpoint_url:
            sandbox_endpoint = urlsplit(pdf_sandbox_endpoint_url)
            if (
                sandbox_endpoint.scheme != "https"
                or not sandbox_endpoint.netloc
                or sandbox_endpoint.username
                or sandbox_endpoint.password
                or sandbox_endpoint.query
                or sandbox_endpoint.fragment
                or len(pdf_sandbox_bearer_token or "") > 4096
            ):
                raise ValueError("SFI_PDF_SANDBOX_ENDPOINT_URL ou credencial inválida/insegura.")
        if storage_endpoint_url:
            endpoint = urlsplit(storage_endpoint_url)
            environment = os.environ.get("SFI_ENVIRONMENT", "development").strip().lower()
            if (
                endpoint.scheme not in ({"https"} if environment == "production" else {"https", "http"})
                or not endpoint.netloc
                or endpoint.query
                or endpoint.fragment
            ):
                raise ValueError("SFI_STORAGE_ENDPOINT_URL inválida ou insegura para o ambiente.")

        return cls(
            database_url=database_url,
            worker_id=worker_id,
            poll_interval_seconds=poll_interval,
            lease_seconds=lease_seconds,
            pool_min_size=pool_min_size,
            pool_max_size=pool_max_size,
            storage_endpoint_url=storage_endpoint_url,
            storage_bucket=storage_bucket,
            storage_region=storage_region,
            storage_access_key_id=storage_access_key_id,
            storage_secret_access_key=storage_secret_access_key,
            storage_max_file_bytes=storage_max_file_bytes,
            pdf_sandbox_endpoint_url=pdf_sandbox_endpoint_url,
            pdf_sandbox_bearer_token=pdf_sandbox_bearer_token,
            pdf_sandbox_timeout_seconds=pdf_sandbox_timeout_seconds,
        )
