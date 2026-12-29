import pytest
import policy
from datetime import date, datetime, timedelta
from models import Customer, Order, Ticket
from store import Store

import agent

@pytest.fixture
def store(monkeypatch):
  store = Store()
  monkeypatch.setattr(policy, "store", store)
  customer = Customer(
      customer_id="CUST-100",
      name="Test Customer",
      email="",
      tier="STANDARD",
      created_at=date.fromisoformat("2024-01-01"),
      prior_refunds_30d=0,
      lifetime_orders=10
    )
  store.customers[customer.customer_id] = customer
  order = Order(
      order_id="ORD-9001",
      customer_id="CUST-100",
      item="Packing Tape",
      amount=28.0,
      currency="USD",
      status="DELIVERED",
      order_date=store.reference_date - timedelta(days=15),
      delivery_date=store.reference_date - timedelta(days=5)
    )
  store.orders[order.order_id] = order

  ticket = Ticket(
    ticket_id="TCK-901",
    customer_id=order.customer_id,
    order_id=order.order_id,
    created_at=datetime.fromisoformat("2026-03-02T09:00:00Z"),
    has_photo_attachment=False,
    message="I ordered the wrong size of Packing Tape (ORD-9001). It is unopened. Can I get a refund?"
  )
  store.tickets[ticket.ticket_id] = ticket
  return store

def test_auto_refund_approved(store):
  ticket = store.get_ticket("TCK-901")

  decision = policy.evaluate_request(ticket, claim_damage=False)

  assert decision.reason == "Request is within 14 days and under $100."
  assert decision.action == "AUTO_REFUNDED"
  assert decision.queue is None

def test_auto_refund_on_14_days_approved(store):
  order = store.get_order("ORD-9001")
  ticket = store.get_ticket("TCK-901")

  order.delivery_date = store.reference_date - timedelta(days=14)

  decision = policy.evaluate_request(ticket, claim_damage=False)

  assert decision.action == "AUTO_REFUNDED"
  assert decision.queue is None
  assert decision.reason == "Request is within 14 days and under $100."

def test_auto_refund_on_under_100_dollars_approved(store):
  order = store.get_order("ORD-9001")
  ticket = store.get_ticket("TCK-901")

  order.amount = 99.99

  decision = policy.evaluate_request(ticket, claim_damage=False)

  assert decision.action == "AUTO_REFUNDED"
  assert decision.queue is None
  assert decision.reason == "Request is within 14 days and under $100."

def test_auto_refund_denied_purchase_too_old(store):
  order = store.get_order("ORD-9001")
  ticket = store.get_ticket("TCK-901")

  order.delivery_date = store.reference_date - timedelta(days=15)

  decision = policy.evaluate_request(ticket, claim_damage=False)

  assert decision.action == "DENIED"
  assert decision.queue is None
  assert decision.reason == "Request denied due to exceeding the 14-day limit for refunds."

def test_auto_refund_denied_purchase_status_in_transit(store):
  order = store.get_order("ORD-9001")
  ticket = store.get_ticket("TCK-901")

  order.status = "IN_TRANSIT"
  order.delivery_date = None

  decision = policy.evaluate_request(ticket, claim_damage=False)

  assert decision.action == "DENIED"
  assert decision.queue is None
  assert decision.reason == "Request is for an order that has not been delivered yet."


def test_auto_refund_denied_already_refunded(store):
  order = store.get_order("ORD-9001")
  ticket = store.get_ticket("TCK-901")
  order.status = "REFUNDED"

  decision = policy.evaluate_request(ticket, claim_damage=False)
  assert decision.action == "DENIED"
  assert decision.queue is None
  assert decision.reason == "Request has already been refunded."

def test_auto_refund_escalated_pending_human_approval(store):
  order = store.get_order("ORD-9001")
  ticket = store.get_ticket("TCK-901")

  order.amount = 100.0
  decision = policy.evaluate_request(ticket, claim_damage=False)
  assert decision.action == "ESCALATED"
  assert decision.queue == "PENDING_HUMAN_APPROVAL"
  assert decision.reason == "High amount purchase, requesting human approval."

def test_auto_refund_eligible_escalated_fraud_review(store):
  order = store.get_order("ORD-9001")
  ticket = store.get_ticket("TCK-901")

  customer = store.get_customer(order.customer_id)
  customer.prior_refunds_30d = 2

  decision = policy.evaluate_request(ticket, claim_damage=False)
  assert decision.action == "ESCALATED"
  assert decision.queue == "FRAUD_REVIEW"
  assert decision.reason == "High frequency of refunds in the last 30 days, requesting human approval."

def test_auto_refund_ineligible_escalated_fraud_review(store):
  order = store.get_order("ORD-9001")
  ticket = store.get_ticket("TCK-901")

  order.amount = 150.0

  customer = store.get_customer(order.customer_id)
  customer.prior_refunds_30d = 2

  decision = policy.evaluate_request(ticket, claim_damage=False)
  assert decision.action == "ESCALATED"
  assert decision.queue == "FRAUD_REVIEW"
  assert decision.reason == "High frequency of refunds in the last 30 days, requesting human approval."

def test_damage_claimed_no_photo_auto_refund_eligible_request_more_info(store):
  ticket = store.get_ticket("TCK-901")
  ticket.message = "The box came soking wet, and half of the tape roll was rendered unusable."
  decision = policy.evaluate_request(ticket, claim_damage=True)
  assert decision.action == "REQUEST_MORE_INFO"
  assert decision.queue is None
  assert decision.reason == "No photo evidence of damage. Requesting more information."

def test_damage_claimed_no_photo_auto_refund_ineligible_request_more_info_escalate_pending_human_approval(store):
  ticket = store.get_ticket("TCK-901")
  ticket.message = "The box came soking wet, and half of the tape roll was rendered unusable."
  order = store.get_order(ticket.order_id)
  order.delivery_date = store.reference_date - timedelta(days=20)
  decision = policy.evaluate_request(ticket, claim_damage=True)
  assert decision.action == "REQUEST_MORE_INFO"
  assert decision.queue is None
  assert decision.reason == "No photo evidence of damage. Requesting more information."

def test_damage_claimed_no_photo_auto_refund_eligible_request_more_info_escalated_fraud_review(store):
  ticket = store.get_ticket("TCK-901")
  ticket.message = "The box came soking wet, and half of the tape roll was rendered unusable."
  customer = store.get_customer(ticket.customer_id)
  customer.prior_refunds_30d = 3
  decision = policy.evaluate_request(ticket, claim_damage=True)
  assert decision.action == "REQUEST_MORE_INFO"
  assert decision.queue is None
  assert decision.reason == "No photo evidence of damage. Requesting more information."

def test_damage_claimed_no_photo_auto_refund_ineligible_request_more_info_fraud_suspicious(store):
  ticket = store.get_ticket("TCK-901")
  ticket.message = "The box came soking wet, and half of the tape roll was rendered unusable."
  order = store.get_order(ticket.order_id)
  order.amount = 150.0
  customer = store.get_customer(ticket.customer_id)
  customer.prior_refunds_30d = 3
  decision = policy.evaluate_request(ticket, claim_damage=True)
  assert decision.action == "REQUEST_MORE_INFO"
  assert decision.queue is None
  assert decision.reason == "No photo evidence of damage. Requesting more information."

def test_damage_claimed_with_photo_eligible_escalated_pending_human_approval(store):
  ticket = store.get_ticket("TCK-901")
  ticket.message = "The box came soking wet, and half of the tape roll was rendered unusable."
  ticket.has_photo_attachment = True
  decision = policy.evaluate_request(ticket, claim_damage=True)
  assert decision.action == "ESCALATED"
  assert decision.queue == "PENDING_HUMAN_APPROVAL"
  assert decision.reason == "Photo evidence of damage provided. Requesting human approval."

def test_damage_claimed_with_photo_high_amount_escalated_pending_human_approval(store):
  ticket = store.get_ticket("TCK-901")
  ticket.message = "The box came soking wet, and half of the tape roll was rendered unusable."
  ticket.has_photo_attachment = True
  order = store.get_order(ticket.order_id)
  order.amount = 150.0
  decision = policy.evaluate_request(ticket, claim_damage=True)
  assert decision.action == "ESCALATED"
  assert decision.queue == "PENDING_HUMAN_APPROVAL"
  assert decision.reason == "High amount purchase, requesting human approval."

#def test_damage_claimed_with_photo_unclear_photo_escalated_pending_human_approval(store):
#  ticket = store.get_ticket("TCK-901")
#  ticket.message = "The box came soking wet, and half of the tape roll was rendered unusable."
#  ticket.has_photo_attachment = True
#  decision = policy.evaluate_request(ticket, claim_damage=True)
#  assert decision.action == "ESCALATED"
#  assert decision.queue == "PENDING_HUMAN_APPROVAL"
#  assert decision.reason == "Photo evidence of damage provided. Requesting human approval due to unclear photo evidence."

def test_damage_claimed_with_photo_escalated_fraud_review(store):
  ticket = store.get_ticket("TCK-901")
  ticket.message = "The box came soking wet, and half of the tape roll was rendered unusable."
  ticket.has_photo_attachment = True
  customer = store.get_customer(ticket.customer_id)
  customer.prior_refunds_30d = 3
  decision = policy.evaluate_request(ticket, claim_damage=True)
  assert decision.action == "ESCALATED"
  assert decision.queue == "FRAUD_REVIEW"
  assert decision.reason == "High frequency of refunds in the last 30 days, requesting human approval."

def test_damage_claimed_with_photo_denied_purchase_too_old(store):
  ticket = store.get_ticket("TCK-901")
  ticket.message = "The box came soking wet, and half of the tape roll was rendered unusable."
  ticket.has_photo_attachment = True
  order = store.get_order(ticket.order_id)
  order.delivery_date = store.reference_date - timedelta(days=15)
  decision = policy.evaluate_request(ticket, claim_damage=True)
  assert decision.action == "DENIED"
  assert decision.queue is None
  assert decision.reason == "Request denied due to exceeding the 14-day limit for refunds."

def test_damage_claimed_with_photo_denied_already_refunded(store):
  ticket = store.get_ticket("TCK-901")
  ticket.message = "The box came soking wet, and half of the tape roll was rendered unusable."
  ticket.has_photo_attachment = True
  order = store.get_order(ticket.order_id)
  order.status = "REFUNDED"
  decision = policy.evaluate_request(ticket, claim_damage=True)
  assert decision.action == "DENIED"
  assert decision.queue is None
  assert decision.reason == "Request has already been refunded."

def test_damage_claimed_with_photo_denied_status_in_transit(store):
  ticket = store.get_ticket("TCK-901")
  ticket.message = "The box came soking wet, and half of the tape roll was rendered unusable."
  ticket.has_photo_attachment = True
  order = store.get_order(ticket.order_id)
  order.status = "IN_TRANSIT"
  order.delivery_date = None
  decision = policy.evaluate_request(ticket, claim_damage=True)
  assert decision.action == "DENIED"
  assert decision.queue is None
  assert decision.reason == "Request is for an order that has not been delivered yet."

def test_unknown_order_request_more_info(store):
  ticket = store.get_ticket("TCK-901")
  ticket.order_id = "ORD-0000"
  decision = policy.evaluate_request(ticket, claim_damage=False)
  assert decision.action == "ESCALATED"
  assert decision.queue == "PENDING_HUMAN_APPROVAL"
  assert decision.reason == "Order ID does not exist."

def test_unknown_customer_request_more_info(store):
  ticket = store.get_ticket("TCK-901")
  ticket.customer_id = "CUST-000"
  decision = policy.evaluate_request(ticket, claim_damage=False)
  assert decision.action == "ESCALATED"
  assert decision.queue == "PENDING_HUMAN_APPROVAL"
  assert decision.reason == "Customer ID does not exist."

def test_order_belongs_to_another_customer_request_more_info(store):
  order = store.get_order("ORD-9001")
  ticket = store.get_ticket("TCK-901")
  order.customer_id = "CUST-101"
  decision = policy.evaluate_request(ticket, claim_damage=False)
  assert decision.action == "ESCALATED"
  assert decision.queue == "PENDING_HUMAN_APPROVAL"
  assert decision.reason == "Customer ID does not match the order's customer ID. Requesting human approval."

def test_evaluate_request_all_tickets(store):
  """Every real ticket gets the expected action and queue."""
  damage_claims = ["TCK-002", "TCK-003", "TCK-007", "TCK-009"]
  expected = {
    "TCK-001": ("AUTO_REFUNDED", None),
    "TCK-002": ("ESCALATED", "PENDING_HUMAN_APPROVAL"),
    "TCK-003": ("REQUEST_MORE_INFO", None),
    "TCK-004": ("ESCALATED", "FRAUD_REVIEW"),
    "TCK-005": ("DENIED", None),
    "TCK-006": ("ESCALATED", "PENDING_HUMAN_APPROVAL"),
    "TCK-007": ("ESCALATED", "FRAUD_REVIEW"),
    "TCK-008": ("DENIED", None),
    "TCK-009": ("REQUEST_MORE_INFO", None),
    "TCK-010": ("ESCALATED", "FRAUD_REVIEW")
  }

  for ticket_id, outcome in expected.items():
    decision = policy.evaluate_request(store.get_ticket(ticket_id), claim_damage=ticket_id in damage_claims)
    assert (decision.action, decision.queue) == outcome, ticket_id
