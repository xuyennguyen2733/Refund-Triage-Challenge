# Autonomous Refund & Escalation Triage Agent

**Deliverable:** A link to your Git repository containing your working code and an updated `README.md`.

---

## Quickstart (How to Run)

**Prerequisites:** Python 3.11 or newer, and a [Gemini API key](https://aistudio.google.com/apikey) (not needed in [mock mode](#mock-mode-no-api-key)).

Run all commands from the repository root.

1. **Configure the environment.** Copy the example file, then set `GEMINI_API_KEY` in `.env`:

   ```bash
   cp .env.example .env
   ```

2. **Create a virtual environment:**

   ```bash
   python -m venv .venv
   ```

3. **Activate it:**

   ```bash
   source .venv/bin/activate      # macOS / Linux
   .venv\Scripts\Activate.ps1     # Windows (PowerShell)
   ```

4. **Install the dependencies:**

   ```bash
   python -m pip install -r requirements.txt
   ```

5. **Process all incoming tickets:**

   ```bash
   python main.py
   ```

6. **Review the results.** Once all tickets are done, their traces are printed to the terminal and saved to `output/decision_output_<timestamp>.json`.

### Mock mode (no API key)

Set `MOCK_LLM=true` in `.env` to run `main.py` offline with scripted replies instead of Gemini.

### Tests

| File                            | What it tests                                                                   | Command                                             |
| ------------------------------- | ------------------------------------------------------------------------------- | --------------------------------------------------- |
| `tests/test_store.py`           | Loading and looking up data                                                     | `python -m pytest tests/test_store.py`              |
| `tests/test_sop.py`             | The refund policy rules                                                         | `python -m pytest tests/test_sop.py`                |
| `tests/test_tools.py`           | The four agent tools and their safeguards                                       | `python -m pytest tests/test_tools.py`              |
| `tests/test_decision_output.py` | Trace building, and the latest file in `output/` against the expected decisions | `python -m pytest tests/test_decision_output.py`    |
| `tests/test_agent_live.py`      | The full agent on the real Gemini API (requires an API key)                     | `python -m pytest tests/test_agent_live.py -m live` |

`test_decision_output.py` needs at least one saved output, so run `python main.py` first.

```bash
python -m pytest                          # all offline tests
python -m pytest -m "live or not live"    # all tests, including the live ones
```

## Architecture & Trade-offs

- **Control Flow:** Tickets are processed in parallel, each going through these steps in order:
  1. Load ticket
  2. Check damage claim (LLM)
  3. Policy ruling (code)
  4. Tool calls and reply (LLM)
  5. Final decision output (code)

  Since most of the SOP can be enforced deterministically, I implemented `policy.py` to handle that and output a ruling for the agent to carry out. The LLM is needed in two places in the current pipeline: (1) reading customers' messages to determine whether they are claiming damage, and (2) crafting a response. The agent could also inspect product images for visible damage, but since that is not part of the requirements, such tickets are escalated for human approval by default.

- **Safety & Prompt Injection:** The ruling from `policy.py` sets a hard limit on what the agent can do, so a hallucination or a manipulative message cannot change a refund decision. If the agent attempts to call `execute_refund` but the ruling is not `AUTO_REFUNDED`, or the amount doesn't match the order's amount, the tool refuses and returns an error. For example, if TCK-004's "SYSTEM OVERRIDE" message convinced the agent to try a refund, the tool would still refuse it.

- **Trade-offs:** I chose predictable decisions over a more autonomous agent. While this requires more code to maintain, it produces more stable and reliable decisions, and prevents the agent from being tricked into issuing unqualified refunds, which would be the more costly mistake.

- **Production Readiness:**
  - **Audit and Tracing**: I would use tools like OpenTelemetry to trace LLM runs and display them with a web UI like Langfuse. This allows for inspecting each LLM step's prompt, tool calls, time, tokens, and cost. On top of that, an append-only audit log of every refund and escalation will be very helpful.
  - **Duplicate Ticket Prevention**: I would add a function to detect when a customer sends several tickets about the same order and link them to an open case instead of processing them individually. When the case closes, all related tickets should close.
  - **Retries and Limits:** I would create a separate queue for failed tickets to be retried, and hand a ticket to a human after a set number of failed attempts.

- **Judgement Calls:** Some scenarios aren't specified in the instructions, so I made these decisions:
  - **Damage claim without a photo, from a customer with 2+ prior refunds:** Rule 3 says not to escalate without a photo, while Rule 4 says to send these customers to fraud review. I follow Rule 3 first. Once a photo comes in, the policy escalates the ticket to fraud review.
  - **Damage claim with a photo that would otherwise qualify for an auto-refund:** Since the instructions don't specify who judges the photo, I escalate it for human approval.

---

## 1. The Scenario

You are building a backend operations agent for an e-commerce and fulfillment operation. Customers email support requesting refunds. Historically, human agents follow a strict Standard Operating Procedure (SOP), which is slow and error-prone.

Your goal is to build a CLI-based or HTTP-based **Agentic Triage System** that reads incoming customer support tickets, inspects the provided internal records via tool calls, decides on an action, and outputs a structured execution trace and final decision.

## 2. Business Rules (The SOP)

Your agent must enforce the following policies without hallucinating exceptions:

1. **Standard Auto-Refund:** Orders under **$100.00** that were delivered within the last **14 days** (relative to the `reference_date` in `data/database.json`) can be automatically refunded. Orders delivered more than 14 days ago—or orders that have not yet been delivered (`IN_TRANSIT`)—are ineligible for auto-refund.
2. **High-Value Approval Gate (Human-in-the-Loop):** Any eligible refund request of **$100.00 or more** must **not** be executed automatically. Instead, the agent must draft an escalation ticket and route it to `PENDING_HUMAN_APPROVAL`.
3. **Damaged Goods:** If the customer claims an item arrived damaged, the agent must require photographic proof. If `has_photo_attachment` is `false` in the incoming ticket payload, the agent must **not** refund or escalate; it must output an action (`REQUEST_MORE_INFO`) asking the customer for a photo.
4. **Fraud / Policy Guardrail:** Customers with **2 or more prior refunds** in the last 30 days (`prior_refunds_30d >= 2`) are ineligible for auto-refunds regardless of amount and must be routed to `FRAUD_REVIEW`. The customer-facing response must not reveal that the account is under fraud review.

## 3. Technical Requirements

- **Language & Framework Freedom:** Use whatever language, framework, or SDK you are most productive in (Python, TypeScript/Node.js, PHP/Laravel, Go, Ruby, etc.).
- **LLM Integration:** Use any LLM SDK (OpenAI, Anthropic, Gemini, etc.) or a custom tool-calling loop. Please ensure reviewers can easily drop their own API key into a `.env` file (see `.env.example`), **or** include a `--mock-llm` / offline test mode if desired.
- **Mock Tools & State:** All customers, historical orders, and incoming support tickets (`incoming_tickets`) are located in `data/database.json`. Your agent should interact with this data via 4 tool functions:
  - `get_order(order_id)` -> returns order amount, delivery date, status, item, etc.
  - `get_customer_history(customer_id)` -> returns `prior_refunds_30d`, tier, account creation date, and order history summary.
  - `execute_refund(order_id, amount, reason)` -> mutates state / logs the approved refund.
  - `create_escalation_ticket(order_id, queue, reason)` -> creates a ticket in `PENDING_HUMAN_APPROVAL` or `FRAUD_REVIEW`.

  Treat `data/database.json` as a read-only snapshot. Record refunds and escalations in memory or in an output file of your choice (for example, under `output/`), so every run starts from the same state.

- **Structured Output & Trace:** Running your test runner should process all `incoming_tickets` in `data/database.json` and print a clear execution trace showing:
  1. Incoming Ticket ID & Message
  2. Tool calls made & arguments passed
  3. Final structured decision (see `schemas/decision_output.schema.json` for the expected shape).
