from __future__ import annotations

from collections.abc import Generator
from contextlib import contextmanager
import os
from pathlib import Path
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configuração centralizada do LexRAG com validação de tipos."""

    model_config = SettingsConfigDict(
        env_file=Path(__file__).parent / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ──────────────────────────────────────────────
    # Acesso à aplicação
    # ──────────────────────────────────────────────
    app_password: str = Field(
        description="Senha interna para acessar a interface Streamlit",
        min_length=8,
    )

    # ──────────────────────────────────────────────
    # Supabase
    # ──────────────────────────────────────────────
    supabase_url: str = Field(
        description="URL do projeto Supabase (ex: https://xyz.supabase.co)",
        pattern=r"^https://[\w-]+\.supabase\.co$",
    )
    supabase_key: str = Field(
        description="Chave de serviço (service_role) ou anon do Supabase",
        min_length=0,
    )

    # ──────────────────────────────────────────────
    # Gemini (obrigatório para embeddings e multimodal)
    # ──────────────────────────────────────────────
    gemini_api_key: str = Field(
        description="Chave primária do Google Gemini",
        default="",
        min_length=0,
    )
    gemini_api_key_2: str = Field(
        default="",
        description="Chave secundária do Gemini (fallback de cota)",
    )

    # ──────────────────────────────────────────────
    # Provedores alternativos de geração (opcionais)
    # ──────────────────────────────────────────────
    groq_api_key: str = Field(default="", description="Chave Groq (modelos GPT-OSS)")
    nvidia_api_key: str = Field(default="", description="Chave NVIDIA NIM")
    openrouter_api_key: str = Field(default="", description="Chave OpenRouter")

    # ──────────────────────────────────────────────
    # DataJud / CNJ (opcional)
    # ──────────────────────────────────────────────
    datajud_api_key: str = Field(default="", description="Chave pública da API DataJud/CNJ")

    # ──────────────────────────────────────────────
    # Modelos (sobrescrevem defaults do código)
    # ──────────────────────────────────────────────
    gemini_text_model: str = Field(
        default="gemini-3.5-flash-lite",
        description="Modelo Gemini para geração de texto",
    )
    gemini_embedding_model: str = Field(
        default="gemini-embedding-001",
        description="Modelo Gemini para embeddings (768 dims)",
    )
    groq_model_json: str = Field(
        default="openai/gpt-oss-20b",
        description="Modelo Groq para respostas JSON estruturadas",
    )
    groq_model_text: str = Field(
        default="openai/gpt-oss-120b",
        description="Modelo Groq para geração de texto livre",
    )
    nvidia_model: str = Field(
        default="nvidia/llama-3.3-nemotron-super-49b-v1.5",
        description="Modelo NVIDIA NIM",
    )
    openrouter_model: str = Field(
        default="google/gemma-4-31b-it:free",
        description="Modelo OpenRouter",
    )

    # ──────────────────────────────────────────────
    # Comportamento do fallback
    # ──────────────────────────────────────────────
    provedores_ordem_padrao: tuple[str, ...] = Field(
        default=("Gemini", "OpenRouter", "NVIDIA NIM", "Groq"),
        description="Ordem de preferência dos provedores no fallback automático",
    )

    # ──────────────────────────────────────────────
    # Áreas jurídicas (constantes do domínio)
    # ──────────────────────────────────────────────
    areas_juridicas: tuple[str, ...] = Field(
        default=("Civel", "Criminal", "Familia", "Previdenciario", "Trabalhista"),
        description="Áreas válidas para classificação e filtro",
    )

    # ──────────────────────────────────────────────
    # Validadores customizados
    # ──────────────────────────────────────────────
    @field_validator("provedores_ordem_padrao", mode="before")
    @classmethod
    def _parse_provedores(cls, v: str | tuple[str, ...] | list[str]) -> tuple[str, ...]:
        """Aceita string CSV ou lista/tupla do .env."""
        if isinstance(v, str):
            return tuple(item.strip() for item in v.split(",") if item.strip())
        return tuple(v)

    @field_validator("areas_juridicas", mode="before")
    @classmethod
    def _parse_areas(cls, v: str | tuple[str, ...] | list[str]) -> tuple[str, ...]:
        if isinstance(v, str):
            return tuple(item.strip() for item in v.split(",") if item.strip())
        return tuple(v)

    # ──────────────────────────────────────────────
    # Propriedades derivadas (não vêm do .env)
    # ──────────────────────────────────────────────
    @property
    def opcoes_area_filtro(self) -> list[str]:
        """Inclui opção 'Automática' para a UI."""
        return ["Automática (IA detecta)", *self.areas_juridicas]

    @property
    def opcoes_area_acervo(self) -> list[str]:
        """Inclui opção 'Todas' para a UI do acervo."""
        return ["Todas", *self.areas_juridicas]

    def obter_chaves_gemini(self) -> list[str]:
        """Retorna chaves Gemini não-vazias na ordem configurada."""
        chaves = [self.gemini_api_key]
        if self.gemini_api_key_2:
            chaves.append(self.gemini_api_key_2)
        return [k for k in chaves if k]

    def tem_chave(self, provedor: str) -> bool:
        """Verifica se há chave configurada para o provedor."""
        mapa = {
            "Gemini": bool(self.gemini_api_key),
            "Groq": bool(self.groq_api_key),
            "NVIDIA NIM": bool(self.nvidia_api_key),
            "OpenRouter": bool(self.openrouter_api_key),
        }
        return mapa.get(provedor, False)

    def provedores_disponiveis(self) -> list[str]:
        """Retorna provedores com chave configurada, na ordem de preferência."""
        return [p for p in self.provedores_ordem_padrao if self.tem_chave(p)]


# Singleton carregado uma única vez; patches em ambiente de processo exigem reset explícito.
_settings: Settings = Settings()  # type: ignore[call-arg]  # BaseSettings lê os campos do ambiente.


def get_settings() -> Settings:
    """Retorna a instância singleton das configurações."""
    return _settings

AREAS_JURIDICAS = _settings.areas_juridicas
OPCOES_AREA_FILTRO = _settings.opcoes_area_filtro
OPCOES_AREA_ACERVO = _settings.opcoes_area_acervo
PROVEDORES_ORDEM_PADRAO = _settings.provedores_ordem_padrao

DEFAULT_GEMINI_TEXT_MODEL = _settings.gemini_text_model
DEFAULT_GEMINI_EMBEDDING_MODEL = _settings.gemini_embedding_model
DEFAULT_GROQ_MODEL_JSON = _settings.groq_model_json
DEFAULT_GROQ_MODEL_TEXT = _settings.groq_model_text
DEFAULT_NVIDIA_MODEL = _settings.nvidia_model
DEFAULT_OPENROUTER_MODEL = _settings.openrouter_model


def obter_chaves_gemini() -> list[str]:
    """Retorna chaves Gemini considerando alterações do ambiente em runtime."""
    settings = get_settings()
    chaves = (
        os.getenv("GEMINI_API_KEY", settings.gemini_api_key),
        os.getenv("GEMINI_API_KEY_2", settings.gemini_api_key_2),
    )
    return [chave for chave in chaves if chave]


# ──────────────────────────────────────────────
# Helpers para testes (permitem override temporário)
# ──────────────────────────────────────────────
def _reset_settings_cache() -> None:
    """Recarrega as configurações do ambiente (útil em testes)."""
    global _settings
    _settings = Settings()  # type: ignore[call-arg]  # BaseSettings lê os campos do ambiente.


@contextmanager
def _override_settings(**kwargs: Any) -> Generator[Settings, None, None]:
    """
    Context manager para sobrescrever settings temporariamente em testes.
    
    Usage:
        with _override_settings(gemini_api_key="test", gemini_api_key_2="test2"):
            # código que usa get_settings() ou obter_chaves_gemini()
            ...
        # cache restaurado automaticamente
    """
    global _settings
    
    # Salvar estado original
    original_settings = _settings
    env_names = {name.upper(): os.environ.get(name.upper()) for name in kwargs}

    # Criar nova instância com overrides e atualizar a configuração global.
    overridden = Settings(**kwargs)
    _settings = overridden
    for name, value in kwargs.items():
        env_name = name.upper()
        if isinstance(value, (tuple, list)):
            os.environ[env_name] = ",".join(str(item) for item in value)
        else:
            os.environ[env_name] = str(value)

    try:
        yield overridden
    finally:
        # Restaurar ambiente e configuração originais.
        for env_name, value in env_names.items():
            if value is None:
                os.environ.pop(env_name, None)
            else:
                os.environ[env_name] = value
        _settings = original_settings