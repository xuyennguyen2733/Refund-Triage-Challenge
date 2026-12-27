import json

with open("data/database.json", "r", encoding="utf-8") as file:
  store = json.load(file)

for name in ("customers", "orders"):
    records = store[name]
    print(f"{name}: {len(records)}")
    print(f"  {', '.join(f'\"{record}\"' for record in records)}")

print(f"incoming_tickets: {len(store['incoming_tickets'])}")
print(f"  {', '.join(f'\"{record['ticket_id']}\"' for record in store['incoming_tickets'])}")