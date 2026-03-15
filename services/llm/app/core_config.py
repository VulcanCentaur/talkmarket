import os
from dotenv import load_dotenv

load_dotenv(".env")

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "local_stub")
DATA_DIR = os.getenv("DATA_DIR", "./data")
BHAVCOPY_PATH = os.getenv("BHAVCOPY_PATH", "./data/raw/bhavcopy.csv")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

if not os.getenv("OLLAMA_BASE_URL"):
  print("Warning: OLLAMA_BASE_URL not set; using default.")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")

if not os.getenv("OLLAMA_MODEL"):
  print("Warning: OLLAMA_MODEL not set; using default.")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3")
