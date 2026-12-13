import hashlib
import json
import uuid

from fastapi import HTTPException
from fastapi.testclient import TestClient

import app as sandbox_app


def configure(monkeypatch):
    monkeypatch.setattr(sandbox_app.shutil, "which", lambda _name: "/usr/bin/docker")
    monkeypatch.setenv("SFI_PDF_SANDBOX_TOKEN", "t" * 48)
    monkeypatch.setenv(
        "SFI_PDF_PARSER_IMAGE",
        "registry.example.invalid/sfi/pdf-parser@sha256:" + "a" * 64,
    )


def request_metadata(content: bytes) -> dict[str, str | int]:
    return {
        "schema_version": 1,
        "job_id": str(uuid.uuid4()),
        "user_id": str(uuid.uuid4()),
        "private_object_id": str(uuid.uuid4()),
        "sha256": hashlib.sha256(content).hexdigest(),
    }


def test_parse_pdf_rejects_missing_or_invalid_bearer(monkeypatch):
    configure(monkeypatch)
    client = TestClient(sandbox_app.app)
    content = b"%PDF-1.7\nbody"
    response = client.post(
        "/v1/parse/pdf",
        data={"metadata": json.dumps(request_metadata(content))},
        files={"file": ("statement.pdf", content, "application/pdf")},
    )
    assert response.status_code == 401


def test_parse_pdf_validates_checksum_before_runtime(monkeypatch):
    configure(monkeypatch)
    client = TestClient(sandbox_app.app)
    content = b"%PDF-1.7\nbody"
    metadata = request_metadata(content)
    metadata["sha256"] = "0" * 64

    response = client.post(
        "/v1/parse/pdf",
        headers={"Authorization": "Bearer " + "t" * 48},
        data={"metadata": json.dumps(metadata)},
        files={"file": ("statement.pdf", content, "application/pdf")},
    )
    assert response.status_code == 422
    assert response.json()["detail"] == "pdf_checksum_mismatch"


def test_parse_pdf_returns_only_validated_parser_contract(monkeypatch):
    configure(monkeypatch)
    content = b"%PDF-1.7\nbody"
    result = {
        "schema_version": 1,
        "status": "review_required",
        "page_count": 1,
        "extracted_page_count": 1,
        "text": "Extrato de teste",
        "text_char_count": len("Extrato de teste"),
        "truncated": False,
        "source_kind": "text_pdf",
    }

    async def fake_parser(_content, _image):
        return json.dumps(result).encode()

    monkeypatch.setattr(sandbox_app, "_run_parser", fake_parser)
    client = TestClient(sandbox_app.app)
    response = client.post(
        "/v1/parse/pdf",
        headers={"Authorization": "Bearer " + "t" * 48},
        data={"metadata": json.dumps(request_metadata(content))},
        files={"file": ("statement.pdf", content, "application/pdf")},
    )

    assert response.status_code == 200
    assert response.json() == result


def test_parser_output_rejects_extra_fields():
    payload = {
        "schema_version": 1,
        "status": "rejected",
        "error_code": "invalid_pdf",
        "unexpected": "must-not-pass",
    }
    try:
        sandbox_app._validate_parser_output(json.dumps(payload).encode())
    except HTTPException as error:
        assert getattr(error, "status_code", None) == 502
    else:
        raise AssertionError("Unexpected parser fields must be rejected")


def test_parser_output_rejects_boolean_schema_version():
    payload = {
        "schema_version": True,
        "status": "rejected",
        "error_code": "invalid_pdf",
    }
    try:
        sandbox_app._validate_parser_output(json.dumps(payload).encode())
    except HTTPException as error:
        assert getattr(error, "status_code", None) == 502
    else:
        raise AssertionError("Boolean schema versions must be rejected")


def test_parser_output_rejects_invalid_unicode():
    payload = {
        "schema_version": 1,
        "status": "review_required",
        "page_count": 1,
        "extracted_page_count": 1,
        "text": "\\ud800",
        "text_char_count": 1,
        "truncated": False,
        "source_kind": "text_pdf",
    }
    try:
        sandbox_app._validate_parser_output(json.dumps(payload).encode())
    except HTTPException as error:
        assert getattr(error, "status_code", None) == 502
    else:
        raise AssertionError("Invalid Unicode must be rejected")


def test_parser_runner_uses_ephemeral_networkless_container(monkeypatch):
    import asyncio
    import io
    import tarfile

    content = b"%PDF-1.7\\nfixture"
    output = json.dumps({
        "schema_version": 1,
        "status": "review_required",
        "page_count": 1,
        "extracted_page_count": 1,
        "text": "fixture",
        "text_char_count": 7,
        "truncated": False,
        "source_kind": "text_pdf",
    }).encode()
    commands = []
    execution = []

    async def fake_run(*command, input_bytes=None, capture=False):
        commands.append((command, input_bytes, capture))
        if command[1] == "create":
            return b"a" * 64
        return b""

    class FakeStream:
        async def read(self, _size):
            if self.sent:
                return b""
            self.sent = True
            return output

        sent = False

    class FakeProcess:
        stdout = FakeStream()
        returncode = None

        async def wait(self):
            self.returncode = 0
            return 0

        def kill(self):
            self.returncode = -9

    async def fake_exec(*command, **_kwargs):
        execution.append(command)
        return FakeProcess()

    monkeypatch.setattr(sandbox_app, "_run_command", fake_run)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", fake_exec)

    result = asyncio.run(sandbox_app._run_parser(content, "registry/parser@sha256:" + "a" * 64))

    assert result == output
    create_args = commands[0][0]
    assert "--network=none" in create_args
    assert "--read-only" in create_args
    assert "--memory=256m" in create_args
    assert "--pids-limit=32" in create_args
    assert "--cap-drop=ALL" in create_args
    assert "--entrypoint" in create_args
    assert commands[1][0][1:3] == ("start", "a" * 64)
    assert commands[2][0][1:3] == ("cp", "-")
    with tarfile.open(fileobj=io.BytesIO(commands[2][1]), mode="r:") as archive:
        assert archive.getnames() == ["statement.pdf"]
        assert archive.extractfile("statement.pdf").read() == content
    assert execution[0][1:5] == ("exec", "a" * 64, "python", "-I")
    assert commands[-1][0][1:4] == ("rm", "--force", "a" * 64)
