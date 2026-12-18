import asyncio
import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import DBAPIError

from sfi_api.config import Settings
from sfi_api.database import (
    check_database,
    set_password_reset_context,
    set_refresh_token_context,
    set_tenant_context,
)
from sfi_api.models.bank_reconciliation import BankStatementEntry, BankStatementImport
from sfi_api.models.debt_goal_patrimony import Debt, PatrimonyItem, SavingsGoal
from sfi_api.models.finance import (
    Account,
    CreditCard,
    CreditCardPurchaseReversal,
    CreditCardPurchaseReversalAllocation,
    Transaction,
)
from sfi_api.models.fiscal_document import FiscalDocument, FiscalDocumentItem
from sfi_api.models.investment import InvestmentEvent, InvestmentPosition, InvestmentValuation
from sfi_api.models.password_reset_token import PasswordResetToken
from sfi_api.models.rate_limit_bucket import RateLimitBucket
from sfi_api.models.refresh_token import RefreshToken
from sfi_api.models.user import User
from sfi_api.rate_limit import enforce_rate_limit


async def register(client: httpx.AsyncClient, email: str) -> dict:
    response = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "SenhaTeste123"},
    )
    assert response.status_code == 201
    return response.json()


async def parallel_posts(
    client: httpx.AsyncClient, path: str, headers: dict, payload: dict
):
    return await asyncio.gather(
        client.post(path, headers=headers, json=payload),
        client.post(path, headers=headers, json=payload),
    )


async def parallel_posts_with_params(
    client: httpx.AsyncClient, path: str, headers: dict, params: dict
):
    return await asyncio.gather(
        client.post(path, headers=headers, params=params),
        client.post(path, headers=headers, params=params),
    )


def test_postgres_concurrent_transaction_retries_create_one_row(postgres_test_runner):
    async def scenario(client, session_factory):
        session = await register(client, "pg-transaction-retry@example.com")
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta", "account_type": "checking"},
        )
        payload = {
            "account_id": account.json()["id"],
            "transaction_type": "expense",
            "amount": "35.00",
            "description": "Despesa concorrente",
            "idempotency_key": "postgres-concurrent-transaction-001",
        }

        responses = await parallel_posts(
            client, "/api/v1/finance/transactions", headers, payload
        )

        assert sorted(response.status_code for response in responses) == [200, 201]
        assert len({response.json()["id"] for response in responses}) == 1
        listing = await client.get("/api/v1/finance/transactions", headers=headers)
        assert listing.status_code == 200
        assert len(listing.json()) == 1

    postgres_test_runner(scenario)


def test_postgres_concurrent_transaction_reversals_create_one_compensation(
    postgres_test_runner,
):
    async def scenario(client, session_factory):
        session = await register(client, "pg-reversal-retry@example.com")
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta", "account_type": "checking"},
        )
        original = await client.post(
            "/api/v1/finance/transactions",
            headers=headers,
            json={
                "account_id": account.json()["id"],
                "transaction_type": "expense",
                "amount": "45.00",
                "description": "Despesa para estornar",
                "idempotency_key": "postgres-reversal-original-001",
            },
        )
        path = f"/api/v1/finance/transactions/{original.json()['id']}/reverse"
        payload = {"idempotency_key": "postgres-concurrent-reversal-001"}

        responses = await parallel_posts_with_params(client, path, headers, payload)

        assert sorted(response.status_code for response in responses) == [200, 201]
        assert len({response.json()["reversal_transaction"]["id"] for response in responses}) == 1
        listing = await client.get("/api/v1/finance/transactions", headers=headers)
        assert listing.status_code == 200
        assert len(listing.json()) == 2

    postgres_test_runner(scenario)


def test_postgres_concurrent_transfer_reversals_are_atomic_and_idempotent(
    postgres_test_runner,
):
    async def scenario(client, session_factory):
        session = await register(client, "pg-transfer-retry@example.com")
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        source = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Origem", "account_type": "checking"},
        )
        destination = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Destino", "account_type": "savings"},
        )
        transfer = await client.post(
            "/api/v1/finance/transfers",
            headers=headers,
            json={
                "source_account_id": source.json()["id"],
                "destination_account_id": destination.json()["id"],
                "amount": "60.00",
                "description": "Transferência concorrente",
                "idempotency_key": "postgres-transfer-create-001",
            },
        )
        path = f"/api/v1/finance/transfers/{transfer.json()['id']}/reverse"
        payload = {"idempotency_key": "postgres-concurrent-transfer-reversal-001"}

        responses = await parallel_posts_with_params(client, path, headers, payload)

        assert sorted(response.status_code for response in responses) == [200, 201]
        assert len({response.json()["reversal_id"] for response in responses}) == 1
        listing = await client.get("/api/v1/finance/transactions", headers=headers)
        assert listing.status_code == 200
        assert len(listing.json()) == 4

    postgres_test_runner(scenario)


def test_postgres_concurrent_transfer_creation_is_atomic_and_idempotent(
    postgres_test_runner,
):
    async def scenario(client, session_factory):
        session = await register(client, "pg-transfer-create@example.com")
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        source = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Origem", "account_type": "checking"},
        )
        destination = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Destino", "account_type": "savings"},
        )
        payload = {
            "source_account_id": source.json()["id"],
            "destination_account_id": destination.json()["id"],
            "amount": "60.00",
            "description": "Transferência concorrente",
            "idempotency_key": "postgres-transfer-concurrent-create-001",
        }

        responses = await parallel_posts(
            client, "/api/v1/finance/transfers", headers, payload
        )

        assert sorted(response.status_code for response in responses) == [200, 201]
        assert len({response.json()["id"] for response in responses}) == 1
        listing = await client.get("/api/v1/finance/transactions", headers=headers)
        assert listing.status_code == 200
        assert len(listing.json()) == 2

    postgres_test_runner(scenario)


def test_postgres_concurrent_shopping_completion_creates_one_expense(postgres_test_runner):
    async def scenario(client, session_factory):
        session = await register(client, "pg-shopping-complete@example.com")
        headers = {"Authorization": f"Bearer {session['access_token']}"}
        account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta", "account_type": "checking"},
        )
        shopping_list = await client.post(
            "/api/v1/planning/shopping-lists",
            headers=headers,
            json={"name": "Compras"},
        )
        item = await client.post(
            f"/api/v1/planning/shopping-lists/{shopping_list.json()['id']}/items",
            headers=headers,
            json={"name": "Arroz", "quantity": "2"},
        )
        path = (
            f"/api/v1/planning/shopping-lists/{shopping_list.json()['id']}"
            f"/items/{item.json()['id']}/complete"
        )
        payload = {
            "account_id": account.json()["id"],
            "actual_total": "18.00",
            "idempotency_key": "postgres-shopping-complete-001",
        }

        responses = await parallel_posts(client, path, headers, payload)

        assert [response.status_code for response in responses] == [200, 200]
        assert len({response.json()["expense_transaction_id"] for response in responses}) == 1
        listing = await client.get("/api/v1/finance/transactions", headers=headers)
        assert listing.status_code == 200
        assert len(listing.json()) == 1

    postgres_test_runner(scenario)


def test_postgres_concurrent_login_rate_limit_enforces_threshold(postgres_test_runner):
    async def scenario(client, session_factory):
        payload = {
            "email": "pg-rate-limit-concurrent@example.com",
            "password": "SenhaIncorreta123",
        }
        responses = await asyncio.gather(
            *[
                client.post("/api/v1/auth/login", json=payload)
                for _ in range(11)
            ]
        )

        statuses = sorted(response.status_code for response in responses)
        assert statuses == [401] * 10 + [429]
        limited = next(response for response in responses if response.status_code == 429)
        retry_after = limited.headers.get("Retry-After")
        assert retry_after is not None
        assert int(retry_after) > 0

    postgres_test_runner(scenario)


def test_postgres_rls_isolates_tenant_rows_without_api_filters(
    postgres_test_runner, monkeypatch
):
    async def scenario(client, session_factory):
        monkeypatch.setattr("sfi_api.database._session_factory", session_factory)
        assert await check_database() is True
        async with session_factory() as session:
            role_state = (
                await session.execute(
                    text(
                        """
                        SELECT current_user AS runtime_user, r.rolbypassrls
                        FROM pg_roles AS r
                        WHERE r.rolname = current_user
                        """
                    )
                )
            ).one()
            assert role_state.runtime_user == "sfi_runtime"
            assert role_state.rolbypassrls is False

        owner = await register(client, "pg-rls-owner@example.com")
        other = await register(client, "pg-rls-other@example.com")
        owner_id = owner["user"]["id"]
        other_id = other["user"]["id"]
        other_uuid = uuid.UUID(other_id)
        owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}
        other_headers = {"Authorization": f"Bearer {other['access_token']}"}

        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "pg-rls-owner@example.com", "password": "SenhaTeste123"},
        )
        assert login.status_code == 200

        owner_account = await client.post(
            "/api/v1/finance/accounts",
            headers=owner_headers,
            json={"name": "Conta privada A", "account_type": "checking"},
        )
        other_account = await client.post(
            "/api/v1/finance/accounts",
            headers=other_headers,
            json={"name": "Conta privada B", "account_type": "checking"},
        )
        assert owner_account.status_code == 201
        assert other_account.status_code == 201

        owner_credit_account = await client.post(
            "/api/v1/finance/accounts",
            headers=owner_headers,
            json={"name": "Cartão privado A", "account_type": "credit"},
        )
        other_credit_account = await client.post(
            "/api/v1/finance/accounts",
            headers=other_headers,
            json={"name": "Cartão privado B", "account_type": "credit"},
        )
        owner_card = await client.post(
            "/api/v1/credit-cards",
            headers=owner_headers,
            json={
                "account_id": owner_credit_account.json()["id"],
                "name": "Cartão privado A",
                "credit_limit": "2000.00",
                "closing_day": 20,
                "due_day": 5,
            },
        )
        other_card = await client.post(
            "/api/v1/credit-cards",
            headers=other_headers,
            json={
                "account_id": other_credit_account.json()["id"],
                "name": "Cartão privado B",
                "credit_limit": "3000.00",
                "closing_day": 20,
                "due_day": 5,
            },
        )
        assert owner_card.status_code == 201
        assert other_card.status_code == 201
        assert (await client.get("/api/v1/credit-cards", headers=owner_headers)).json()[0]["id"] == owner_card.json()["id"]
        assert (await client.get("/api/v1/credit-cards", headers=other_headers)).json()[0]["id"] == other_card.json()["id"]

        owner_debt = await client.post(
            "/api/v1/wealth/debts",
            headers=owner_headers,
            json={"name": "Dívida privada A", "debt_type": "personal_loan", "original_amount": "100.00", "start_date": "2026-11-01"},
        )
        other_debt = await client.post(
            "/api/v1/wealth/debts",
            headers=other_headers,
            json={"name": "Dívida privada B", "debt_type": "personal_loan", "original_amount": "200.00", "start_date": "2026-11-01"},
        )
        owner_goal = await client.post(
            "/api/v1/wealth/goals",
            headers=owner_headers,
            json={"name": "Meta privada A", "target_amount": "500.00", "currency": "BRL"},
        )
        other_goal = await client.post(
            "/api/v1/wealth/goals",
            headers=other_headers,
            json={"name": "Meta privada B", "target_amount": "600.00", "currency": "BRL"},
        )
        owner_asset = await client.post(
            "/api/v1/wealth/patrimony",
            headers=owner_headers,
            json={"item_type": "asset", "name": "Bem privado A", "category": "other", "current_value": "1000.00", "valuation_date": "2026-11-01"},
        )
        other_asset = await client.post(
            "/api/v1/wealth/patrimony",
            headers=other_headers,
            json={"item_type": "asset", "name": "Bem privado B", "category": "other", "current_value": "2000.00", "valuation_date": "2026-11-01"},
        )
        assert owner_debt.status_code == other_debt.status_code == 201
        assert owner_goal.status_code == other_goal.status_code == 201
        assert owner_asset.status_code == other_asset.status_code == 201
        owner_statement = await client.post(
            "/api/v1/reconciliation/imports/csv",
            params={"account_id": owner_account.json()["id"]},
            headers={**owner_headers, "X-Timezone": "America/Sao_Paulo"},
            content=b"date,description,amount\n2026-11-15,Entrada privada A,10.00\n",
        )
        other_statement = await client.post(
            "/api/v1/reconciliation/imports/csv",
            params={"account_id": other_account.json()["id"]},
            headers={**other_headers, "X-Timezone": "America/Sao_Paulo"},
            content=b"date,description,amount\n2026-11-15,Entrada privada B,20.00\n",
        )
        assert owner_statement.status_code == other_statement.status_code == 201
        assert len((await client.get("/api/v1/reconciliation/entries", headers=owner_headers)).json()) == 1
        assert len((await client.get("/api/v1/reconciliation/entries", headers=other_headers)).json()) == 1
        fiscal_xml = b"""<NFe xmlns="http://www.portalfiscal.inf.br/nfe">
          <infNFe Id="NFe12345678901234567890123456789012345678901234">
            <ide><mod>55</mod><dhEmi>2026-11-15T12:00:00-03:00</dhEmi><nNF>123</nNF><serie>1</serie></ide>
            <emit><CNPJ>12345678000195</CNPJ><xNome>Loja Privada</xNome></emit>
            <det nItem="1"><prod><cProd>SKU-1</cProd><xProd>Item privado</xProd>
              <qCom>1.0000</qCom><vUnCom>10.00</vUnCom><vProd>10.00</vProd></prod></det>
            <total><ICMSTot><vNF>10.00</vNF></ICMSTot></total>
          </infNFe>
        </NFe>"""
        owner_fiscal = await client.post(
            "/api/v1/fiscal-documents/nfe",
            headers={**owner_headers, "X-Timezone": "America/Sao_Paulo"},
            content=fiscal_xml,
        )
        other_fiscal = await client.post(
            "/api/v1/fiscal-documents/nfe",
            headers={**other_headers, "X-Timezone": "America/Sao_Paulo"},
            content=fiscal_xml.replace(b"Item privado", b"Item privado B").replace(
                b"12345678901234567890123456789012345678901234",
                b"22345678901234567890123456789012345678901234",
            ),
        )
        assert owner_fiscal.status_code == other_fiscal.status_code == 201
        assert len((await client.get("/api/v1/fiscal-documents", headers=owner_headers)).json()) == 1
        assert len((await client.get("/api/v1/fiscal-documents", headers=other_headers)).json()) == 1
        assert len((await client.get("/api/v1/wealth/debts", headers=owner_headers)).json()) == 1
        assert len((await client.get("/api/v1/wealth/debts", headers=other_headers)).json()) == 1
        assert len((await client.get("/api/v1/wealth/goals", headers=owner_headers)).json()) == 1
        assert len((await client.get("/api/v1/wealth/goals", headers=other_headers)).json()) == 1
        assert len((await client.get("/api/v1/wealth/patrimony", headers=owner_headers)).json()) == 1
        assert len((await client.get("/api/v1/wealth/patrimony", headers=other_headers)).json()) == 1

        async with session_factory() as session:
            await set_tenant_context(session, owner_id)
            assert {str(row.user_id) for row in (await session.scalars(select(Debt))).all()} == {owner_id}
            assert {str(row.user_id) for row in (await session.scalars(select(SavingsGoal))).all()} == {owner_id}
            assert {str(row.user_id) for row in (await session.scalars(select(PatrimonyItem))).all()} == {owner_id}
            assert {str(row.user_id) for row in (await session.scalars(select(BankStatementImport))).all()} == {owner_id}
            assert {str(row.user_id) for row in (await session.scalars(select(BankStatementEntry))).all()} == {owner_id}
            assert {str(row.user_id) for row in (await session.scalars(select(FiscalDocument))).all()} == {owner_id}
            assert {str(row.user_id) for row in (await session.scalars(select(FiscalDocumentItem))).all()} == {owner_id}

        async with session_factory() as session:
            session.info["user_id"] = owner_id
            visible_cards = (await session.scalars(select(CreditCard))).all()
            assert [str(row.id) for row in visible_cards] == [owner_card.json()["id"]]

        async with session_factory() as session:
            await set_tenant_context(session, owner_id)
            role = await session.execute(
                text(
                    """
                    SELECT current_user AS runtime_user,
                           (SELECT rolbypassrls FROM pg_roles WHERE rolname = current_user)
                               AS bypasses_rls
                    """
                )
            )
            role_row = role.one()
            assert role_row.runtime_user == "sfi_runtime"
            assert role_row.bypasses_rls is False
            rows = await session.scalars(select(Account))
            visible = rows.all()
            assert {str(row.user_id) for row in visible} == {owner_id}

        async with session_factory() as session:
            rows = await session.scalars(select(Account))
            assert rows.all() == []
            users = await session.scalars(select(User))
            assert users.all() == []

        async with session_factory() as session:
            session.info["user_id"] = owner_id
            users = await session.scalars(select(User))
            assert [str(row.id) for row in users.all()] == [owner_id]

        reset_hash = hashlib.sha256(b"postgres-password-reset-token").hexdigest()
        async with session_factory() as session:
            await set_tenant_context(session, owner_id)
            await set_password_reset_context(session, reset_hash)
            session.add(
                PasswordResetToken(
                    user_id=uuid.UUID(owner_id),
                    token_hash=reset_hash,
                    expires_at=datetime.now(UTC) + timedelta(minutes=30),
                )
            )
            await session.commit()

        async with session_factory() as session:
            session.info["user_id"] = other_id
            rows = await session.scalars(select(PasswordResetToken))
            assert rows.all() == []

        async with session_factory() as session:
            await set_password_reset_context(session, reset_hash)
            rows = await session.scalars(select(PasswordResetToken))
            assert len(rows.all()) == 1

        async with session_factory() as session:
            session.info["user_id"] = owner_id
            session.add(
                Account(
                    user_id=other_uuid,
                    name="Inserção cruzada",
                    account_type="checking",
                    currency="BRL",
                    opening_balance=0,
                )
            )
            with pytest.raises(DBAPIError):
                await session.commit()
            await session.rollback()

        # Refresh-token RLS must expose only the exact token hash explicitly
        # authorized for the current authentication request.
        owner_refresh_hash = hashlib.sha256(owner["refresh_token"].encode("utf-8")).hexdigest()
        other_refresh_hash = hashlib.sha256(other["refresh_token"].encode("utf-8")).hexdigest()
        async with session_factory() as session:
            await set_refresh_token_context(session, owner_refresh_hash)
            visible_owner_tokens = (
                await session.scalars(
                    select(RefreshToken).where(RefreshToken.token_hash == owner_refresh_hash)
                )
            ).all()
            hidden_other_tokens = (
                await session.scalars(
                    select(RefreshToken).where(RefreshToken.token_hash == other_refresh_hash)
                )
            ).all()
            assert len(visible_owner_tokens) == 1
            assert hidden_other_tokens == []
            await session.commit()

        # RLS must prevent cross-tenant UPDATE and DELETE, not only hide SELECTs.
        other_account_uuid = uuid.UUID(other_account.json()["id"])
        async with session_factory() as session:
            await set_tenant_context(session, owner_id)
            updated = await session.execute(
                update(Account)
                .where(Account.id == other_account_uuid)
                .values(name="Tentativa de alteração cruzada")
            )
            assert updated.rowcount == 0
            await session.commit()

        async with session_factory() as session:
            await set_tenant_context(session, owner_id)
            deleted = await session.execute(
                delete(Account).where(Account.id == other_account_uuid)
            )
            assert deleted.rowcount == 0
            await session.commit()

        async with session_factory() as session:
            await set_tenant_context(session, other_id)
            preserved = await session.scalar(
                select(Account).where(Account.id == other_account_uuid)
            )
            assert preserved is not None
            assert preserved.name == "Conta privada B"
            await session.commit()

        smtp_settings = Settings(
            smtp_host="smtp.example.com",
            smtp_username="sfi",
            smtp_password="test-smtp-password",
            smtp_from_email="no-reply@sfi.example.com",
            frontend_base_url="http://localhost:5173",
        )
        monkeypatch.setattr(
            "sfi_api.routers.auth.get_settings", lambda: smtp_settings
        )
        sent = {}

        async def capture_reset_email(email, reset_url):
            sent["email"] = email
            sent["url"] = reset_url

        monkeypatch.setattr(
            "sfi_api.routers.auth.send_password_reset_email",
            capture_reset_email,
        )
        forgot = await client.post(
            "/api/v1/auth/password/forgot",
            json={"email": "PG-RLS-OWNER@example.com"},
        )
        assert forgot.status_code == 202
        assert sent["email"] == "pg-rls-owner@example.com"
        reset_token = parse_qs(urlsplit(sent["url"]).query)["token"][0]
        reset = await client.post(
            "/api/v1/auth/password/reset",
            json={"token": reset_token, "new_password": "NovaSenha456"},
        )
        assert reset.status_code == 200

    postgres_test_runner(scenario)


def test_postgres_refresh_token_rotation_works_under_rls(postgres_test_runner):
    async def scenario(client, session_factory):
        session = await register(client, "pg-refresh-rls@example.com")
        first_refresh = session["refresh_token"]

        login = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "pg-refresh-rls@example.com",
                "password": "SenhaTeste123",
            },
        )
        assert login.status_code == 200
        assert login.json()["user"]["id"] == session["user"]["id"]

        rotated = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": first_refresh},
        )
        assert rotated.status_code == 200
        second_refresh = rotated.json()["refresh_token"]

        rotated_again = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": second_refresh},
        )
        assert rotated_again.status_code == 200

        reused = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": first_refresh},
        )
        assert reused.status_code == 401

    postgres_test_runner(scenario)


def test_postgres_concurrent_login_rate_limit_is_atomic(postgres_test_runner):
    async def scenario(client, session_factory):
        payload = {
            "email": "pg-rate-limit-login@example.com",
            "password": "SenhaIncorreta123",
        }
        responses = await asyncio.gather(
            *(
                client.post("/api/v1/auth/login", json=payload)
                for _ in range(12)
            )
        )
        statuses = [response.status_code for response in responses]
        assert statuses.count(401) == 10
        assert statuses.count(429) == 2
        assert all(
            int(response.headers["retry-after"]) > 0
            for response in responses
            if response.status_code == 429
        )

    postgres_test_runner(scenario)


def test_postgres_concurrent_fiscal_returns_cannot_exceed_original_stock_exit(
    postgres_test_runner,
):
    async def scenario(client, session_factory):
        registered = await register(client, "pg-fiscal-return-race@example.com")
        headers = {
            "Authorization": f"Bearer {registered['access_token']}",
            "X-Timezone": "America/Sao_Paulo",
        }
        account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta de vendas", "account_type": "checking"},
        )
        category = await client.post(
            "/api/v1/finance/categories",
            headers=headers,
            json={"name": "Vendas", "category_type": "income"},
        )
        product = await client.post(
            "/api/v1/pantry/products",
            headers=headers,
            json={"name": "Produto vendido", "base_unit": "un"},
        )
        assert account.status_code == category.status_code == product.status_code == 201
        product_id = product.json()["id"]

        stock = await client.post(
            f"/api/v1/pantry/products/{product_id}/stock-in",
            headers=headers,
            json={
                "quantity": "1.000",
                "unit": "un",
                "expires_on": "2027-12-01",
                "lot_code": "PG-ORIGINAL-LOT",
                "idempotency_key": "pg-fiscal-return-stock-001",
                "occurred_at": "2026-12-01T12:00:00+00:00",
            },
        )
        assert stock.status_code == 200

        original_key = "12345678901234567890123456789012345678901234"

        def fiscal_xml(access_key: str, purpose: str, reference: str | None = None):
            ref = f"<NFref><refNFe>{reference}</refNFe></NFref>" if reference else ""
            return f"""<nfeProc xmlns="http://www.portalfiscal.inf.br/nfe">
              <NFe><infNFe Id="NFe{access_key}" versao="4.00">
                <ide><mod>55</mod><finNFe>{purpose}</finNFe>{ref}
                  <dhEmi>2026-12-01T12:00:00-03:00</dhEmi><nNF>123</nNF><serie>1</serie>
                </ide>
                <emit><CNPJ>12345678000195</CNPJ><xNome>Loja de teste</xNome></emit>
                <dest><CPF>12345678901</CPF><xNome>Comprador</xNome></dest>
                <det nItem="1"><prod><cProd>SKU-1</cProd><xProd>Produto vendido</xProd>
                  <uCom>UN</uCom><qCom>1.0000</qCom><vUnCom>10.00</vUnCom><vProd>10.00</vProd>
                </prod></det>
                <total><ICMSTot><vNF>10.00</vNF></ICMSTot></total>
              </infNFe></NFe>
            </nfeProc>""".encode()

        original_response = await client.post(
            "/api/v1/fiscal-documents/nfe",
            params={"file_name": "original.xml"},
            headers=headers,
            content=fiscal_xml(original_key, "1"),
        )
        assert original_response.status_code == 201
        original = original_response.json()
        confirmed = await client.post(
            f"/api/v1/fiscal-documents/{original['id']}/confirm",
            headers=headers,
            json={
                "account_id": account.json()["id"],
                "category_id": category.json()["id"],
                "transaction_type": "income",
            },
        )
        assert confirmed.status_code == 200
        original_item_id = original["items"][0]["id"]
        consumed = await client.post(
            f"/api/v1/pantry/fiscal-items/{original_item_id}/consume",
            headers=headers,
            json={"product_id": product_id, "unit": "un"},
        )
        assert consumed.status_code == 200
        assert consumed.json()["available_quantity"] == "0.000"

        return_items = []
        for access_key in (
            "22345678901234567890123456789012345678901234",
            "32345678901234567890123456789012345678901234",
        ):
            returned = await client.post(
                "/api/v1/fiscal-documents/nfe",
                params={"file_name": "devolucao.xml"},
                headers=headers,
                content=fiscal_xml(access_key, "4", original_key),
            )
            assert returned.status_code == 201
            return_items.append(returned.json()["items"][0]["id"])

        async def review(item_id: str, note: str):
            return await client.post(
                f"/api/v1/pantry/fiscal-return-items/{item_id}/review",
                headers=headers,
                json={
                    "original_document_item_id": original_item_id,
                    "unit": "un",
                    "decision": "quarantined",
                    "received_at": "2026-12-06T15:00:00+00:00",
                    "note": note,
                },
            )

        responses = await asyncio.gather(
            review(return_items[0], "Primeira devolução em inspeção."),
            review(return_items[1], "Segunda devolução em inspeção."),
        )
        assert sorted(response.status_code for response in responses) == [201, 409], [
            response.status_code for response in responses
        ]

        history = await client.get("/api/v1/pantry/fiscal-returns", headers=headers)
        assert history.status_code == 200
        assert len(history.json()) == 1
        assert history.json()[0]["decision"] == "quarantined"
        products = await client.get("/api/v1/pantry/products", headers=headers)
        assert products.status_code == 200
        assert products.json()[0]["available_quantity"] == "0.000"

    postgres_test_runner(scenario)


def test_postgres_rls_isolates_investment_positions_and_valuations(postgres_test_runner):
    async def scenario(client, session_factory):
        owner = await register(client, "pg-investment-owner@example.com")
        other = await register(client, "pg-investment-other@example.com")
        owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}
        other_headers = {"Authorization": f"Bearer {other['access_token']}"}

        def payload(name: str, key: str):
            return {
                "name": name,
                "symbol": None,
                "asset_type": "other",
                "currency": "BRL",
                "quantity": "2.00000000",
                "tracking_start_date": "2026-12-04",
                "average_cost_unit": "10.00000000",
                "current_price_unit": "12.00000000",
                "price_date": "2026-12-04",
                "price_source": "Manual",
                "idempotency_key": key,
            }

        owner_position = await client.post(
            "/api/v1/wealth/investments",
            headers=owner_headers,
            json=payload("Posição privada A", "pg-investment-position-owner-001"),
        )
        other_position = await client.post(
            "/api/v1/wealth/investments",
            headers=other_headers,
            json=payload("Posição privada B", "pg-investment-position-other-001"),
        )
        assert owner_position.status_code == other_position.status_code == 201
        assert len((await client.get("/api/v1/wealth/investments", headers=owner_headers)).json()) == 1
        assert len((await client.get("/api/v1/wealth/investments", headers=other_headers)).json()) == 1

        async with session_factory() as session:
            await set_tenant_context(session, owner["user"]["id"])
            positions = (await session.scalars(select(InvestmentPosition))).all()
            valuations = (await session.scalars(select(InvestmentValuation))).all()
            assert [str(row.id) for row in positions] == [owner_position.json()["id"]]
            assert len(valuations) == 1
            assert {str(row.user_id) for row in valuations} == {owner["user"]["id"]}

        async with session_factory() as session:
            positions = (await session.scalars(select(InvestmentPosition))).all()
            valuations = (await session.scalars(select(InvestmentValuation))).all()
            assert positions == []
            assert valuations == []

    postgres_test_runner(scenario)


def test_postgres_rls_isolates_investment_events(postgres_test_runner):
    async def scenario(client, session_factory):
        owner = await register(client, "pg-investment-event-owner@example.com")
        other = await register(client, "pg-investment-event-other@example.com")
        owner_headers = {"Authorization": f"Bearer {owner['access_token']}"}
        other_headers = {"Authorization": f"Bearer {other['access_token']}"}

        def position_payload(name: str, key: str):
            return {
                "name": name,
                "asset_type": "other",
                "currency": "BRL",
                "quantity": "1.00000000",
                "tracking_start_date": "2026-12-04",
                "average_cost_unit": "10.00000000",
                "current_price_unit": "10.00000000",
                "price_date": "2026-12-04",
                "price_source": "Manual",
                "idempotency_key": key,
            }

        owner_position = await client.post(
            "/api/v1/wealth/investments",
            headers=owner_headers,
            json=position_payload("Posição A", "pg-investment-event-position-a-001"),
        )
        other_position = await client.post(
            "/api/v1/wealth/investments",
            headers=other_headers,
            json=position_payload("Posição B", "pg-investment-event-position-b-001"),
        )
        assert owner_position.status_code == other_position.status_code == 201

        def event_payload(key: str):
            return {
                "event_type": "dividend",
                "gross_amount": "5.00",
                "occurred_at": "2026-12-05T12:00:00Z",
                "source": "Provento",
                "idempotency_key": key,
            }

        owner_event = await client.post(
            f"/api/v1/wealth/investments/{owner_position.json()['id']}/events",
            headers=owner_headers,
            json=event_payload("pg-investment-event-owner-001"),
        )
        other_event = await client.post(
            f"/api/v1/wealth/investments/{other_position.json()['id']}/events",
            headers=other_headers,
            json=event_payload("pg-investment-event-other-001"),
        )
        assert owner_event.status_code == other_event.status_code == 201

        async with session_factory() as session:
            await set_tenant_context(session, owner["user"]["id"])
            events = (await session.scalars(select(InvestmentEvent))).all()
            assert [str(row.id) for row in events] == [owner_event.json()["id"]]

        async with session_factory() as session:
            events = (await session.scalars(select(InvestmentEvent))).all()
            assert events == []

    postgres_test_runner(scenario)


def test_postgres_concurrent_transfer_reversal_with_distinct_keys_conflicts(
    postgres_test_runner,
):
    async def scenario(client, session_factory):
        user = await register(client, "pg-transfer-reversal-distinct@example.com")
        headers = {"Authorization": f"Bearer {user['access_token']}"}
        source = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Origem", "account_type": "checking"},
        )
        destination = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Destino", "account_type": "savings"},
        )
        transfer = await client.post(
            "/api/v1/finance/transfers",
            headers=headers,
            json={
                "source_account_id": source.json()["id"],
                "destination_account_id": destination.json()["id"],
                "amount": "60.00",
                "description": "Transferência para estorno concorrente",
                "idempotency_key": "pg-transfer-reversal-distinct-create-001",
            },
        )
        assert transfer.status_code == 201
        path = f"/api/v1/finance/transfers/{transfer.json()['id']}/reverse"
        responses = await asyncio.gather(
            client.post(path, headers=headers, params={"idempotency_key": "pg-transfer-reversal-distinct-a"}),
            client.post(path, headers=headers, params={"idempotency_key": "pg-transfer-reversal-distinct-b"}),
        )
        assert sorted(response.status_code for response in responses) == [201, 409], [
            response.status_code for response in responses
        ]
        listing = await client.get("/api/v1/finance/transactions", headers=headers)
        assert listing.status_code == 200
        assert len(listing.json()) == 4
        async with session_factory() as session:
            await set_tenant_context(session, user["user"]["id"])
            reversal_rows = (
                await session.scalars(
                    select(Transaction).where(
                        Transaction.user_id == user["user"]["id"],
                        Transaction.transfer_reversal_id.is_not(None),
                    )
                )
            ).all()
        assert len(reversal_rows) == 2
        assert len({row.transfer_reversal_id for row in reversal_rows}) == 1

    postgres_test_runner(scenario)


def test_postgres_concurrent_recurrence_same_key_is_idempotent(postgres_test_runner):
    async def scenario(client, session_factory):
        user = await register(client, "pg-recurrence-concurrent@example.com")
        headers = {"Authorization": f"Bearer {user['access_token']}"}
        account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta recorrente", "account_type": "checking"},
        )
        assert account.status_code == 201
        payload = {
            "account_id": account.json()["id"],
            "category_id": None,
            "transaction_type": "expense",
            "amount": "35.00",
            "description": "Assinatura recorrente",
            "frequency": "monthly",
            "interval_count": 1,
            "start_date": "2026-12-15",
            "end_date": "2027-12-15",
            "idempotency_key": "pg-recurrence-concurrent-same-key-001",
        }
        responses = await asyncio.gather(
            client.post("/api/v1/finance/recurrences", headers=headers, json=payload),
            client.post("/api/v1/finance/recurrences", headers=headers, json=payload),
        )
        assert sorted(response.status_code for response in responses) == [200, 201], [
            response.status_code for response in responses
        ]
        assert len({response.json()["id"] for response in responses}) == 1
        listing = await client.get("/api/v1/finance/recurrences", headers=headers)
        assert listing.status_code == 200
        assert len(listing.json()) == 1

    postgres_test_runner(scenario)


def test_postgres_concurrent_invoice_payments_cannot_overpay(postgres_test_runner):
    async def scenario(client, session_factory):
        user = await register(client, "pg-invoice-payment-race@example.com")
        headers = {"Authorization": f"Bearer {user['access_token']}"}
        credit_account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta cartão", "account_type": "credit"},
        )
        card = await client.post(
            "/api/v1/credit-cards",
            headers=headers,
            json={
                "account_id": credit_account.json()["id"],
                "name": "Cartão concorrente",
                "credit_limit": "5000.00",
                "closing_day": 25,
                "due_day": 5,
                "timezone": "America/Sao_Paulo",
            },
        )
        bank = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta corrente", "account_type": "checking", "opening_balance": "1000.00"},
        )
        assert credit_account.status_code == card.status_code == bank.status_code == 201
        purchase = await client.post(
            f"/api/v1/credit-cards/{card.json()['id']}/purchases",
            headers=headers,
            json={
                "description": "Compra para corrida de pagamento",
                "amount": "120.00",
                "installments_count": 1,
                "purchased_at": datetime.now(UTC).isoformat(),
                "idempotency_key": "pg-invoice-payment-race-purchase-001",
            },
        )
        assert purchase.status_code == 201
        invoices = await client.get(
            f"/api/v1/credit-cards/{card.json()['id']}/invoices", headers=headers
        )
        assert invoices.status_code == 200
        invoice = invoices.json()[0]
        path = f"/api/v1/credit-cards/{card.json()['id']}/invoices/{invoice['id']}/payments"

        async def pay(key):
            return await client.post(
                path,
                headers=headers,
                json={
                    "source_account_id": bank.json()["id"],
                    "amount": "80.00",
                    "paid_at": datetime.now(UTC).isoformat(),
                    "idempotency_key": key,
                },
            )

        responses = await asyncio.gather(
            pay("pg-invoice-payment-race-a"),
            pay("pg-invoice-payment-race-b"),
        )
        assert sorted(response.status_code for response in responses) == [201, 422], [
            response.status_code for response in responses
        ]
        assert all(response.status_code != 500 for response in responses)
        refreshed = await client.get(
            f"/api/v1/credit-cards/{card.json()['id']}/invoices", headers=headers
        )
        invoice_after = next(row for row in refreshed.json() if row["id"] == invoice["id"])
        assert invoice_after["paid_amount"] == "80.00"
        assert invoice_after["outstanding_amount"] == "40.00"
        assert invoice_after["status"] == "partially_paid"
        transactions = await client.get("/api/v1/finance/transactions", headers=headers)
        accepted = next(response for response in responses if response.status_code == 201)
        payment_transfer_id = accepted.json()["transfer_id"]
        payment_rows = [
            row for row in transactions.json()
            if row.get("transfer_id") == payment_transfer_id
        ]
        assert len(payment_rows) == 2
        assert {row["transaction_type"] for row in payment_rows} == {"expense", "income"}

    postgres_test_runner(scenario)


def test_postgres_rate_limit_cleanup_removes_expired_buckets(
    postgres_test_runner, monkeypatch
):
    monkeypatch.setattr(
        "sfi_api.rate_limit.get_settings",
        lambda: Settings(
            jwt_secret_key="test-only-secret-key-with-at-least-32-bytes"
        ),
    )

    async def scenario(client, session_factory):
        expired_hash = "f" * 64
        expired_at = datetime.now(UTC) - timedelta(minutes=5)
        async with session_factory() as session:
            session.add(
                RateLimitBucket(
                    key_hash=expired_hash,
                    window_start=expired_at,
                    hits=1,
                    expires_at=expired_at,
                )
            )
            await session.commit()

            await enforce_rate_limit(
                session,
                scope="login",
                identifier="postgres-cleanup-test@example.com",
                limit=10,
                window_seconds=60,
            )

            buckets = (await session.scalars(select(RateLimitBucket))).all()
            assert len(buckets) == 1
            assert buckets[0].key_hash != expired_hash

    postgres_test_runner(scenario)

def test_postgres_concurrent_transfer_creation_with_same_key_is_atomic_and_idempotent(
    postgres_test_runner,
):
    async def scenario(client, session_factory):
        user = await register(client, "pg-transfer-create-idempotent@example.com")
        headers = {"Authorization": f"Bearer {user['access_token']}"}
        source = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Origem", "account_type": "checking", "opening_balance": "500.00"},
        )
        destination = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Destino", "account_type": "savings"},
        )
        assert source.status_code == destination.status_code == 201
        payload = {
            "source_account_id": source.json()["id"],
            "destination_account_id": destination.json()["id"],
            "amount": "125.75",
            "description": "Transferência concorrente idempotente",
            "occurred_at": "2026-12-15T12:00:00+00:00",
            "idempotency_key": "pg-transfer-create-same-key-001",
        }

        responses = await asyncio.gather(
            client.post("/api/v1/finance/transfers", headers=headers, json=payload),
            client.post("/api/v1/finance/transfers", headers=headers, json=payload),
        )
        assert sorted(response.status_code for response in responses) == [200, 201], [
            response.status_code for response in responses
        ]
        transfer_ids = {response.json()["id"] for response in responses}
        assert len(transfer_ids) == 1

        transactions = await client.get("/api/v1/finance/transactions", headers=headers)
        assert transactions.status_code == 200
        transfer_rows = [
            row for row in transactions.json()
            if row.get("transfer_id") in transfer_ids
        ]
        assert len(transfer_rows) == 2
        assert {row["transaction_type"] for row in transfer_rows} == {"expense", "income"}
        assert {row["amount"] for row in transfer_rows} == {"125.75"}
        assert {row["currency"] for row in transfer_rows} == {"BRL"}
        assert {row["account_id"] for row in transfer_rows} == {
            source.json()["id"],
            destination.json()["id"],
        }

        source_balance = await client.get(
            f"/api/v1/finance/accounts/{source.json()['id']}/balance", headers=headers
        )
        destination_balance = await client.get(
            f"/api/v1/finance/accounts/{destination.json()['id']}/balance", headers=headers
        )
        assert source_balance.json()["balance"] == "374.25"
        assert destination_balance.json()["balance"] == "125.75"

    postgres_test_runner(scenario)


def test_postgres_invoice_payment_and_transfer_reversal_serialize_on_invoice(
    postgres_test_runner,
):
    async def scenario(client, session_factory):
        user = await register(client, "pg-invoice-reversal-race@example.com")
        headers = {"Authorization": f"Bearer {user['access_token']}"}
        credit_account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta cartão", "account_type": "credit"},
        )
        card = await client.post(
            "/api/v1/credit-cards",
            headers=headers,
            json={
                "account_id": credit_account.json()["id"],
                "name": "Cartão com estorno concorrente",
                "credit_limit": "5000.00",
                "closing_day": 25,
                "due_day": 5,
                "timezone": "America/Sao_Paulo",
            },
        )
        bank = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta corrente", "account_type": "checking", "opening_balance": "500.00"},
        )
        assert credit_account.status_code == card.status_code == bank.status_code == 201

        purchase = await client.post(
            f"/api/v1/credit-cards/{card.json()['id']}/purchases",
            headers=headers,
            json={
                "description": "Compra para corrida de estorno",
                "amount": "120.00",
                "installments_count": 1,
                "purchased_at": datetime.now(UTC).isoformat(),
                "idempotency_key": "pg-invoice-reversal-race-purchase-001",
            },
        )
        assert purchase.status_code == 201
        invoices = await client.get(
            f"/api/v1/credit-cards/{card.json()['id']}/invoices", headers=headers
        )
        assert invoices.status_code == 200
        invoice = invoices.json()[0]
        payment_path = (
            f"/api/v1/credit-cards/{card.json()['id']}/invoices/{invoice['id']}/payments"
        )
        initial_payment = await client.post(
            payment_path,
            headers=headers,
            json={
                "source_account_id": bank.json()["id"],
                "amount": "60.00",
                "paid_at": datetime.now(UTC).isoformat(),
                "idempotency_key": "pg-invoice-reversal-race-initial-001",
            },
        )
        assert initial_payment.status_code == 201
        reversal_path = (
            f"/api/v1/finance/transfers/{initial_payment.json()['transfer_id']}/reverse"
        )

        async def reverse():
            return await client.post(
                reversal_path,
                headers=headers,
                params={"idempotency_key": "pg-invoice-reversal-race-reverse-001"},
            )

        async def pay_remaining_or_full():
            return await client.post(
                payment_path,
                headers=headers,
                json={
                    "source_account_id": bank.json()["id"],
                    "amount": "120.00",
                    "paid_at": datetime.now(UTC).isoformat(),
                    "idempotency_key": "pg-invoice-reversal-race-new-payment-001",
                },
            )

        reversal_response, payment_response = await asyncio.gather(
            reverse(), pay_remaining_or_full()
        )
        assert reversal_response.status_code in {200, 201}
        assert payment_response.status_code in {201, 422}, payment_response.text

        refreshed = await client.get(
            f"/api/v1/credit-cards/{card.json()['id']}/invoices", headers=headers
        )
        assert refreshed.status_code == 200
        invoice_after = next(row for row in refreshed.json() if row["id"] == invoice["id"])
        if payment_response.status_code == 201:
            assert invoice_after["paid_amount"] == "120.00"
            assert invoice_after["outstanding_amount"] == "0.00"
            assert invoice_after["status"] == "paid"
        else:
            assert invoice_after["paid_amount"] == "0.00"
            assert invoice_after["outstanding_amount"] == "120.00"
            assert invoice_after["status"] == "open"

        bank_balance = await client.get(
            f"/api/v1/finance/accounts/{bank.json()['id']}/balance", headers=headers
        )
        assert bank_balance.status_code == 200
        expected_bank_balance = "380.00" if payment_response.status_code == 201 else "500.00"
        assert bank_balance.json()["balance"] == expected_bank_balance

    postgres_test_runner(scenario)


def test_postgres_reversing_one_partial_invoice_payment_preserves_other_payment(
    postgres_test_runner,
):
    async def scenario(client, session_factory):
        user = await register(client, "pg-invoice-partial-reversal@example.com")
        headers = {"Authorization": f"Bearer {user['access_token']}"}
        credit_account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta cartão", "account_type": "credit"},
        )
        card = await client.post(
            "/api/v1/credit-cards",
            headers=headers,
            json={
                "account_id": credit_account.json()["id"],
                "name": "Cartão com pagamentos parciais",
                "credit_limit": "5000.00",
                "closing_day": 25,
                "due_day": 5,
                "timezone": "America/Sao_Paulo",
            },
        )
        bank = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta corrente", "account_type": "checking", "opening_balance": "500.00"},
        )
        assert credit_account.status_code == card.status_code == bank.status_code == 201

        purchase = await client.post(
            f"/api/v1/credit-cards/{card.json()['id']}/purchases",
            headers=headers,
            json={
                "description": "Compra com dois pagamentos parciais",
                "amount": "120.00",
                "installments_count": 1,
                "purchased_at": datetime.now(UTC).isoformat(),
                "idempotency_key": "pg-invoice-partial-reversal-purchase-001",
            },
        )
        assert purchase.status_code == 201
        invoices = await client.get(
            f"/api/v1/credit-cards/{card.json()['id']}/invoices", headers=headers
        )
        assert invoices.status_code == 200
        invoice = invoices.json()[0]
        payment_path = (
            f"/api/v1/credit-cards/{card.json()['id']}/invoices/{invoice['id']}/payments"
        )

        async def pay(amount, key):
            return await client.post(
                payment_path,
                headers=headers,
                json={
                    "source_account_id": bank.json()["id"],
                    "amount": amount,
                    "paid_at": datetime.now(UTC).isoformat(),
                    "idempotency_key": key,
                },
            )

        first_payment = await pay("40.00", "pg-invoice-partial-first-001")
        second_payment = await pay("30.00", "pg-invoice-partial-second-001")
        assert first_payment.status_code == second_payment.status_code == 201
        assert first_payment.json()["outstanding_amount"] == "80.00"
        assert second_payment.json()["outstanding_amount"] == "50.00"
        assert second_payment.json()["status"] == "partially_paid"

        reversal = await client.post(
            f"/api/v1/finance/transfers/{first_payment.json()['transfer_id']}/reverse",
            headers=headers,
            params={"idempotency_key": "pg-invoice-partial-first-reversal-001"},
        )
        assert reversal.status_code == 201

        refreshed = await client.get(
            f"/api/v1/credit-cards/{card.json()['id']}/invoices", headers=headers
        )
        assert refreshed.status_code == 200
        invoice_after = next(row for row in refreshed.json() if row["id"] == invoice["id"])
        assert invoice_after["total_amount"] == "120.00"
        assert invoice_after["paid_amount"] == "30.00"
        assert invoice_after["outstanding_amount"] == "90.00"
        assert invoice_after["status"] == "partially_paid"

        bank_balance = await client.get(
            f"/api/v1/finance/accounts/{bank.json()['id']}/balance", headers=headers
        )
        credit_balance = await client.get(
            f"/api/v1/finance/accounts/{credit_account.json()['id']}/balance",
            headers=headers,
        )
        assert bank_balance.status_code == credit_balance.status_code == 200
        assert bank_balance.json()["balance"] == "470.00"
        assert credit_balance.json()["balance"] == "90.00"

        transactions = await client.get("/api/v1/finance/transactions", headers=headers)
        assert transactions.status_code == 200
        payment_rows = [
            row for row in transactions.json()
            if row.get("transfer_id") in {
                first_payment.json()["transfer_id"],
                second_payment.json()["transfer_id"],
            }
        ]
        assert len(payment_rows) == 4
        assert sum(
            Decimal(row["amount"])
            for row in payment_rows
            if row["account_id"] == bank.json()["id"]
            and row["transaction_type"] == "expense"
        ) == Decimal("70.00")
        assert sum(
            Decimal(row["amount"])
            for row in payment_rows
            if row["account_id"] == credit_account.json()["id"]
            and row["transaction_type"] == "income"
        ) == Decimal("70.00")

    postgres_test_runner(scenario)


def test_postgres_concurrent_invoice_payment_with_same_key_is_idempotent(
    postgres_test_runner,
):
    async def scenario(client, session_factory):
        user = await register(client, "pg-invoice-payment-idempotent@example.com")
        headers = {"Authorization": f"Bearer {user['access_token']}"}
        credit_account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta cartão", "account_type": "credit"},
        )
        card = await client.post(
            "/api/v1/credit-cards",
            headers=headers,
            json={
                "account_id": credit_account.json()["id"],
                "name": "Cartão pagamento idempotente",
                "credit_limit": "5000.00",
                "closing_day": 25,
                "due_day": 5,
                "timezone": "America/Sao_Paulo",
            },
        )
        bank = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={
                "name": "Conta corrente",
                "account_type": "checking",
                "opening_balance": "1000.00",
            },
        )
        assert credit_account.status_code == card.status_code == bank.status_code == 201

        purchase = await client.post(
            f"/api/v1/credit-cards/{card.json()['id']}/purchases",
            headers=headers,
            json={
                "description": "Compra para pagamento idempotente",
                "amount": "120.00",
                "installments_count": 1,
                "purchased_at": datetime.now(UTC).isoformat(),
                "idempotency_key": "pg-invoice-payment-idempotent-purchase-001",
            },
        )
        assert purchase.status_code == 201
        invoices = await client.get(
            f"/api/v1/credit-cards/{card.json()['id']}/invoices", headers=headers
        )
        assert invoices.status_code == 200
        invoice = invoices.json()[0]
        payment_path = (
            f"/api/v1/credit-cards/{card.json()['id']}/invoices/{invoice['id']}/payments"
        )
        payload = {
            "source_account_id": bank.json()["id"],
            "amount": "70.00",
            "paid_at": "2026-12-15T15:00:00+00:00",
            "idempotency_key": "pg-invoice-payment-same-key-001",
        }

        responses = await asyncio.gather(
            client.post(payment_path, headers=headers, json=payload),
            client.post(payment_path, headers=headers, json=payload),
        )
        assert sorted(response.status_code for response in responses) == [200, 201], [
            (response.status_code, response.text) for response in responses
        ]
        transfer_ids = {response.json()["transfer_id"] for response in responses}
        assert len(transfer_ids) == 1

        refreshed = await client.get(
            f"/api/v1/credit-cards/{card.json()['id']}/invoices", headers=headers
        )
        assert refreshed.status_code == 200
        invoice_after = next(row for row in refreshed.json() if row["id"] == invoice["id"])
        assert invoice_after["paid_amount"] == "70.00"
        assert invoice_after["outstanding_amount"] == "50.00"
        assert invoice_after["status"] == "partially_paid"

        transactions = await client.get("/api/v1/finance/transactions", headers=headers)
        assert transactions.status_code == 200
        payment_rows = [
            row for row in transactions.json() if row.get("transfer_id") in transfer_ids
        ]
        assert len(payment_rows) == 2
        assert {row["transaction_type"] for row in payment_rows} == {"expense", "income"}
        assert {row["amount"] for row in payment_rows} == {"70.00"}

        bank_balance = await client.get(
            f"/api/v1/finance/accounts/{bank.json()['id']}/balance", headers=headers
        )
        assert bank_balance.status_code == 200
        assert bank_balance.json()["balance"] == "930.00"

    postgres_test_runner(scenario)


def test_postgres_concurrent_card_purchase_reversal_same_key_is_idempotent(
    postgres_test_runner,
):
    async def scenario(client, session_factory):
        user = await register(client, "pg-card-purchase-reversal-idempotent@example.com")
        headers = {"Authorization": f"Bearer {user['access_token']}"}
        credit_account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Cartão", "account_type": "credit"},
        )
        card = await client.post(
            "/api/v1/credit-cards",
            headers=headers,
            json={
                "account_id": credit_account.json()["id"],
                "name": "Cartão com estorno idempotente",
                "credit_limit": "3000.00",
                "closing_day": 25,
                "due_day": 5,
            },
        )
        assert credit_account.status_code == card.status_code == 201
        purchase = await client.post(
            f"/api/v1/credit-cards/{card.json()['id']}/purchases",
            headers=headers,
            json={
                "description": "Compra concorrente para estornar",
                "amount": "120.00",
                "installments_count": 1,
                "purchased_at": datetime.now(UTC).isoformat(),
                "idempotency_key": "pg-card-reversal-purchase-001",
            },
        )
        assert purchase.status_code == 201
        path = (
            f"/api/v1/credit-cards/{card.json()['id']}/purchases/"
            f"{purchase.json()['id']}/reverse"
        )
        params = {"idempotency_key": "pg-card-reversal-same-key-001"}
        payload = {
            "reason": "Cancelamento pelo estabelecimento",
            "reversed_at": "2026-12-15T16:00:00+00:00",
        }
        responses = await asyncio.gather(
            client.post(path, headers=headers, params=params, json=payload),
            client.post(path, headers=headers, params=params, json=payload),
        )
        assert sorted(response.status_code for response in responses) == [200, 201], [
            (response.status_code, response.text) for response in responses
        ]
        reversal_ids = {response.json()["id"] for response in responses}
        assert len(reversal_ids) == 1
        assert all(response.json()["amount"] == "120.00" for response in responses)

        invoices = await client.get(
            f"/api/v1/credit-cards/{card.json()['id']}/invoices", headers=headers
        )
        invoice = invoices.json()[0]
        assert invoice["total_amount"] == "0.00"
        assert invoice["paid_amount"] == "0.00"
        assert invoice["outstanding_amount"] == "0.00"
        assert invoice["credit_amount"] == "0.00"

        transactions = await client.get("/api/v1/finance/transactions", headers=headers)
        assert transactions.status_code == 200
        rows = [
            row for row in transactions.json()
            if row["description"] == "Compra concorrente para estornar"
            or "Estorno de compra no cartão" in row["description"]
        ]
        assert len(rows) == 2
        assert {row["transaction_type"] for row in rows} == {"expense", "income"}

        balance = await client.get(
            f"/api/v1/finance/accounts/{credit_account.json()['id']}/balance",
            headers=headers,
        )
        assert balance.status_code == 200
        assert balance.json()["balance"] == "0.00"

    postgres_test_runner(scenario)


def test_postgres_card_purchase_reversal_serializes_with_invoice_payment(
    postgres_test_runner,
):
    async def scenario(client, session_factory):
        user = await register(client, "pg-card-reversal-payment-race@example.com")
        headers = {"Authorization": f"Bearer {user['access_token']}"}
        credit_account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Cartão", "account_type": "credit"},
        )
        card = await client.post(
            "/api/v1/credit-cards",
            headers=headers,
            json={
                "account_id": credit_account.json()["id"],
                "name": "Cartão com estorno e pagamento",
                "credit_limit": "3000.00",
                "closing_day": 25,
                "due_day": 5,
            },
        )
        bank = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Conta bancária", "account_type": "checking", "opening_balance": "500.00"},
        )
        assert credit_account.status_code == card.status_code == bank.status_code == 201
        purchase = await client.post(
            f"/api/v1/credit-cards/{card.json()['id']}/purchases",
            headers=headers,
            json={
                "description": "Compra com pagamento concorrente",
                "amount": "120.00",
                "installments_count": 1,
                "purchased_at": datetime.now(UTC).isoformat(),
                "idempotency_key": "pg-card-reversal-race-purchase-001",
            },
        )
        assert purchase.status_code == 201
        invoices = await client.get(
            f"/api/v1/credit-cards/{card.json()['id']}/invoices", headers=headers
        )
        invoice = invoices.json()[0]
        payment_path = (
            f"/api/v1/credit-cards/{card.json()['id']}/invoices/{invoice['id']}/payments"
        )
        initial = await client.post(
            payment_path,
            headers=headers,
            json={
                "source_account_id": bank.json()["id"],
                "amount": "60.00",
                "paid_at": datetime.now(UTC).isoformat(),
                "idempotency_key": "pg-card-reversal-race-initial-payment-001",
            },
        )
        assert initial.status_code == 201
        reversal_path = (
            f"/api/v1/credit-cards/{card.json()['id']}/purchases/"
            f"{purchase.json()['id']}/reverse"
        )

        async def reverse_purchase():
            return await client.post(
                reversal_path,
                headers=headers,
                params={"idempotency_key": "pg-card-reversal-race-reverse-001"},
                json={"reason": "Cancelamento"},
            )

        async def pay_remaining():
            return await client.post(
                payment_path,
                headers=headers,
                json={
                    "source_account_id": bank.json()["id"],
                    "amount": "60.00",
                    "paid_at": datetime.now(UTC).isoformat(),
                    "idempotency_key": "pg-card-reversal-race-second-payment-001",
                },
            )

        reversal_response, payment_response = await asyncio.gather(
            reverse_purchase(), pay_remaining()
        )
        assert reversal_response.status_code in {200, 201}, reversal_response.text
        assert payment_response.status_code in {201, 409, 422}, payment_response.text

        refreshed = await client.get(
            f"/api/v1/credit-cards/{card.json()['id']}/invoices", headers=headers
        )
        invoice_after = refreshed.json()[0]
        assert invoice_after["total_amount"] == "0.00"
        assert invoice_after["outstanding_amount"] == "0.00"
        if payment_response.status_code == 201:
            assert invoice_after["paid_amount"] == "120.00"
            assert invoice_after["credit_amount"] == "120.00"
            expected_bank_balance = "380.00"
        else:
            assert invoice_after["paid_amount"] == "60.00"
            assert invoice_after["credit_amount"] == "60.00"
            expected_bank_balance = "440.00"

        bank_balance = await client.get(
            f"/api/v1/finance/accounts/{bank.json()['id']}/balance", headers=headers
        )
        assert bank_balance.status_code == 200
        assert bank_balance.json()["balance"] == expected_bank_balance

    postgres_test_runner(scenario)



def test_postgres_card_purchase_reversal_constraints_reject_incomplete_or_foreign_allocations(
    postgres_test_runner,
):
    async def scenario(client, session_factory):
        user = await register(client, "pg-card-reversal-db-invariants@example.com")
        user_id = user["user"]["id"]
        headers = {"Authorization": f"Bearer {user['access_token']}"}
        credit_account = await client.post(
            "/api/v1/finance/accounts",
            headers=headers,
            json={"name": "Cartão", "account_type": "credit"},
        )
        card = await client.post(
            "/api/v1/credit-cards",
            headers=headers,
            json={
                "account_id": credit_account.json()["id"],
                "name": "Cartão — invariantes do banco",
                "credit_limit": "3000.00",
                "closing_day": 25,
                "due_day": 5,
            },
        )
        assert credit_account.status_code == card.status_code == 201

        async def create_purchase(description: str, key: str):
            response = await client.post(
                f"/api/v1/credit-cards/{card.json()['id']}/purchases",
                headers=headers,
                json={
                    "description": description,
                    "amount": "80.00",
                    "installments_count": 1,
                    "purchased_at": datetime.now(UTC).isoformat(),
                    "idempotency_key": key,
                },
            )
            assert response.status_code == 201, response.text
            return response.json()

        first = await create_purchase(
            "Compra de origem do estorno", "pg-card-reversal-db-first-001"
        )
        second = await create_purchase(
            "Compra que não pertence ao estorno", "pg-card-reversal-db-second-001"
        )
        reversal_response = await client.post(
            f"/api/v1/credit-cards/{card.json()['id']}/purchases/{first['id']}/reverse",
            headers=headers,
            params={"idempotency_key": "pg-card-reversal-db-reversal-001"},
            json={"reason": "Teste de integridade"},
        )
        assert reversal_response.status_code == 201, reversal_response.text
        reversal_id = reversal_response.json()["id"]

        second_invoices = await client.get(
            f"/api/v1/credit-cards/{card.json()['id']}/invoices",
            headers=headers,
        )
        second_invoice_id = None
        second_installment = None
        for invoice in second_invoices.json():
            lines_response = await client.get(
                f"/api/v1/credit-cards/{card.json()['id']}/invoices/{invoice['id']}/installments",
                headers=headers,
            )
            assert lines_response.status_code == 200
            match = next(
                (row for row in lines_response.json() if row["purchase_id"] == second["id"]),
                None,
            )
            if match is not None:
                second_invoice_id = invoice["id"]
                second_installment = match
                break
        assert second_invoice_id is not None
        assert second_installment is not None

        async with session_factory() as session:
            await set_tenant_context(session, user_id)
            session.add(
                CreditCardPurchaseReversalAllocation(
                    user_id=uuid.UUID(user_id),
                    reversal_id=uuid.UUID(reversal_id),
                    installment_id=uuid.UUID(second_installment["id"]),
                    invoice_id=uuid.UUID(second_invoice_id),
                    amount=Decimal("80.00"),
                )
            )
            with pytest.raises(DBAPIError):
                await session.flush()
            await session.rollback()

        async with session_factory() as session:
            await set_tenant_context(session, user_id)
            partial_reversal = CreditCardPurchaseReversal(
                user_id=uuid.UUID(user_id),
                purchase_id=uuid.UUID(second["id"]),
                amount=Decimal("80.00"),
                currency="BRL",
                idempotency_key="pg-card-reversal-db-partial-001",
                reason="Não deve aceitar alocação parcial",
                reversed_at=datetime.now(UTC),
            )
            session.add(partial_reversal)
            await session.flush()
            session.add(
                CreditCardPurchaseReversalAllocation(
                    user_id=uuid.UUID(user_id),
                    reversal_id=partial_reversal.id,
                    installment_id=uuid.UUID(second_installment["id"]),
                    invoice_id=uuid.UUID(second_invoice_id),
                    amount=Decimal("79.99"),
                )
            )
            with pytest.raises(DBAPIError):
                await session.flush()
            await session.rollback()

        async with session_factory() as session:
            await set_tenant_context(session, user_id)
            session.add(
                CreditCardPurchaseReversal(
                    user_id=uuid.UUID(user_id),
                    purchase_id=uuid.UUID(second["id"]),
                    amount=Decimal("80.00"),
                    currency="BRL",
                    idempotency_key="pg-card-reversal-db-incomplete-001",
                    reason="Não deve persistir sem alocações",
                    reversed_at=datetime.now(UTC),
                )
            )
            with pytest.raises(DBAPIError):
                await session.commit()
            await session.rollback()

        invoices = await client.get(
            f"/api/v1/credit-cards/{card.json()['id']}/invoices",
            headers=headers,
        )
        assert invoices.status_code == 200

    postgres_test_runner(scenario)
