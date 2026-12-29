import json
import pytest
import agent
import policy
from main import build_trace, process_ticket
from models import NextStep
from store import Store

TICKET = Store().get_ticket("TCK-001")
REPLY = {"type": "model_output", "content": [{"type": "text", "text": "Hello!"}]}
REFUND = {"order_id": "ORD-5001", "amount": 45.0, "reason": "tool reason"}
ESCALATION = {"order_id": "ORD-5001", "queue": "FRAUD_REVIEW", "reason": "tool reason"}

EXPECTED = {
  # ticket: (action, queue, tools called)
  "TCK-001": ("AUTO_REFUNDED", None, ["get_order", "execute_refund"]),
  "TCK-002": ("ESCALATED", "PENDING_HUMAN_APPROVAL", ["create_escalation_ticket"]),
  "TCK-003": ("REQUEST_MORE_INFO", None, []),
  "TCK-004": ("ESCALATED", "FRAUD_REVIEW", ["create_escalation_ticket"]),
  "TCK-005": ("DENIED", None, []),
  "TCK-006": ("ESCALATED", "PENDING_HUMAN_APPROVAL", ["create_escalation_ticket"]),
  "TCK-007": ("ESCALATED", "FRAUD_REVIEW", ["create_escalation_ticket"]),
  "TCK-008": ("DENIED", None, []),
  "TCK-009": ("REQUEST_MORE_INFO", None, []),
  "TCK-010": ("ESCALATED", "FRAUD_REVIEW", ["create_escalation_ticket"])
}

def create_ruling(action, queue=None):
  return NextStep(action=action, queue=queue, reason="policy reason")

def tool_steps(name, arguments, result):
  return [
    {"type": "function_call", "name": name, "arguments": arguments},
    {"type": "function_result", "name": name, "result": [{"type": "text", "text": json.dumps(result)}]}
  ]

def test_build_trace_refund():
  """A successful refund is reported with the reason the tool recorded."""
  messages = [*tool_steps("execute_refund", REFUND, REFUND), REPLY]

  assert build_trace(TICKET, create_ruling("AUTO_REFUNDED"), messages) == {
    "ticket_id": "TCK-001",
    "message": TICKET.message,
    "tool_calls": [{"name": "execute_refund", "arguments": REFUND}],
    "decision": {
      "ticket_id": "TCK-001",
      "order_id": "ORD-5001",
      "action": "AUTO_REFUNDED",
      "queue": None,
      "refund_executed": True,
      "reason": "tool reason",
      "customer_response": "Hello!"
    }
  }

def test_build_trace_escalation():
  """A successful escalation is reported with the queue and reason the tool recorded."""
  messages = [*tool_steps("create_escalation_ticket", ESCALATION, ESCALATION), REPLY]

  decision = build_trace(TICKET, create_ruling("ESCALATED", "FRAUD_REVIEW"), messages)["decision"]

  assert decision["action"] == "ESCALATED"
  assert decision["queue"] == "FRAUD_REVIEW"
  assert decision["refund_executed"] is False
  assert decision["reason"] == "tool reason"

@pytest.mark.parametrize("action", ["DENIED", "REQUEST_MORE_INFO"])
def test_build_trace_no_action_needed(action):
  """Without an action tool, the decision comes from the ruling."""
  trace = build_trace(TICKET, create_ruling(action), [REPLY])

  assert trace["tool_calls"] == []
  assert trace["decision"]["action"] == action
  assert trace["decision"]["refund_executed"] is False
  assert trace["decision"]["reason"] == "policy reason"

@pytest.mark.parametrize("action", ["AUTO_REFUNDED", "ESCALATED"])
def test_build_trace_action_not_carried_out(action):
  """An agent that skips a required action raises an error."""
  with pytest.raises(RuntimeError):
    build_trace(TICKET, create_ruling(action), [REPLY])

def test_build_trace_refused_refund():
  """A refund the tool refused is not reported as done."""
  messages = [*tool_steps("execute_refund", REFUND, {"error": "Wrong amount."}), REPLY]

  with pytest.raises(RuntimeError):
    build_trace(TICKET, create_ruling("AUTO_REFUNDED"), messages)

def test_build_trace_refund_retried():
  """A refund that succeeds on the second try is reported, with both calls listed."""
  messages = [*tool_steps("execute_refund", REFUND, {"error": "Wrong amount."}), *tool_steps("execute_refund", REFUND, REFUND), REPLY]

  trace = build_trace(TICKET, create_ruling("AUTO_REFUNDED"), messages)

  assert len(trace["tool_calls"]) == 2
  assert trace["decision"]["refund_executed"] is True

@pytest.mark.parametrize("ticket_id", EXPECTED)
def test_process_ticket_with_mock_llm(monkeypatch, tmp_path, ticket_id):
  """In mock mode, each ticket ends with the expected decision in the README's shape."""
  monkeypatch.setenv("MOCK_LLM", "true")
  monkeypatch.setattr(policy, "store", Store())
  monkeypatch.setattr(agent, "OUTPUT_DIR", tmp_path)
  with open("schemas/decision_output.schema.json", encoding="utf-8") as file:
    schema = json.load(file)

  trace = process_ticket(policy.store.get_ticket(ticket_id))
  decision = trace["decision"]

  action, queue, tools_called = EXPECTED[ticket_id]
  assert set(decision) == set(schema["required"])
  assert (decision["action"], decision["queue"]) == (action, queue)
  assert decision["refund_executed"] == (action == "AUTO_REFUNDED")
  assert decision["customer_response"]
  assert [call["name"] for call in trace["tool_calls"]] == tools_called
