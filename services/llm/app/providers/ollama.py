import httpx

from .base import LLMProvider
from ..core_config import OLLAMA_BASE_URL, OLLAMA_MODEL

_DEFAULT_SYSTEM = (
  "You are a concise market data assistant. "
  "Use ONLY the provided context to answer. "
  "Do not write code or teach formulas. "
  "If the data is insufficient, say so clearly."
)

class OllamaProvider(LLMProvider):
  def generate(self, query, context, system_prompt: str | None = None, messages: list[dict] | None = None):
    url = f"{OLLAMA_BASE_URL}/api/chat"

    if messages:
      payload_messages = messages
    else:
      payload_messages = [
        {"role": "system", "content": system_prompt or _DEFAULT_SYSTEM},
        {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {query}"}
      ]

    payload = {
      "model": OLLAMA_MODEL,
      "messages": payload_messages,
      "stream": False
    }

    with httpx.Client(timeout=120) as client:
      response = client.post(url, json=payload)
      response.raise_for_status()
      data = response.json()

    message = data.get("message", {})
    content = message.get("content", "").strip()
    if not content:
      raise ValueError("Empty response from Ollama.")

    return content
