import json
from datetime import date
from models import Customer, Escalation, Order, Refund, Ticket

class Store:
  def __init__(self, database_path="data/database.json"):
    with open(database_path, "r", encoding="utf-8") as file:
      data = json.load(file)
    self.reference_date = date.fromisoformat(data["reference_date"])
    self.customers = {id: Customer(**record) for id, record in data["customers"].items()}
    self.orders = {id: Order(**record) for id, record in data["orders"].items()}
    self.tickets = {record["ticket_id"]: Ticket(**record) for record in data["incoming_tickets"]}

    self.refunds: list[Refund] = []
    self.escalations: list[Escalation] = []

  def get_customer(self, id) -> Customer | None:
    return self.customers.get(id)

  def get_order(self, id) -> Order | None:
    return self.orders.get(id)

  def get_ticket(self, id) -> Ticket | None:
    return self.tickets.get(id)