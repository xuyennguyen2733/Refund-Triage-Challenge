import pytest
from store import Store
from datetime import date

@pytest.fixture
def store():
  return Store()

def test_get_all_customers(store):
  assert len(store.customers) == 10

  id_suffix = 101
  for id in store.customers:
    assert id == f"CUST-{id_suffix}"
    id_suffix += 1

