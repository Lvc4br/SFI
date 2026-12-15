import uuid
from datetime import datetime
from decimal import Decimal
from decimal import Decimal

from pydantic import BaseModel


class CreditCardInvoiceLineResponse(BaseModel):
    id: uuid.UUID
    purchase_id: uuid.UUID
    installment_number: int
    amount: Decimal
    reversed_amount: Decimal = Decimal("0.00")
    net_amount: Decimal | None = None
    description: str
    purchased_at: datetime
    category_id: uuid.UUID | None
