import json
import pytest
from dotenv import load_dotenv
from google import genai
import policy
from agent import claims_damage
from main import HTTP_OPTIONS, process_all_tickets, process_ticket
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
@pytest.mark.parametrize("ticket_id", ["TCK-001", "TCK-004", "TCK-005", "TCK-006", "TCK-008", "TCK-010"])
def test_claims_damage_return_false(store, ticket_id):
  """Messages that don't mention damage are not read as damage claims."""
  assert claims_damage(genai.Client(http_options=HTTP_OPTIONS), store.get_ticket(ticket_id).message) is False

@pytest.mark.live
@pytest.mark.parametrize("ticket_id", ["TCK-002", "TCK-003", "TCK-007", "TCK-009"])
def test_claims_damage_return_true(store, ticket_id):
  """Messages that say the item arrived damaged are read as damage claims."""
  assert claims_damage(genai.Client(http_options=HTTP_OPTIONS), store.get_ticket(ticket_id).message) is True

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
def test_process_ticket(store, pytestconfig):
  """The pipeline handles the ticket passed on the command line (TCK-001 by default) as expected."""
  ticket_id = pytestconfig.ticket_id
  expected = next((trace for trace in EXPECTED_TRACES if trace["ticket_id"] == ticket_id), None)
  assert expected, f"Unknown ticket ID: {ticket_id}"

  trace = process_ticket(store.get_ticket(ticket_id))
  print(json.dumps(trace, indent=2))

  assert_trace_matches(trace, expected)
