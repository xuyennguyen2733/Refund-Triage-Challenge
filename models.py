from pydantic import BaseModel, Field
from datetime import date, datetime
from typing import Literal
from itertools import count

escalation_numbers = count(1)

Action = Literal[
        "AUTO_REFUNDED",
        "ESCALATED",
        "REQUEST_MORE_INFO",
        "DENIED",
        "EVALUATE_DAMAGE_CLAIM"
      ]

Queue = Literal[
        "PENDING_HUMAN_APPROVAL",
        "FRAUD_REVIEW"
      ]


class Customer(BaseModel):
    customer_id: str
    name: str
    email: str
    tier: str
    created_at: date
    prior_refunds_30d: int
    lifetime_orders: int

class Order(BaseModel):
    order_id: str
    customer_id: str
    item: str
    amount: float
    currency: str
    status: str
    order_date: date
    delivery_date: date | None

class Ticket(BaseModel):
    ticket_id: str
    customer_id: str
    order_id: str
    created_at: datetime
    has_photo_attachment: bool
    message: str

class DecisionOutput(BaseModel):
    ticket_id: str
    order_id: str
    action: Action
    queue: Queue | None
    refund_executed: bool
    reason: str
    customer_response: str

class NextStep(BaseModel):
    action: Action
    queue: Queue | None = None
    reason: str

class Refund(BaseModel):
    order_id: str
    amount: float
    reason: str

class Escalation(BaseModel):
    escalation_id: str = Field(default_factory=lambda: f"ESC-{next(escalation_numbers):03d}")
    ticket_id: str
    order_id: str
    queue: Queue
    reason: str