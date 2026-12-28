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
  customer = store.get_customer(ticket.customer_id)
  if not claim_damage:
    if customer.prior_refunds_30d >= 2:
      return NextStep(
        action="ESCALATED",
        queue="FRAUD_REVIEW",
        reason="Customer has requested 2 or more refunds in the last 30 days."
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
        return NextStep(
          action="AUTO_REFUNDED",
          reason="Request is within 14 days and under $100."
        )
      else:
        return NextStep(
          action="ESCALATED",
          queue = "PENDING_HUMAN_APPROVAL",
          reason=f"High amount purchase, requesting human approval."
        )
    else:
      return NextStep(
        action="DENIED",
        reason=f"Request is for an order that exceeds the 14-day limit."
      )
  else:
    if not ticket.has_photo_attachment:
      return NextStep(
        action="ESCALATED",
        queue="PENDING_HUMAN_APPROVAL",
        reason="Request has photo evidence of damage."
      )

    return NextStep(
      action="REQUEST_MORE_INFO",
      queue="PENDING_HUMAN_APPROVAL",
      reason="Request is for a damaged item."
    )
