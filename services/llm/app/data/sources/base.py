class DataSource:
  def direct_answer(self, query):
    return None

  def get_context(self, query):
    raise NotImplementedError

  def get_series(self, symbol: str, n_days: int = 200, end_offset: int = 0) -> list:
    """Return the last n_days closing prices for symbol, oldest first."""
    return []
