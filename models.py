from pydantic import BaseModel
from datetime import date, datetime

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