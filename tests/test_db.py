from services.data import validate_sql


def test_validate_sql_allows_select():
    ok, reason = validate_sql("SELECT * FROM stocks")
    assert ok is True
    assert reason == ""


def test_validate_sql_blocks_non_select():
    ok, reason = validate_sql("DELETE FROM stocks")
    assert ok is False
    assert "Only SELECT" in reason or "forbidden" in reason


def test_validate_sql_blocks_multiple_statements():
    ok, reason = validate_sql("SELECT * FROM stocks; SELECT * FROM stocks;")
    assert ok is False
