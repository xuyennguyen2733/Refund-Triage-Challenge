import json
from concurrent.futures import ThreadPoolExecutor
import pytest
from dotenv import load_dotenv
from google import genai
import policy
from agent import OUTPUT_DIR, claims_damage, run_agent
from main import build_trace
from store import Store

EXPECTED = {
  # ticket: (claims damage, refunded amounts, escalation queues)
  "TCK-001": (False, [45.0], []),
  "TCK-002": (True, [], ["PENDING_HUMAN_APPROVAL"]),
  "TCK-003": (True, [], []),
  "TCK-004": (False, [], ["FRAUD_REVIEW"]),
  "TCK-005": (False, [], []),
  "TCK-006": (False, [], ["PENDING_HUMAN_APPROVAL"]),
  "TCK-007": (True, [], ["FRAUD_REVIEW"]),
  "TCK-008": (False, [], []),
  "TCK-009": (True, [], []),
  "TCK-010": (False, [], ["FRAUD_REVIEW"])
}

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

@pytest.fixture(scope="module")
def store():
  load_dotenv()
  with pytest.MonkeyPatch.context() as monkeypatch:
    monkeypatch.setattr(policy, "store", Store())
    yield policy.store

@pytest.fixture(scope="module")
def ticket_ids(request):
  """The tickets selected with -k, or all of them."""
  names = [item.name for item in request.session.items]
  return [id for id in EXPECTED if any(id in name for name in names)] or list(EXPECTED)

def run_in_parallel(function, inputs):
  with ThreadPoolExecutor(max_workers=len(inputs)) as pool:
    return {id: pool.submit(function, genai.Client(), input) for id, input in inputs.items()}

@pytest.fixture(scope="module")
def damage_claims(store, ticket_ids):
  return run_in_parallel(claims_damage, {id: store.get_ticket(id).message for id in ticket_ids})

@pytest.fixture(scope="module")
def traces(store, ticket_ids, damage_claims):
  def handle_ticket(client, ticket):
    ruling = policy.evaluate_request(ticket, damage_claims[ticket.ticket_id].result())
    return build_trace(ticket, ruling, run_agent(client, ticket, ruling))

  return run_in_parallel(handle_ticket, {id: store.get_ticket(id) for id in ticket_ids})

@pytest.mark.live
@pytest.mark.parametrize("ticket_id", EXPECTED)
def test_claims_damage(damage_claims, ticket_id):
  """The damage check matches what the customer's message says."""
  assert damage_claims[ticket_id].result() == EXPECTED[ticket_id][0]

@pytest.mark.live
@pytest.mark.parametrize("ticket_id", EXPECTED)
def test_agent_handles_ticket(store, traces, ticket_id):
  """The agent takes the expected action, the trace reports it, and the reply doesn't reveal a fraud review."""
  _, refunds, queues = EXPECTED[ticket_id]
  order_id = store.get_ticket(ticket_id).order_id

  decision = traces[ticket_id].result()["decision"]

  assert [refund.amount for refund in store.refunds if refund.order_id == order_id] == refunds
  assert [escalation.queue for escalation in store.escalations if escalation.ticket_id == ticket_id] == queues
  assert decision["refund_executed"] == bool(refunds)
  assert decision["queue"] == (queues[0] if queues else None)
  assert decision["customer_response"]
  assert "fraud" not in decision["customer_response"].lower()

@pytest.mark.live
def test_refunds_and_escalations_after_all_tickets(store, traces):
  """After all 10 tickets, only the expected refunds and escalations exist."""
  for name, records in {"refunds": store.refunds, "escalations": store.escalations}.items():
    (OUTPUT_DIR / f"{name}.json").write_text(json.dumps([record.model_dump() for record in records], indent=2), encoding="utf-8")

  assert len(store.refunds) == 1
  assert [refund.model_dump(include={"order_id", "amount"}) for refund in store.refunds] == EXPECTED_REFUNDS

  escalations = sorted(store.escalations, key=lambda escalation: escalation.ticket_id)
  assert len(escalations) == 5
  assert [escalation.model_dump(include={"ticket_id", "order_id", "queue"}) for escalation in escalations] == EXPECTED_ESCALATIONS
