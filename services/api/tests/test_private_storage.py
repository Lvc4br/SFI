import asyncio
import uuid

import pytest

from sfi_api.storage import InvalidStorageObjectError, PrivateObjectStorage


class FakeS3Client:
    def __init__(self):
        self.put_calls = []
        self.delete_calls = []

    def put_object(self, **kwargs):
        self.put_calls.append(kwargs)

    def delete_object(self, **kwargs):
        self.delete_calls.append(kwargs)


@pytest.mark.asyncio
async def test_private_storage_writes_pdf_with_server_side_encryption():
    client = FakeS3Client()
    user_id = uuid.uuid4()
    storage = PrivateObjectStorage(client, bucket="sfi-private", max_bytes=1024)

    stored = await storage.put(
        user_id=user_id,
        content=b"%PDF-1.7\nprivate statement",
        content_type="application/pdf",
    )

    call = client.put_calls[0]
    assert stored.object_key.startswith(f"users/{user_id.hex}/")
    assert call["Bucket"] == "sfi-private"
    assert call["Key"] == stored.object_key
    assert call["ContentType"] == "application/pdf"
    assert call["ServerSideEncryption"] == "AES256"
    assert call["Metadata"]["sha256"] == stored.sha256
    assert "ACL" not in call


@pytest.mark.asyncio
async def test_private_storage_rejects_non_pdf_empty_and_oversized_content():
    storage = PrivateObjectStorage(FakeS3Client(), bucket="sfi-private", max_bytes=16)
    user_id = uuid.uuid4()

    for content, content_type in (
        (b"", "application/pdf"),
        (b"not a pdf", "application/pdf"),
        (b"%PDF-" + b"x" * 20, "application/pdf"),
        (b"%PDF-1.7", "text/plain"),
    ):
        with pytest.raises(InvalidStorageObjectError):
            await storage.put(user_id=user_id, content=content, content_type=content_type)


@pytest.mark.asyncio
async def test_private_storage_delete_is_bound_to_owner_namespace():
    client = FakeS3Client()
    owner_id = uuid.uuid4()
    other_user_id = uuid.uuid4()
    storage = PrivateObjectStorage(client, bucket="sfi-private", max_bytes=1024)
    stored = asyncio.run(storage.put(
        user_id=owner_id,
        content=b"%PDF-1.7\nprivate statement",
        content_type="application/pdf",
    ))

    with pytest.raises(InvalidStorageObjectError):
        asyncio.run(storage.delete(object_key=stored.object_key, user_id=other_user_id))

    asyncio.run(storage.delete(object_key=stored.object_key, user_id=owner_id))
    assert client.delete_calls == [{"Bucket": "sfi-private", "Key": stored.object_key}]
