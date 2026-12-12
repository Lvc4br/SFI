import uuid

import httpx
from sqlalchemy import select, text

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

        from sfi_api.config import get_settings
        from sfi_api.database import _async_database_url
        from sqlalchemy.ext.asyncio import create_async_engine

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
