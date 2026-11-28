"""Language model providers. Business logic depends only on `complete`.

With LLM_PROVIDER=none (default) no model is used: the assistant quotes sources directly.
The Ollama and OpenAI adapters are tested against stubbed HTTP only.
"""
import json
import urllib.request
from typing import Protocol


class LLMProvider(Protocol):
    name: str
    def complete(self, system: str, user: str) -> str: ...


def _post(url: str, body: dict, headers: dict, timeout: int = 45) -> dict:
    request = urllib.request.Request(url, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def _messages(system, user):
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


class OllamaProvider:
    name = "ollama"

    def __init__(self, url: str, model: str):
        self.url, self.model = url.rstrip("/"), model

    def complete(self, system, user):
        reply = _post(f"{self.url}/api/chat", {
            "model": self.model, "messages": _messages(system, user), "stream": False,
            "options": {"temperature": 0}}, {})
        return reply["message"]["content"]


class OpenAIProvider:
    """Sends the citizen's question to an external service. Enable only with approval."""
    name = "openai"

    def __init__(self, api_key: str, model: str, url: str = "https://api.openai.com/v1"):
        self.api_key, self.model, self.url = api_key, model, url.rstrip("/")

    def complete(self, system, user):
        reply = _post(f"{self.url}/chat/completions",
                      {"model": self.model, "messages": _messages(system, user)},
                      {"Authorization": f"Bearer {self.api_key}"})
        return reply["choices"][0]["message"]["content"]


def build_llm(config) -> LLMProvider | None:
    kind = config["LLM_PROVIDER"]
    if kind == "none":
        return None
    if kind == "ollama" and config["LLM_MODEL"]:
        return OllamaProvider(config["OLLAMA_URL"], config["LLM_MODEL"])
    if kind == "openai" and config["LLM_MODEL"] and config["OPENAI_API_KEY"]:
        return OpenAIProvider(config["OPENAI_API_KEY"], config["LLM_MODEL"])
    raise RuntimeError("LLM_PROVIDER needs LLM_MODEL (and OPENAI_API_KEY for openai)")
