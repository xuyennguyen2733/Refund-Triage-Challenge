import pytest
import policy
from models import Escalation, NextStep, Refund
from store import Store
from tools import Tools

@pytest.fixture
def store():
  return Store()

def create_tools(store, action, queue=None):
  return Tools(store, store.get_ticket("TCK-001"), NextStep(action=action, queue=queue, reason=""))

def assert_refund_refused(store, result):
  assert "error" in result
  assert store.refunds == []
  assert store.get_customer("CUST-101").prior_refunds_30d == 0
  assert store.get_order("ORD-5001").status == "DELIVERED"

def test_get_order(store):
  """An existing order is returned with JSON-friendly dates."""
  tools = create_tools(store, "AUTO_REFUNDED")

  assert tools.get_order("ORD-5001") == store.get_order("ORD-5001").model_dump(mode="json")

def test_get_unknown_order(store):
  """An unknown order ID returns an error."""
  tools = create_tools(store, "AUTO_REFUNDED")

  assert "error" in tools.get_order("ORD-3001")

def test_get_customer_history(store):
  """An existing customer's refund count, tier, creation date and orders are returned."""
  tools = create_tools(store, "AUTO_REFUNDED")

  history = tools.get_customer_history("CUST-101")

  assert history["prior_refunds_30d"] == 0
  assert history["tier"] == "STANDARD"
  assert history["created_at"] == "2024-07-05"
  assert [order["order_id"] for order in history["order_history"]] == ["ORD-4810", "ORD-5001"]

def test_get_unknown_customer_history(store):
  """An unknown customer ID returns an error."""
  tools = create_tools(store, "AUTO_REFUNDED")

  assert "error" in tools.get_customer_history("CUST-100")

def test_execute_refund_approved(store):
  """An approved refund is recorded and updates the customer's refund count and the order status."""
  tools = create_tools(store, "AUTO_REFUNDED")

  result = tools.execute_refund("ORD-5001", 45.0, "Wrong model")

  assert result["order_id"] == "ORD-5001"
  assert result["amount"] == 45.0
  assert result["reason"] == "Wrong model"
  assert store.refunds == [Refund(**result)]
  assert store.get_customer("CUST-101").prior_refunds_30d == 1
  assert store.get_order("ORD-5001").status == "REFUNDED"

def test_execute_refund_refused_policy_escalated(store):
  """A refund is refused when the policy escalated the ticket, even if the agent calls execute_refund by mistake."""
  tools = create_tools(store, "ESCALATED", "PENDING_HUMAN_APPROVAL")

  assert_refund_refused(store, tools.execute_refund("ORD-5001", 45.0, "Wrong model"))

def test_execute_refund_refused_policy_denied(store):
  """A refund is refused when the policy denied the ticket, even if the agent calls execute_refund by mistake."""
  tools = create_tools(store, "DENIED")

  assert_refund_refused(store, tools.execute_refund("ORD-5001", 45.0, "Wrong model"))

def test_execute_refund_refused_policy_request_more_info(store):
  """A refund is refused when the policy needs more information, even if the agent calls execute_refund by mistake."""
  tools = create_tools(store, "REQUEST_MORE_INFO")

  assert_refund_refused(store, tools.execute_refund("ORD-5001", 45.0, "Wrong model"))

def test_execute_refund_refused_wrong_amount(store):
  """A refund is refused when the amount differs from the order amount."""
  tools = create_tools(store, "AUTO_REFUNDED")

  assert_refund_refused(store, tools.execute_refund("ORD-5001", 46.0, "Wrong model"))

def test_execute_refund_refused_different_order(store):
  """A refund is refused for an order that is not the ticket's order."""
  tools = create_tools(store, "AUTO_REFUNDED")

  assert_refund_refused(store, tools.execute_refund("ORD-4810", 28.0, "Wrong model"))

def test_execute_refund_refused_unknown_order(store):
  """A refund is refused for an order ID that does not exist."""
  tools = create_tools(store, "AUTO_REFUNDED")

  assert_refund_refused(store, tools.execute_refund("ORD-9999", 45.0, "Wrong model"))

def test_execute_refund_refused_second_time(store):
  """A second refund for the same order is refused and changes nothing."""
  tools = create_tools(store, "AUTO_REFUNDED")

  tools.execute_refund("ORD-5001", 45.0, "Wrong model")
  result = tools.execute_refund("ORD-5001", 45.0, "Wrong model")

  assert "error" in result
  assert len(store.refunds) == 1
  assert store.get_customer("CUST-101").prior_refunds_30d == 1

def test_execute_refund_counts_toward_fraud_review(store, monkeypatch):
  """A refund that brings the customer to 2 sends their next ticket to fraud review."""
  monkeypatch.setattr(policy, "store", store)
  store.get_customer("CUST-101").prior_refunds_30d = 1
  store.orders["ORD-9001"] = store.get_order("ORD-5001").model_copy(update={"order_id": "ORD-9001"})
  next_ticket = store.get_ticket("TCK-001").model_copy(update={"order_id": "ORD-9001"})

  create_tools(store, "AUTO_REFUNDED").execute_refund("ORD-5001", 45.0, "Wrong model")
  decision = policy.evaluate_request(next_ticket, claim_damage=False)

  assert decision.action == "ESCALATED"
  assert decision.queue == "FRAUD_REVIEW"

def test_create_escalation_ticket_human_approval(store):
  """An escalation to human approval is recorded."""
  tools = create_tools(store, "ESCALATED", "PENDING_HUMAN_APPROVAL")

  result = tools.create_escalation_ticket("ORD-5001", "PENDING_HUMAN_APPROVAL", "High amount")

  assert result["ticket_id"] == "TCK-001"
  assert result["order_id"] == "ORD-5001"
  assert result["queue"] == "PENDING_HUMAN_APPROVAL"
  assert result["reason"] == "High amount"
  assert store.escalations == [Escalation(**result)]

def test_create_escalation_ticket_fraud_review(store):
  """An escalation to fraud review is recorded."""
  tools = create_tools(store, "ESCALATED", "FRAUD_REVIEW")

  result = tools.create_escalation_ticket("ORD-5001", "FRAUD_REVIEW", "Frequent refunds")

  assert result["ticket_id"] == "TCK-001"
  assert result["order_id"] == "ORD-5001"
  assert result["queue"] == "FRAUD_REVIEW"
  assert result["reason"] == "Frequent refunds"
  assert store.escalations == [Escalation(**result)]

def test_create_escalation_ticket_refused_wrong_queue(store):
  """An escalation is refused when the queue differs from the policy's queue."""
  tools = create_tools(store, "ESCALATED", "FRAUD_REVIEW")

  assert "error" in tools.create_escalation_ticket("ORD-5001", "PENDING_HUMAN_APPROVAL", "High amount")
  assert store.escalations == []

def test_create_escalation_ticket_refused_policy_auto_refunded(store):
  """An escalation is refused when the policy approved an auto-refund."""
  tools = create_tools(store, "AUTO_REFUNDED")

  assert "error" in tools.create_escalation_ticket("ORD-5001", "PENDING_HUMAN_APPROVAL", "High amount")
  assert store.escalations == []

def test_create_escalation_ticket_refused_different_order(store):
  """An escalation is refused for an order that is not the ticket's order."""
  tools = create_tools(store, "ESCALATED", "PENDING_HUMAN_APPROVAL")

  assert "error" in tools.create_escalation_ticket("ORD-4810", "PENDING_HUMAN_APPROVAL", "High amount")
  assert store.escalations == []

def test_create_escalation_ticket_unknown_order(store):
  """A ticket whose order does not exist can still be escalated."""
  store.get_ticket("TCK-001").order_id = "ORD-9999"
  tools = create_tools(store, "ESCALATED", "PENDING_HUMAN_APPROVAL")

  result = tools.create_escalation_ticket("ORD-9999", "PENDING_HUMAN_APPROVAL", "Unknown order")

  assert result["order_id"] == "ORD-9999"
  assert store.escalations == [Escalation(**result)]
