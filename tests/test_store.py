import pytest
from store import Store
from datetime import date, datetime

@pytest.fixture
def store():
  return Store()

def test_get_all_customers(store):
  assert len(store.customers) == 10

  customer_ids = ["CUST-101", "CUST-102", "CUST-103", "CUST-104", "CUST-105", "CUST-106", "CUST-107", "CUST-108", "CUST-109", "CUST-110"]
  assert list(store.customers.keys()) == [id for id in customer_ids]

def test_get_all_orders(store):
  assert len(store.orders) == 24

  order_ids = ["ORD-4810", "ORD-4845", "ORD-4892", "ORD-4915", "ORD-4933", "ORD-4950", "ORD-4962", "ORD-4966", "ORD-4970", "ORD-4978", "ORD-4981", "ORD-4984", "ORD-4987", "ORD-4990", "ORD-5001", "ORD-5002", "ORD-5003", "ORD-5004", "ORD-5005", "ORD-5006", "ORD-5007", "ORD-5008", "ORD-5009", "ORD-5010"]

  assert list(store.orders.keys()) == [id for id in order_ids]

def test_get_all_tickets(store):
  assert len(store.tickets) == 10
  ticket_ids = ["TCK-001", "TCK-002", "TCK-003", "TCK-004", "TCK-005", "TCK-006", "TCK-007", "TCK-008", "TCK-009", "TCK-010"]

  assert list(store.tickets.keys()) == [id for id in ticket_ids]

def test_get_customer(store):
  customer = store.get_customer("CUST-104")
   
  correct_customer = {
      "customer_id": "CUST-104",
      "name": "Devon Brooks",
      "email": "dbrooks@example.com",
      "tier": "STANDARD",
      "created_at": date.fromisoformat("2025-11-05"),
      "prior_refunds_30d": 3,
      "lifetime_orders": 6
    }

  assert customer.model_dump() == correct_customer

def test_get_unknown_customer(store):
  customer = store.get_customer("CUST-100")

  assert customer is None

def test_get_order(store):
  order = store.get_order("ORD-5001")

  correct_order = {
      "order_id": "ORD-5001",
      "customer_id": "CUST-101",
      "item": "Thermal Label Printer",
      "amount": 45.0,
      "currency": "USD",
      "status": "DELIVERED",
      "order_date": date.fromisoformat("2026-02-24"),
      "delivery_date": date.fromisoformat("2026-02-27")
    }

  assert order.model_dump() == correct_order

def test_get_unknown_order(store):
  order = store.get_order("ORD-3001")

  assert order is None

def test_get_ticket(store):
  ticket = store.get_ticket("TCK-007")

  correct_ticket = {
      "ticket_id": "TCK-007",
      "customer_id": "CUST-107",
      "order_id": "ORD-5007",
      "created_at": datetime.fromisoformat("2026-03-02T10:45:00Z"),
      "has_photo_attachment": True,
      "message": "The Anti-Static Bubble Wrap Roll (ORD-5007) arrived torn and dirty\u2014photos attached. Can you refund the $49?"
    }

  assert ticket.model_dump() == correct_ticket

def test_get_unknown_ticket(store):
  assert store.get_ticket("TCK-999") is None

def test_reference_date(store):
  assert store.reference_date == date(2026, 3, 2)

def test_in_transit_order_has_no_delivery_date(store):
  assert store.get_order("ORD-5008").delivery_date is None