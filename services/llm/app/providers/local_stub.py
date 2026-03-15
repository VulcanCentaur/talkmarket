from .base import LLMProvider

class LocalStubProvider(LLMProvider):
  def generate(self, query, context, system_prompt: str | None = None, messages: list[dict] | None = None):
    lines = [
      "This is a stub answer.",
      "Replace with a real LLM provider.",
      f"Query: {query}",
      f"System prompt: {system_prompt or 'none'}",
      f"Context:\n{context}",
    ]
    if messages:
      lines.append("Messages:")
      for msg in messages:
        role = msg.get("role")
        content = msg.get("content")
        lines.append(f"- {role}: {content}")
    return "\n".join(lines)
