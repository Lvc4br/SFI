# Dedicated PDF sandbox client

This package is a transport and protocol boundary only. It does not launch Docker, mount files, access the Docker socket, or expose database/storage credentials to the parser.

## Contract

- Calls a separately deployed sandbox service over HTTPS with a dedicated bearer credential.
- Sends one PDF (maximum 20 MiB) and correlation metadata: job, tenant, private-object IDs and SHA-256. Never sends database URLs, storage credentials, object keys or lease tokens.
- Redirects are disabled to prevent forwarding the Authorization header to another origin.
- Request timeout is bounded (1–60 seconds); response body is capped at 2,000,000 bytes.
- Response JSON is strictly validated against schema version 1. Only `review_required` and `rejected` are accepted. There is no `success` state.
- Extracted text is capped at 400,000 characters; page counts, types, source kind and exact text length are validated.
- Parser output is a review candidate only. It cannot create transactions or update balances.

## Sandbox service obligations

The service is a separate trust boundary and must enforce the controls in [the parser README](../pdf-parser/README.md): no network, read-only filesystem and input, non-root UID, no capabilities, bounded memory/CPU/PIDs/tmpfs, hard timeout, strict stdout cap, image digest pinning and vulnerability scanning. The service must authenticate the worker, authorize the job/object association independently, and discard input/output temporary files after completion.

Do not register a PDF task handler or expose PDF submission until a deployed sandbox implementation, durable candidate persistence, review API, retention/deletion behavior, and integration/security tests are complete. The endpoint/token/timeout settings are optional and fail closed as a pair: `SFI_PDF_SANDBOX_ENDPOINT_URL`, `SFI_PDF_SANDBOX_BEARER_TOKEN`, and `SFI_PDF_SANDBOX_TIMEOUT_SECONDS`. This client alone does not make PDF import operational.

## Local validation

From `services/worker`, run `python -m pytest -q` after installing the worker development dependencies. CI Actions are intentionally not triggered while repository CI credits are unavailable.
