import httpx

from .base import LLMProvider
from ..core_config import OPENAI_API_KEY, OPENAI_BASE_URL, OPENAI_MODEL

_DEFAULT_SYSTEM = (
  "You are a concise market data assistant. "
  "Use ONLY the provided context to answer. "
  "Do not write code or teach formulas. "
  "If the data is insufficient, say so clearly."
)

class OpenAICompatProvider(LLMProvider):
  def generate(self, query, context, system_prompt: str | None = None, messages: list[dict] | None = None):
    if not OPENAI_API_KEY and "localhost" not in OPENAI_BASE_URL:
      raise ValueError("Missing OPENAI_API_KEY for OpenAI API.")

    url = f"{OPENAI_BASE_URL}/chat/completions"

    if messages:
      payload_messages = messages
    else:
      payload_messages = [
        {"role": "system", "content": system_prompt or _DEFAULT_SYSTEM},
        {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {query}"}
      ]

    payload = {
      "model": OPENAI_MODEL,
      "messages": payload_messages,
      "temperature": 0.2
    }

    headers = {"Content-Type": "application/json"}
    if OPENAI_API_KEY:
      headers["Authorization"] = f"Bearer {OPENAI_API_KEY}"

    with httpx.Client(timeout=60) as client:
      response = client.post(url, json=payload, headers=headers)
      response.raise_for_status()
      data = response.json()

    choices = data.get("choices", [])
    if not choices:
      raise ValueError("No response choices returned by LLM.")

    message = choices[0].get("message", {})
    content = message.get("content", "").strip()
    if not content:
      raise ValueError("Empty response from LLM.")

    return content
