from models import Action, NextStep, Ticket, DecisionOutput
from store import Store

cutoff_days = 14
cutoff_amount = 100.0

store = Store()

def evaluate_request(ticket: Ticket, claim_damage: bool) -> NextStep:
  """
  Evaluate whether a refund request should be approved or not.
  """

  order = store.get_order(ticket.order_id)
  if not order:
    return NextStep(
      action="ESCALATED",
      queue="PENDING_HUMAN_APPROVAL",
      reason="Order ID does not exist."
    )
  
  customer = store.get_customer(ticket.customer_id)
  if not customer:
    return NextStep(
      action="ESCALATED",
      queue="PENDING_HUMAN_APPROVAL",
      reason="Customer ID does not exist."
    )
  
  if order.customer_id != customer.customer_id:
    return NextStep(
      action="ESCALATED",
      queue="PENDING_HUMAN_APPROVAL",
      reason="Customer ID does not match the order's customer ID. Requesting human approval."
    )
  
  if claim_damage:
    if not ticket.has_photo_attachment:
      return NextStep(
        action="REQUEST_MORE_INFO",
        reason="No photo evidence of damage. Requesting more information."
      )
    
  if customer.prior_refunds_30d >= 2:
    return NextStep(
      action="ESCALATED",
      queue="FRAUD_REVIEW",
      reason="High frequency of refunds in the last 30 days, requesting human approval."
    )
  
  if order.status == "IN_TRANSIT":
    return NextStep(
      action="DENIED",
      reason="Request is for an order that has not been delivered yet."
    )

  if order.status == "REFUNDED":
    return NextStep(
      action="DENIED",
      reason="Request has already been refunded."
    )
  
  days_old = (store.reference_date - order.delivery_date).days

  if days_old <= cutoff_days:
    if order.amount < cutoff_amount:
      if not claim_damage:
        return NextStep(
          action="AUTO_REFUNDED",
          reason="Request is within 14 days and under $100."
        )
      else:
        return NextStep(
            action="ESCALATED",
            queue="PENDING_HUMAN_APPROVAL",
            reason="Photo evidence of damage provided. Requesting human approval."
          )
    else:
      return NextStep(
        action="ESCALATED",
        queue = "PENDING_HUMAN_APPROVAL",
        reason="High amount purchase, requesting human approval."
      )
  else:
    return NextStep(
      action="DENIED",
      reason="Request denied due to exceeding the 14-day limit for refunds."
    )
