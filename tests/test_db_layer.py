import sqlite3

from services.data import validate_sql, execute_query


def _setup_db(tmp_path, monkeypatch, rows=5):
    db_path = tmp_path / "stocks.db"
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("CREATE TABLE stocks (symbol TEXT, date TEXT, close REAL)")
    for i in range(rows):
        cur.execute(
            "INSERT INTO stocks (symbol, date, close) VALUES (?, ?, ?)",
            (f"SYM{i}", f"2022-01-{i+1:02d}", 100 + i),
        )
    conn.commit()
    conn.close()
    monkeypatch.setenv("DB_PATH", str(db_path))


def test_validate_sql_blocks_unsafe():
    ok, _ = validate_sql("SELECT * FROM stocks")
    assert ok
    ok, reason = validate_sql("DROP TABLE stocks")
    assert not ok
    assert "forbidden" in reason.lower()


def test_execute_query_adds_limit(tmp_path, monkeypatch):
    _setup_db(tmp_path, monkeypatch, rows=120)
    results, error = execute_query("SELECT * FROM stocks")
    assert error == ""
    assert len(results) == 100
