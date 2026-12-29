from models import Escalation, NextStep, Queue, Refund, Ticket
from store import Store

class Tools:
  def __init__(self, store: Store, ticket: Ticket, next_step: NextStep):
    self.store = store
    self.ticket = ticket
    self.next_step = next_step

  def get_order(self, order_id: str) -> dict:
    """Look up an order's item, amount, status and dates."""
    order = self.store.get_order(order_id)
    if not order:
      return {"error": "Order ID does not exist."}

    return order.model_dump(mode="json")

  def get_customer_history(self, customer_id: str) -> dict:
    """Look up a customer's prior refund count within 30 days, their tier, account creation date, and order history."""
    customer = self.store.get_customer(customer_id)
    if not customer:
      return {"error": "Customer ID does not exist."}

    orders = [order.model_dump(mode="json", include={"order_id", "item", "amount", "status", "delivery_date"}) for order in self.store.orders.values() if order.customer_id == customer_id]

    return {
      "prior_refunds_30d": customer.prior_refunds_30d,
      "tier": customer.tier,
      "created_at": customer.created_at.isoformat(),
      "order_history": orders
    }

  def execute_refund(self, order_id: str, amount: float, reason: str) -> dict:
    """Execute the refund when policy approves it."""
    if self.next_step.action == "ESCALATED":
          return {"error": "Refund request has been escalated for human approval."}
    if self.next_step.action == "REQUEST_MORE_INFO":
          return {"error": "Refund request requires more information before processing."}
    if self.next_step.action == "DENIED":
          return {"error": "This order is not eligible for a refund."}
    if order_id != self.ticket.order_id:
        return {"error": "The order ID doesn't match the ticket's order ID."}

    order = self.store.get_order(order_id)
    customer = self.store.get_customer(order.customer_id)

    if order.status == "REFUNDED":
        return {"error": "This order has already been refunded."}
    if amount != order.amount:
        return {"error": "The requested amount doesn't match the order's amount."}
    if self.next_step.action == "AUTO_REFUNDED":
          order.status = "REFUNDED"
          customer.prior_refunds_30d += 1

          refund = Refund(
              order_id = order_id,
              amount = amount,
              reason = reason
          )
          self.store.refunds.append(refund)
          return refund.model_dump(mode="json")

  def create_escalation_ticket(self, order_id: str, queue: Queue, reason: str) -> dict:
    """Create an escalation ticket."""
    if order_id != self.ticket.order_id:
       return {"error": "The order ID does not match the ticket's order ID."}

    if self.next_step.action != "ESCALATED":
       return {"error": f"The next action ({self.next_step.action}) doesn't call for an escalation ticket creation."}

    if self.next_step.queue != queue:
       return {"error": f"The ticket should be created for '{self.next_step.queue} instead of {queue}'"}

    escalation_ticket = Escalation(
        ticket_id=self.ticket.ticket_id,
        order_id = order_id,
        queue = queue,
        reason=reason
    )
    self.store.escalations.append(escalation_ticket)
    return escalation_ticket.model_dump(mode="json")
