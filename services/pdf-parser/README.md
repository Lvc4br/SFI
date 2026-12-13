# Isolated PDF text parser

This image is a deliberately separate parser process. It is **not** a worker handler and must not be invoked directly by the API.

## Input and output

- Input is mounted read-only at `/input/statement.pdf`.
- Accepts textual PDFs only; encrypted files, invalid signatures, zero-page files and files above 20 MiB are rejected.
- Maximum 500 pages, 20,000 extracted characters per page and 400,000 total characters.
- Emits one bounded JSON object on stdout. The result is marked `review_required`; it is never a transaction and must never update account balances.
- Scanned-image PDFs are not OCR'd. Empty extracted text must remain a human-review outcome, not a successful bank statement import.
- Parser exceptions and document contents are not written to stderr or application logs.

## Mandatory container runtime controls

The Dockerfile alone does **not** provide a security boundary. The orchestrator that starts this image must enforce all of the following:

- `--network=none`
- `--read-only`
- `--memory=256m`, `--cpus=1`, `--pids-limit=32`
- `--cap-drop=ALL`, `--security-opt=no-new-privileges`
- non-root UID/GID 65532
- read-only bind mount for the single input file; no host sockets, credentials, database URL, cloud credentials or writable host paths
- bounded tmpfs only (16 MiB, `noexec,nosuid,nodev`)
- hard wall-clock timeout of 30 seconds, followed by forced termination
- stdout cap of 1.9 MB and strict JSON/schema validation by the trusted worker
- image pinned by immutable digest in deployment, vulnerability scanning and controlled rebuilds

Do not treat these controls as optional. A worker host must not expose its Docker socket to general application code; use a dedicated sandbox service/runtime with a narrow authenticated job interface. Until that runtime adapter, result persistence, review API and security tests exist, do not register `bank_statement.pdf.extract.v1`, create PDF jobs, expose upload submission, or deploy this image.

## Local tests

From this directory, install `requirements-dev.txt` and run `python -m pytest -q`. These unit tests exercise the parser contract only; they do not validate the container sandbox or hostile-document resilience.

## Build

Build in CI or a controlled build environment and publish to a private registry. Do not use a floating `latest` tag in production. No image has been built or published as part of this change.
