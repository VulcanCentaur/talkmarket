from services.llm.app import main


class DummySource:
    def get_all_symbols(self):
        return ["ABC"]

    def get_symbol_aliases(self):
        return {}

    def get_series(self, symbol: str, n_days: int = 200, end_offset: int = 0):
        return [100.0] * 10


def test_indicator_insufficient_data_message(monkeypatch):
    def fake_get_data_source(data_dir, bhavcopy_path):
        return DummySource()

    monkeypatch.setattr(main, "get_data_source", fake_get_data_source)

    response = main.query(main.QueryRequest(query="RSI 14 ABC"))
    assert response.intent == "INDICATOR"
    assert "Could not compute RSI(14) for ABC" in response.answer
    assert "got 10" in response.answer
