class LLMProvider:
  def generate(self, query, context, system_prompt: str | None = None, messages: list[dict] | None = None):
    raise NotImplementedError
