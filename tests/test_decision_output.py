import json
import pytest
from main import OUTPUT_DIR, build_trace
from models import NextStep
from store import Store

TICKET = Store().get_ticket("TCK-001")
REPLY = {"type": "model_output", "content": [{"type": "text", "text": "Hello!"}]}
REFUND = {"order_id": "ORD-5001", "amount": 45.0, "reason": "tool reason"}
ESCALATION = {"order_id": "ORD-5001", "queue": "FRAUD_REVIEW", "reason": "tool reason"}

AGENT_WRITTEN = {"reason", "customer_response"}

with open("tests/expected_traces.json", encoding="utf-8") as file:
  EXPECTED_TRACES = json.load(file)

def assert_trace_matches(trace, expected):
  """Compare one trace with the expected one, except for the text the agent writes."""
  assert "error" not in trace
  assert set(trace) == set(expected)
  assert trace["ticket_id"] == expected["ticket_id"]
  assert trace["message"] == expected["message"]

  decision = trace["decision"]
  assert {field: value for field, value in decision.items() if field not in AGENT_WRITTEN} == expected["decision"]
  for field in AGENT_WRITTEN:
    assert isinstance(decision[field], str) and decision[field]

  calls = [{"name": call["name"], "arguments": {name: value for name, value in call["arguments"].items() if name != "reason"}} for call in trace["tool_calls"]]
  for call in expected["tool_calls"]:
    assert call in calls

@pytest.fixture(scope="module")
def latest_output():
  paths = sorted(OUTPUT_DIR.glob("decision_output_*.json"))
  if not paths:
    pytest.fail("No decision output yet. Run main.py or tests/test_agent_live.py (with -m live) once to create it.", pytrace=False)
  return json.loads(paths[-1].read_text(encoding="utf-8"))

def test_latest_output_has_every_ticket(latest_output):
  """The latest output has exactly one trace per ticket, in order."""
  assert [trace["ticket_id"] for trace in latest_output] == [trace["ticket_id"] for trace in EXPECTED_TRACES]

@pytest.mark.parametrize("expected", EXPECTED_TRACES, ids=lambda trace: trace["ticket_id"])
def test_latest_output_matches_expected(latest_output, expected):
  """Each ticket in the latest output has the expected shape and values."""
  trace = next((trace for trace in latest_output if trace["ticket_id"] == expected["ticket_id"]), None)

  assert trace, "This ticket is missing from the output."
  assert_trace_matches(trace, expected)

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
