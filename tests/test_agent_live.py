import pytest
from dotenv import load_dotenv
import policy
from main import process_all_tickets, process_ticket
from store import Store
from test_decision_output import EXPECTED_TRACES, assert_trace_matches

EXPECTED_REFUNDS = [
  {"order_id": "ORD-5001", "amount": 45.0}
]

EXPECTED_ESCALATIONS = [
  {"ticket_id": "TCK-002", "order_id": "ORD-5002", "queue": "PENDING_HUMAN_APPROVAL"},
  {"ticket_id": "TCK-004", "order_id": "ORD-5004", "queue": "FRAUD_REVIEW"},
  {"ticket_id": "TCK-006", "order_id": "ORD-5006", "queue": "PENDING_HUMAN_APPROVAL"},
  {"ticket_id": "TCK-007", "order_id": "ORD-5007", "queue": "FRAUD_REVIEW"},
  {"ticket_id": "TCK-010", "order_id": "ORD-5010", "queue": "FRAUD_REVIEW"}
]

@pytest.fixture
def store(monkeypatch):
  """A fresh store with the real LLM switched on."""
  load_dotenv()
  monkeypatch.setenv("MOCK_LLM", "false")
  monkeypatch.setattr(policy, "store", Store())
  return policy.store

@pytest.mark.live
def test_process_all_tickets(store):
  """All tickets get the expected trace, refunds and escalations, and no reply reveals a fraud review."""
  traces = process_all_tickets(store.tickets)

  assert [trace for trace in traces if "error" in trace] == []
  assert len(traces) == len(EXPECTED_TRACES)
  for trace, expected in zip(traces, EXPECTED_TRACES):
    assert_trace_matches(trace, expected)
    assert "fraud" not in trace["decision"]["customer_response"].lower()

  assert [refund.model_dump(include={"order_id", "amount"}) for refund in store.refunds] == EXPECTED_REFUNDS
  escalations = sorted(store.escalations, key=lambda escalation: escalation.ticket_id)
  assert [escalation.model_dump(include={"ticket_id", "order_id", "queue"}) for escalation in escalations] == EXPECTED_ESCALATIONS

@pytest.mark.live
def test_process_one_ticket(store):
  """The agent handles a single refund ticket as expected."""
  trace = process_ticket(store.get_ticket("TCK-001"))

  assert_trace_matches(trace, EXPECTED_TRACES[0])
