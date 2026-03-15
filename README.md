# TalkMarket

Voice-first stock market Q&A app with a modular LLM layer and data adapters.

## Architecture
- Web (`apps/web`): React UI with voice input (Web Speech API) and response output.
- API (`apps/api`): Express gateway. Normalizes input/output and calls LLM service.
- LLM (`services/llm`): FastAPI service. Pluggable LLM providers and data sources.
- Data (`services/data`): Ingestion scripts and notes.

## Quick start (local)
1. Install deps:
   - `npm --prefix apps/web install`
   - `npm --prefix apps/api install`
   - `python -m venv .venv && source .venv/bin/activate && pip install -r services/llm/requirements.txt`
2. Run services:
   - `npm run dev:web`
   - `npm run dev:api`
   - `uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --app-dir services/llm`
3. Open the web app. Click the mic to speak a question.

## Env vars
See `.env.example` for defaults.

## Data notes
- The LLM service expects OHLCV data in a local store (CSV or Parquet) or a live data API.
- Start with NSE bhavcopy EOD data or a paid NSE data vendor. See `services/data/README.md`.

## Modularity
- Add new input modes by implementing a UI adapter and calling the same `/api/query` endpoint.
- Add/replace LLMs by adding a provider under `services/llm/app/providers` and setting `LLM_PROVIDER`.
- Add data sources by implementing a source under `services/llm/app/data/sources`.

## Local model
Set `LLM_PROVIDER=ollama` and configure `OLLAMA_BASE_URL` and `OLLAMA_MODEL`.
