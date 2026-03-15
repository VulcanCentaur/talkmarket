import pytest

from services.llm.app.classifier import classify


class DummySource:
    def get_all_symbols(self):
        return ["RELIANCE", "INFY", "TCS"]

    def get_symbol_aliases(self):
        return {"RELIANCE INDUSTRIES": "RELIANCE"}


def test_fuzzy_symbol_matching_typo():
    result = classify("what is the rsi of relaiance", data_source=DummySource())
    assert result["intent"] == "INDICATOR"
    assert result["params"]["symbol"] == "RELIANCE"


def test_alias_symbol_matching_company_name():
    result = classify("price of reliance industries", data_source=DummySource())
    assert result["intent"] == "RETRIEVAL"
    assert result["params"]["symbol"] == "RELIANCE"


def test_indicator_time_context_not_period():
    result = classify("what was the rsi for reliance 5 days ago", data_source=DummySource())
    assert result["intent"] == "INDICATOR"
    assert result["params"]["period"] == 14
    assert result["params"]["as_of_days_ago"] == 5
