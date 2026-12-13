# SFI PDF sandbox service

This is a narrow, authenticated orchestration service for the separate parser image. It is not part of the FastAPI financial API and must not be exposed publicly.

## Trust boundary

- Deploy on a dedicated, disposable Linux VM/host used only for PDF parsing.
- The service requires access to the local Docker Engine socket. That socket is effectively host-root access. Do not run this service on the API/worker host, a developer workstation, or a host containing application credentials, databases, or unrelated workloads.
- Expose the HTTP service only on a private network reachable by the worker. Require a random bearer token of at least 32 characters and use TLS at the private-network ingress.
- Configure the ingress to cap request bodies at 20 MiB + 64 KiB and reject requests without a valid Content-Length; the application repeats this check before multipart parsing.
- Do not mount cloud credentials, database credentials, application secrets, host directories, or host sockets into the parser container.
- The parser image must be published to a private registry and configured by immutable digest, never a mutable tag. The service uses `--pull=never`; pre-load the exact image digest on the dedicated host.
- The Docker daemon and host must have a cleanup/monitoring policy for abandoned containers and disk pressure.

## Parser isolation

For every request the service creates a fresh parser container with:
- `--network=none`, read-only root filesystem, UID/GID 65532;
- 256 MiB memory and swap limit, one CPU, 32 process limit;
- all Linux capabilities dropped and no-new-privileges;
- bounded tmpfs mounts for the input (24 MiB) and temporary files (16 MiB), both noexec/nosuid/nodev;
- no host bind mounts; the service transfers one bounded PDF into the input tmpfs with `docker cp`;
- a 30-second wall-clock timeout and a 1.9 MB stdout cap;
- strict parser JSON validation before returning a response.

The Docker socket remains a highly privileged dependency of this service. The disposable host is part of the security boundary; container flags do not make a shared host safe.

## HTTP contract

`POST /v1/parse/pdf` accepts multipart fields:
- `metadata`: JSON with schema_version, job_id, user_id, private_object_id and SHA-256;
- `file`: PDF bytes, content type `application/pdf`.

It verifies bearer authentication, file signature, size, metadata schema and SHA-256. It returns only the versioned parser response; it does not persist files, connect to the database, or create financial transactions.

`GET /healthz` is a liveness endpoint and does not report parser readiness.

## Configuration

- `SFI_PDF_SANDBOX_TOKEN`: high-entropy private bearer token (minimum 32 characters).
- `SFI_PDF_PARSER_IMAGE`: immutable image reference ending in `@sha256:<64 lowercase hex characters>`.

Build and test in a controlled environment. Do not deploy until the host isolation, socket exposure, image provenance, cleanup and monitoring controls have been reviewed.
