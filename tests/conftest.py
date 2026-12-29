import pytest

def pytest_configure(config):
  """Take a ticket ID out of the command-line arguments, since pytest would read it as a file path."""
  ticket_ids = [arg for arg in config.args if arg.startswith("TCK-")]
  if len(ticket_ids) > 1:
    raise pytest.UsageError("Pass only one ticket ID.")

  config.ticket_id = ticket_ids[0] if ticket_ids else "TCK-001"
  config.args = [arg for arg in config.args if arg not in ticket_ids] or config.getini("testpaths")
