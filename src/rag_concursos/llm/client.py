"""Cliente de LLM para APIs compatíveis com OpenAI (Gemini, Groq), com fallback entre provedores."""

from typing import Protocol

import openai

from rag_concursos.config import Settings

BASE_URLS: dict[str, str] = {
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "groq": "https://api.groq.com/openai/v1",
}


# Modelo usado quando o visitante não informa um (Gemini: só se GEMINI_MODEL estiver definido).
MODELOS_PADRAO: dict[str, str | None] = {"groq": "openai/gpt-oss-120b", "gemini": None}


class LLMError(Exception):
    """Falha de um provedor (cota, rede, chave inválida...)."""


class LLMUnavailable(LLMError):
    """Nenhum provedor configurado ou todos falharam."""


class LLMClient(Protocol):
    nome: str

    def complete(self, system: str, user: str) -> str: ...


class OpenAICompatClient:
    def __init__(self, nome: str, base_url: str, api_key: str, model: str, timeout: float = 60):
        self.nome = nome
        self.base_url = base_url
        self.model = model
        self._client = openai.OpenAI(base_url=base_url, api_key=api_key, timeout=timeout)

    def complete(self, system: str, user: str) -> str:
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                temperature=0.2,
            )
        except openai.APIError as e:
            raise LLMError(f"{self.nome}: {type(e).__name__}: {e}") from e
        if not getattr(resp, "choices", None):
            raise LLMError(f"{self.nome}: resposta vazia (possível bloqueio de conteúdo)")
        return resp.choices[0].message.content or ""


class FallbackClient:
    def __init__(self, clients: list[LLMClient]):
        if not clients:
            raise LLMUnavailable("Nenhum provedor de LLM configurado.")
        self.clients = clients
        self.nome = clients[0].nome

    def complete(self, system: str, user: str) -> str:
        erros: list[str] = []
        for client in self.clients:
            try:
                texto = client.complete(system, user)
            except LLMError as e:
                erros.append(str(e))
                continue
            self.nome = client.nome
            return texto
        raise LLMUnavailable("Nenhum provedor de LLM respondeu: " + "; ".join(erros))


def build_llm(settings: Settings) -> FallbackClient:
    clients: list[LLMClient] = []
    for nome in settings.llm_providers:
        key = getattr(settings, f"{nome}_api_key", None)
        model = getattr(settings, f"{nome}_model", None)
        if nome in BASE_URLS and key and model:
            clients.append(OpenAICompatClient(nome, BASE_URLS[nome], key, model))
    if not clients:
        raise LLMUnavailable(
            "Nenhum provedor de LLM configurado. Defina GEMINI_API_KEY e GEMINI_MODEL "
            "(ou GROQ_API_KEY e GROQ_MODEL) no arquivo .env."
        )
    return FallbackClient(clients)


def cliente_por_chave(provedor: str, chave: str, modelo: str) -> LLMClient:
    """Cliente com a chave de um visitante, usado só na requisição dele (nada fica guardado)."""
    return OpenAICompatClient(provedor, BASE_URLS[provedor], chave, modelo)
