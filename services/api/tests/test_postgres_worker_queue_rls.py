import uuid
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import insert, select, text
from sqlalchemy.ext.asyncio import create_async_engine

from sfi_api.config import get_settings
from sfi_api.database import _async_database_url
from sfi_api.models.worker_job import WorkerJob


def test_worker_queue_is_tenant_scoped_for_users_and_cross_tenant_only_for_worker(postgres_test_runner):
    async def scenario(client: httpx.AsyncClient, session_factory):
        first = await client.post(
            "/api/v1/auth/register",
            json={"email": "worker-queue-first@example.com", "password": "SenhaTeste123"},
        )
        second = await client.post(
            "/api/v1/auth/register",
            json={"email": "worker-queue-second@example.com", "password": "SenhaTeste123"},
        )
        assert first.status_code == 201
        assert second.status_code == 201

        first_user_id = uuid.UUID(first.json()["user"]["id"])
        second_user_id = uuid.UUID(second.json()["user"]["id"])
        first_job_id = uuid.uuid4()
        second_job_id = uuid.uuid4()

        async with session_factory() as session:
            session.info["user_id"] = str(first_user_id)
            session.add(
                WorkerJob(
                    id=first_job_id,
                    user_id=first_user_id,
                    task_type="test.noop.v1",
                    payload={"object_key": "private/test/first"},
                    idempotency_key="first-job",
                    request_hash="a" * 64,
                )
            )
            await session.commit()

            session.info["user_id"] = str(second_user_id)
            session.add(
                WorkerJob(
                    id=second_job_id,
                    user_id=second_user_id,
                    task_type="test.noop.v1",
                    payload={"object_key": "private/test/second"},
                    idempotency_key="second-job",
                    request_hash="b" * 64,
                )
            )
            await session.commit()

            session.info["user_id"] = str(first_user_id)
            first_visible = (await session.scalars(select(WorkerJob))).all()
            assert [job.id for job in first_visible] == [first_job_id]
            await session.commit()

            session.info["user_id"] = str(second_user_id)
            second_visible = (await session.scalars(select(WorkerJob))).all()
            assert [job.id for job in second_visible] == [second_job_id]
            await session.commit()

        settings = get_settings()
        engine = create_async_engine(_async_database_url(settings.database_url))
        try:
            async with engine.begin() as connection:
                await connection.execute(text('SET LOCAL ROLE "sfi_worker"'))
                worker_ids = (
                    await connection.scalars(select(WorkerJob.id).order_by(WorkerJob.id))
                ).all()
                assert set(worker_ids) == {first_job_id, second_job_id}
                privileges = (
                    await connection.execute(
                        text(
                            """
                            SELECT
                                (SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user)
                                    AS bypasses_rls,
                                has_table_privilege(current_user, 'public.worker_jobs', 'SELECT')
                                    AS can_read_queue,
                                has_table_privilege(current_user, 'public.worker_jobs', 'UPDATE')
                                    AS can_update_queue,
                                has_table_privilege(current_user, 'public.transactions', 'SELECT')
                                    AS can_read_ledger
                            """
                        )
                    )
                ).one()
                assert privileges.bypasses_rls is False
                assert privileges.can_read_queue is True
                assert privileges.can_update_queue is True
                assert privileges.can_read_ledger is False
        finally:
            await engine.dispose()

    postgres_test_runner(scenario)


def test_worker_can_insert_only_lease_bound_pdf_extraction_result(postgres_test_runner):
    from sfi_api.models.pdf_extraction_result import PdfExtractionResult
    from sfi_api.models.private_object import PrivateObject

    async def scenario(client: httpx.AsyncClient, session_factory):
        registered = await client.post(
            "/api/v1/auth/register",
            json={"email": "worker-pdf-result@example.com", "password": "SenhaTeste123"},
        )
        assert registered.status_code == 201
        user_id = uuid.UUID(registered.json()["user"]["id"])
        job_id = uuid.uuid4()
        object_id = uuid.uuid4()
        lease_token = uuid.uuid4()

        async with session_factory() as session:
            session.info["user_id"] = str(user_id)
            session.add(
                PrivateObject(
                    id=object_id,
                    user_id=user_id,
                    object_key=f"private/{user_id}/{object_id}",
                    sha256="c" * 64,
                    size_bytes=1024,
                    content_type="application/pdf",
                )
            )
            session.add(
                WorkerJob(
                    id=job_id,
                    user_id=user_id,
                    task_type="bank_statement.pdf.extract.v1",
                    payload={"private_object_id": str(object_id)},
                    idempotency_key="pdf-result-job",
                    request_hash="d" * 64,
                    status="processing",
                    attempts=1,
                    locked_by="worker-test",
                    locked_until=datetime.now(UTC) + timedelta(minutes=2),
                    lease_token=lease_token,
                )
            )
            await session.commit()

        engine = create_async_engine(_async_database_url(get_settings().database_url))
        try:
            async with engine.begin() as connection:
                await connection.execute(text('SET LOCAL ROLE "sfi_worker"'))
                await connection.execute(
                    insert(PdfExtractionResult).values(
                        id=uuid.uuid4(),
                        job_id=job_id,
                        user_id=user_id,
                        private_object_id=object_id,
                        lease_token=lease_token,
                        extracted_text="Extrato para revisão",
                        char_count=len("Extrato para revisão"),
                        page_count=1,
                        content_sha256="c" * 64,
                        parser_version="pdf-text-v1",
                        parser_metadata={},
                        status="pending_review",
                    )
                )
                access = await connection.execute(
                    text(
                        """
                        SELECT
                            has_table_privilege(current_user, 'public.pdf_extraction_results', 'INSERT'),
                            has_table_privilege(current_user, 'public.pdf_extraction_results', 'SELECT'),
                            has_table_privilege(current_user, 'public.pdf_extraction_results', 'UPDATE')
                        """
                    )
                )
                can_insert, can_select, can_update = access.one()
                assert can_insert is True
                assert can_select is False
                assert can_update is False
        finally:
            await engine.dispose()

    postgres_test_runner(scenario)


def test_worker_can_only_mark_expired_unreferenced_private_objects_deleted(postgres_test_runner):
    from sfi_api.models.private_object import PrivateObject

    async def scenario(client: httpx.AsyncClient, session_factory):
        registered = await client.post(
            "/api/v1/auth/register",
            json={"email": "worker-expiry-cleanup@example.com", "password": "SenhaTeste123"},
        )
        assert registered.status_code == 201
        user_id = uuid.UUID(registered.json()["user"]["id"])
        expired_id = uuid.uuid4()
        queued_id = uuid.uuid4()
        queued_job_id = uuid.uuid4()
        expired_at = datetime.now(UTC) - timedelta(days=1)

        async with session_factory() as session:
            session.info["user_id"] = str(user_id)
            session.add_all([
                PrivateObject(
                    id=expired_id,
                    user_id=user_id,
                    object_key=f"users/{user_id.hex}/{expired_id.hex}",
                    sha256="a" * 64,
                    size_bytes=1024,
                    content_type="application/pdf",
                    expires_at=expired_at,
                ),
                PrivateObject(
                    id=queued_id,
                    user_id=user_id,
                    object_key=f"users/{user_id.hex}/{queued_id.hex}",
                    sha256="b" * 64,
                    size_bytes=1024,
                    content_type="application/pdf",
                    expires_at=expired_at,
                ),
                WorkerJob(
                    id=queued_job_id,
                    user_id=user_id,
                    task_type="bank_statement.pdf.extract.v1",
                    payload={"private_object_id": str(queued_id)},
                    idempotency_key="queued-expired-pdf",
                    request_hash="c" * 64,
                    status="queued",
                ),
            ])
            await session.commit()

        engine = create_async_engine(_async_database_url(get_settings().database_url))
        try:
            async with engine.begin() as connection:
                await connection.execute(text('SET LOCAL ROLE "sfi_worker"'))
                visible = (
                    await connection.scalars(select(PrivateObject.id).order_by(PrivateObject.id))
                ).all()
                assert visible == [expired_id]
                privileges = (
                    await connection.execute(
                        text(
                            """
                            SELECT
                                has_column_privilege(
                                    current_user, 'public.private_objects', 'deleted_at', 'UPDATE'
                                ),
                                has_column_privilege(
                                    current_user, 'public.private_objects', 'object_key', 'UPDATE'
                                )
                            """
                        )
                    )
                ).one()
                assert privileges == (True, False)
                role_name = await connection.scalar(text("SELECT current_user"))
                policy_rows = (
                    await connection.execute(
                        text("""
                            SELECT policyname, permissive, roles, cmd, with_check
                            FROM pg_policies
                            WHERE tablename = 'private_objects'
                            ORDER BY policyname
                        """)
                    )
                ).all()
                assert role_name == "sfi_worker", f"unexpected worker role: {role_name}"
                print(f"worker cleanup debug: role={role_name}, policies={policy_rows!r}")
                assert any(
                    row.policyname == "sfi_worker_expired_object_cleanup_update"
                    and row.permissive == "PERMISSIVE"
                    and row.cmd == "UPDATE"
                    and row.with_check is not None
                    and "deleted_at IS NOT NULL" in row.with_check
                    for row in policy_rows
                ), f"worker cleanup policy missing or unexpected: {policy_rows!r}"
                eligibility = (
                    await connection.execute(
                        text("""
                            SELECT
                                current_user,
                                deleted_at IS NULL,
                                expires_at <= now(),
                                NOT EXISTS (
                                    SELECT 1 FROM worker_jobs AS job
                                    WHERE job.user_id = private_objects.user_id
                                      AND job.payload ->> 'private_object_id' = private_objects.id::text
                                      AND job.status IN ('queued', 'processing')
                                )
                            FROM private_objects
                            WHERE id = :object_id
                        """),
                        {"object_id": expired_id},
                    )
                ).one()
                assert eligibility == ("sfi_worker", True, True, True), (
                    f"expired object is not eligible for cleanup: {eligibility!r}"
                )
                await connection.execute(
                    text("SELECT set_config('app.user_id', :user_id, true)"),
                    {"user_id": str(user_id)},
                )
                updated = await connection.execute(
                    text("UPDATE private_objects SET deleted_at = now() WHERE id = :object_id"),
                    {"object_id": expired_id},
                )
                assert updated.rowcount == 1, "worker cleanup UPDATE was blocked by RLS"
                hidden_after_delete = (
                    await connection.scalars(select(PrivateObject.id).where(PrivateObject.id == expired_id))
                ).all()
                assert hidden_after_delete == [expired_id]
                await connection.execute(text('SET LOCAL ROLE "sfi_runtime"'))
                await connection.execute(
                    text("SELECT set_config('app.user_id', :user_id, true)"),
                    {"user_id": str(uuid.uuid4())},
                )
                hidden_from_other_tenant = (
                    await connection.scalars(
                        select(PrivateObject.id).where(PrivateObject.id == expired_id)
                    )
                ).all()
                assert hidden_from_other_tenant == []
                await connection.execute(text('SET LOCAL ROLE "sfi_worker"'))
                blocked = await connection.execute(
                    text("UPDATE private_objects SET deleted_at = now() WHERE id = :object_id"),
                    {"object_id": queued_id},
                )
                assert blocked.rowcount == 0
        finally:
            await engine.dispose()

    postgres_test_runner(scenario)
