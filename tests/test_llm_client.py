import pytest

from rag_concursos.config import Settings
from rag_concursos.llm.client import BASE_URLS, FallbackClient, LLMError, LLMUnavailable, build_llm


def test_fallback_usa_segundo(fake_llm_cls):
    a = fake_llm_cls(LLMError("gemini: 429"), nome="gemini")
    b = fake_llm_cls(["ok"], nome="groq")
    c = FallbackClient([a, b])
    assert c.complete("s", "u") == "ok" and c.nome == "groq"


def test_fallback_todos_falham(fake_llm_cls):
    c = FallbackClient([fake_llm_cls(LLMError("gemini: 429"), nome="gemini"),
                        fake_llm_cls(LLMError("groq: 401"), nome="groq")])
    with pytest.raises(LLMUnavailable, match="gemini: 429.*groq: 401"):
        c.complete("s", "u")


def test_build_llm_sem_config():
    with pytest.raises(LLMUnavailable, match="GEMINI_API_KEY"):
        build_llm(Settings(_env_file=None))


def test_build_llm_so_provedor_completo():
    s = Settings(_env_file=None, groq_api_key="k", groq_model="m", gemini_api_key="k")  # gemini sem modelo
    llm = build_llm(s)
    assert [c.nome for c in llm.clients] == ["groq"]
    assert llm.clients[0].base_url == BASE_URLS["groq"]


def test_openai_compat_converte_erro(monkeypatch):
    import openai

    from rag_concursos.llm.client import OpenAICompatClient

    c = OpenAICompatClient("groq", "http://127.0.0.1:9", "k", "m", timeout=1)
    monkeypatch.setattr(c._client, "max_retries", 0)
    with pytest.raises(LLMError, match="^groq: "):
        c.complete("s", "u")
