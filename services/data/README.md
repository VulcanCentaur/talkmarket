# Data ingestion

Goal: OHLCV data for Indian equities (NSE/BSE). Start with daily EOD data.

Options:
- NSE bhavcopy (EOD) CSV archives (daily).
- Paid NSE data products or a licensed vendor.
- Broker APIs (e.g., Zerodha Kite) for historical candles.

Notes:
- Data usage policies may restrict redistribution.
- Prefer official sources for production.

Place local CSV or Parquet files under `./data` and update `DATA_DIR`.

## Bhavcopy sync (batch historical)
Use `bhav-copy` to download historical bhavcopy data in safe batches.

Install:
- `pip install bhav-copy`

Configure:
- `BHAVCOPY_START=2010-01-01`
- `BHAVCOPY_END=2024-12-31`
- `BHAVCOPY_OUTPUT_DIR=./data/raw`

Run:
- `python services/data/ingest_bhavcopy.py`

Notes:
- The tool warns about IP blacklisting if you pull too much too fast. Batch by year if needed.
