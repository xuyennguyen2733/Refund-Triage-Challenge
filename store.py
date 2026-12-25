import json
from models import Customer

class Store:
  def __init__(self, database_path="data/database.json"):
    with open(database_path, "r", encoding="utf-8") as file:
      self.data = json.load(file)
      self.customers = {id: Customer(**record) for id, record in self.data["customers"].items()}

  