import json
import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types
from concurrent.futures import ThreadPoolExecutor

from mock_llm import MockClient
from agent import run_agent, claims_damage
from models import DecisionOutput
from policy import store, evaluate_request

OUTPUT_DIR = Path("output")
HTTP_OPTIONS = types.HttpOptions(
  timeout=60_000,  # milliseconds
  retry_options=types.HttpRetryOptions(attempts=5, initial_delay=20, max_delay=60, http_status_codes=[429, 500, 502, 503, 504])
)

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

def process_ticket(ticket):
  client = MockClient() if os.getenv("MOCK_LLM") == "true" else genai.Client(http_options=HTTP_OPTIONS)
  ruling = evaluate_request(ticket, claims_damage(client, ticket.message))
  messages = run_agent(client, ticket, ruling)
  return build_trace(ticket, ruling, messages)

def process_all_tickets(tickets) -> list[dict]:
  """
  Process tickets in parallel and save their traces to output/decision_output_<timestamp>.json.

  Parameters:
    tickets (dict[str, Ticket]): The tickets to process, by ticket ID.

  Returns:
    list[dict]: One trace per ticket, in order. A failed ticket has only its ticket_id and error.
  """
  traces = []
  with ThreadPoolExecutor(max_workers=3) as pool:
    futures = {id: pool.submit(process_ticket, ticket) for id, ticket in tickets.items()}

    for id, future in futures.items():
      try:
        traces.append(future.result())
      except Exception as error:
        traces.append({"ticket_id": id, "error": str(error)})

  OUTPUT_DIR.mkdir(exist_ok=True)
  path = OUTPUT_DIR / f"decision_output_{datetime.now():%Y-%m-%d_%H-%M-%S}.json"
  path.write_text(json.dumps(traces, indent=2), encoding="utf-8")
  return traces

if __name__ == "__main__":
  load_dotenv()
  for trace in process_all_tickets(store.tickets):
    print(json.dumps(trace, indent=2))
