# ruff: noqa: E501
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from sfi_api.database import get_session
from sfi_api.dependencies import get_current_user
from sfi_api.models.debt_goal_patrimony import (
    Debt,
    DebtPayment,
    GoalContribution,
    PatrimonyItem,
    SavingsGoal,
)
from sfi_api.models.finance import Account, Transaction
from sfi_api.models.user import User
from sfi_api.schemas.debt_goal_patrimony import (
    DebtCreate,
    DebtPaymentCreate,
    DebtPaymentResponse,
    DebtResponse,
    GoalContributionCreate,
    GoalContributionResponse,
    NetWorthCurrencyTotal,
    NetWorthResponse,
    PatrimonyItemCreate,
    PatrimonyItemResponse,
    SavingsGoalCreate,
    SavingsGoalResponse,
)

router = APIRouter(prefix="/wealth", tags=["wealth"])

def _same_instant(left: datetime, right: datetime) -> bool:
    if left.tzinfo is None or left.utcoffset() is None:
        left = left.replace(tzinfo=UTC)
    if right.tzinfo is None or right.utcoffset() is None:
        right = right.replace(tzinfo=UTC)
    return left.astimezone(UTC) == right.astimezone(UTC)



@router.post("/debts", response_model=DebtResponse, status_code=status.HTTP_201_CREATED)
async def create_debt(
    payload: DebtCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> DebtResponse:
    initial_balance = (
        payload.current_balance
        if payload.current_balance is not None
        else payload.original_amount
    )
    debt = Debt(
        user_id=user.id,
        current_balance=initial_balance,
        status="paid" if initial_balance == 0 else "active",
        **payload.model_dump(exclude={"current_balance"}),
    )
    session.add(debt)
    await session.commit()
    await session.refresh(debt)
    return DebtResponse.model_validate(debt)


@router.get("/debts", response_model=list[DebtResponse])
async def list_debts(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[DebtResponse]:
    debts = await session.scalars(
        select(Debt).where(Debt.user_id == user.id).order_by(Debt.created_at.desc())
    )
    return [DebtResponse.model_validate(item) for item in debts.all()]


@router.post(
    "/debts/{debt_id}/payments",
    response_model=DebtPaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def pay_debt(
    debt_id: uuid.UUID,
    payload: DebtPaymentCreate,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> DebtPaymentResponse:
    debt = await session.scalar(
        select(Debt).where(Debt.id == debt_id, Debt.user_id == user.id).with_for_update()
    )
    if debt is None:
        raise HTTPException(status_code=404, detail="Dívida não encontrada.")
    existing = await session.scalar(
        select(DebtPayment).where(
            DebtPayment.user_id == user.id,
            DebtPayment.idempotency_key == payload.idempotency_key,
        )
    )
    if existing is not None:
        if (
            existing.debt_id != debt_id
            or existing.account_id != payload.account_id
            or existing.amount != payload.amount
            or not _same_instant(existing.paid_at, payload.paid_at)
        ):
            raise HTTPException(status_code=409, detail="Chave de idempotência reutilizada com outros dados.")
        response.status_code = status.HTTP_200_OK
        return DebtPaymentResponse.model_validate(existing)

    if debt.status != "active" or payload.amount > debt.current_balance:
        raise HTTPException(status_code=422, detail="O pagamento excede o saldo atual da dívida.")
    account = await session.scalar(
        select(Account).where(Account.id == payload.account_id, Account.user_id == user.id)
    )
    if account is None:
        raise HTTPException(status_code=404, detail="Conta de pagamento não encontrada.")
    if account.account_type == "credit":
        raise HTTPException(status_code=422, detail="Use uma conta bancária, não um cartão de crédito, para pagar a dívida.")
    if account.currency != debt.currency:
        raise HTTPException(status_code=422, detail="A moeda da conta não corresponde à moeda da dívida.")

    payment_id = uuid.uuid4()
    transaction = Transaction(
        user_id=user.id,
        account_id=account.id,
        category_id=None,
        transaction_type="expense",
        amount=payload.amount,
        currency=account.currency,
        description=f"Pagamento de dívida: {debt.name}",
        idempotency_key=f"debt-payment-{payment_id.hex}",
        occurred_at=payload.paid_at,
    )
    session.add(transaction)
    await session.flush()
    payment = DebtPayment(
        id=payment_id,
        user_id=user.id,
        debt_id=debt.id,
        account_id=account.id,
        transaction_id=transaction.id,
        amount=payload.amount,
        paid_at=payload.paid_at,
        idempotency_key=payload.idempotency_key,
    )
    session.add(payment)
    debt.current_balance -= payload.amount
    debt.updated_at = datetime.now(UTC)
    if debt.current_balance == 0:
        debt.status = "paid"
    try:
        await session.commit()
        await session.refresh(payment)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Conflito ao registrar o pagamento da dívida.") from None
    return DebtPaymentResponse.model_validate(payment)


@router.post("/goals", response_model=SavingsGoalResponse, status_code=status.HTTP_201_CREATED)
async def create_savings_goal(
    payload: SavingsGoalCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> SavingsGoalResponse:
    if payload.target_account_id is not None:
        account = await session.scalar(
            select(Account).where(
                Account.id == payload.target_account_id,
                Account.user_id == user.id,
            )
        )
        if account is None:
            raise HTTPException(status_code=404, detail="Conta vinculada à meta não encontrada.")
        if account.account_type == "credit":
            raise HTTPException(status_code=422, detail="Vincule a meta a uma conta de reserva, não a um cartão de crédito.")
        if account.currency != payload.currency:
            raise HTTPException(status_code=422, detail="A moeda da meta precisa corresponder à conta vinculada.")
    goal = SavingsGoal(user_id=user.id, **payload.model_dump())
    session.add(goal)
    await session.commit()
    await session.refresh(goal)
    return SavingsGoalResponse.model_validate(goal)


@router.get("/goals", response_model=list[SavingsGoalResponse])
async def list_savings_goals(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[SavingsGoalResponse]:
    goals = await session.scalars(
        select(SavingsGoal).where(SavingsGoal.user_id == user.id).order_by(SavingsGoal.created_at.desc())
    )
    return [SavingsGoalResponse.model_validate(item) for item in goals.all()]


@router.post(
    "/goals/{goal_id}/contributions",
    response_model=GoalContributionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def contribute_to_goal(
    goal_id: uuid.UUID,
    payload: GoalContributionCreate,
    response: Response,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> GoalContributionResponse:
    goal = await session.scalar(
        select(SavingsGoal).where(SavingsGoal.id == goal_id, SavingsGoal.user_id == user.id).with_for_update()
    )
    if goal is None:
        raise HTTPException(status_code=404, detail="Meta não encontrada.")
    existing = await session.scalar(
        select(GoalContribution).where(
            GoalContribution.user_id == user.id,
            GoalContribution.idempotency_key == payload.idempotency_key,
        )
    )
    if existing is not None:
        if existing.goal_id != goal_id or existing.amount != payload.amount or not _same_instant(existing.occurred_at, payload.occurred_at):
            raise HTTPException(status_code=409, detail="Chave de idempotência reutilizada com outros dados.")
        response.status_code = status.HTTP_200_OK
        return GoalContributionResponse.model_validate(existing)
    if goal.status != "active":
        raise HTTPException(status_code=409, detail="Esta meta não está mais ativa.")
    contribution = GoalContribution(
        user_id=user.id,
        goal_id=goal_id,
        **payload.model_dump(),
    )
    session.add(contribution)
    goal.current_amount += payload.amount
    goal.updated_at = datetime.now(UTC)
    if goal.current_amount >= goal.target_amount:
        goal.status = "completed"
    try:
        await session.commit()
        await session.refresh(contribution)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status_code=409, detail="Conflito ao registrar o aporte.") from None
    return GoalContributionResponse.model_validate(contribution)


@router.post("/patrimony", response_model=PatrimonyItemResponse, status_code=status.HTTP_201_CREATED)
async def create_patrimony_item(
    payload: PatrimonyItemCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> PatrimonyItemResponse:
    item = PatrimonyItem(user_id=user.id, **payload.model_dump())
    session.add(item)
    await session.commit()
    await session.refresh(item)
    return PatrimonyItemResponse.model_validate(item)


@router.get("/patrimony", response_model=list[PatrimonyItemResponse])
async def list_patrimony_items(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> list[PatrimonyItemResponse]:
    items = await session.scalars(
        select(PatrimonyItem).where(PatrimonyItem.user_id == user.id).order_by(PatrimonyItem.valuation_date.desc())
    )
    return [PatrimonyItemResponse.model_validate(item) for item in items.all()]


@router.get("/net-worth", response_model=NetWorthResponse)
async def get_net_worth(
    session: AsyncSession = Depends(get_session),  # noqa: B008
    user: User = Depends(get_current_user),  # noqa: B008
) -> NetWorthResponse:
    items_result = await session.scalars(
        select(PatrimonyItem).where(PatrimonyItem.user_id == user.id)
    )
    debt_result = await session.scalars(
        select(Debt).where(Debt.user_id == user.id, Debt.status != "archived")
    )
    items = list(items_result.all())
    debts = list(debt_result.all())
    accounts_result = await session.scalars(
        select(Account).where(Account.user_id == user.id)
    )
    accounts = list(accounts_result.all())
    transaction_totals = await session.execute(
        select(
            Transaction.account_id,
            func.coalesce(
                func.sum(
                    case(
                        (Transaction.transaction_type == "income", Transaction.amount),
                        else_=-Transaction.amount,
                    )
                ),
                0,
            ),
        )
        .where(Transaction.user_id == user.id)
        .group_by(Transaction.account_id)
    )
    net_by_account = {account_id: Decimal(amount) for account_id, amount in transaction_totals.all()}
    balances = {}
    for account in accounts:
        net = net_by_account.get(account.id, Decimal("0.00"))
        balances[account.id] = (
            account.opening_balance - net
            if account.account_type == "credit"
            else account.opening_balance + net
        )
    totals: dict[str, dict[str, Decimal]] = defaultdict(
        lambda: {"assets": Decimal("0.00"), "liabilities": Decimal("0.00"), "debts": Decimal("0.00")}
    )
    for item in items:
        key = item.currency
        totals[key]["assets" if item.item_type == "asset" else "liabilities"] += item.current_value
    for account in accounts:
        balance = balances[account.id]
        if account.account_type == "credit":
            if balance >= 0:
                totals[account.currency]["liabilities"] += balance
            else:
                totals[account.currency]["assets"] += -balance
        elif balance >= 0:
            totals[account.currency]["assets"] += balance
        else:
            totals[account.currency]["liabilities"] += -balance
    for debt in debts:
        totals[debt.currency]["debts"] += debt.current_balance
    currency_totals = [
        NetWorthCurrencyTotal(
            currency=currency,
            assets=values["assets"],
            liabilities=values["liabilities"] + values["debts"],
            debts=values["debts"],
            net_worth=values["assets"] - values["liabilities"] - values["debts"],
        )
        for currency, values in sorted(totals.items())
    ]
    return NetWorthResponse(
        as_of=date.today(),
        totals_by_currency=currency_totals,
        items=[PatrimonyItemResponse.model_validate(item) for item in items],
        debts=[DebtResponse.model_validate(debt) for debt in debts],
    )
