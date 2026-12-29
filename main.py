import json
import os
from dotenv import load_dotenv
from google import genai
from mock_llm import MockClient

from agent import run_agent, claims_damage
from models import DecisionOutput
from policy import store, evaluate_request

def build_trace(ticket, ruling, messages) -> dict:
  """
  Build the execution trace of one ticket from what the agent actually did.

  Parameters:
    ticket (Ticket): The ticket that was handled.
    ruling (NextStep): The policy's decision, used when no action tool was needed.
    messages (list[dict]): Every step of the agent run, including tool results.

  Returns:
    dict: The ticket ID, message, tool calls and final decision. Raises RuntimeError if a required action was not carried out.
  """
  decision = {"action": ruling.action, "reason": ruling.reason}
  tool_calls = []
  action_done = False
  customer_response = ""

  for message in messages:
    if message["type"] == "function_call":
      tool_calls.append({"name": message["name"], "arguments": message["arguments"]})

    elif message["type"] == "function_result":
      result = json.loads(message["result"][0]["text"])
      if "error" in result:
        continue
      if message["name"] == "execute_refund":
        decision = {"action": "AUTO_REFUNDED", "refund_executed": True, "reason": result["reason"]}
        action_done = True
      elif message["name"] == "create_escalation_ticket":
        decision = {"action": "ESCALATED", "queue": result["queue"], "reason": result["reason"]}
        action_done = True

    elif message["type"] == "model_output":
      customer_response = "".join(part.get("text", "") for part in message["content"])

  if ruling.action in ("AUTO_REFUNDED", "ESCALATED") and not action_done:
    raise RuntimeError(f"{ticket.ticket_id}: the ruling was {ruling.action}, but the agent did not carry it out.")

  return {
    "ticket_id": ticket.ticket_id,
    "message": ticket.message,
    "tool_calls": tool_calls,
    "decision": DecisionOutput(
      ticket_id=ticket.ticket_id,
      order_id=ticket.order_id,
      customer_response=customer_response,
      **decision
    ).model_dump()
  }

if __name__ == "__main__":
  load_dotenv()
  client = MockClient() if os.getenv("MOCK_LLM") == "true" else genai.Client()

  for ticket in store.tickets.values():
    ruling = evaluate_request(ticket, claims_damage(client, ticket.message))
    messages = run_agent(client, ticket, ruling)
    print(json.dumps(build_trace(ticket, ruling, messages), indent=2))
