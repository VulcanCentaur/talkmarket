from .local_stub import LocalStubProvider
from .openai_compat import OpenAICompatProvider
from .ollama import OllamaProvider

PROVIDERS = {
  "local_stub": LocalStubProvider,
  "openai_compat": OpenAICompatProvider,
  "ollama": OllamaProvider
}

def get_provider(name):
  provider_cls = PROVIDERS.get(name)
  if not provider_cls:
    raise ValueError(f"Unknown provider: {name}")
  return provider_cls()
