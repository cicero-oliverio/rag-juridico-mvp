import os

AREAS_JURIDICAS = (
    "Civel",
    "Criminal",
    "Familia",
    "Previdenciario",
    "Trabalhista",
)

OPCOES_AREA_FILTRO = ["Automática (IA detecta)", *AREAS_JURIDICAS]
OPCOES_AREA_ACERVO = ["Todas", *AREAS_JURIDICAS]

PROVEDORES_ORDEM_PADRAO = ("Gemini", "OpenRouter", "NVIDIA NIM", "Groq")

DEFAULT_GEMINI_TEXT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GEMINI_EMBEDDING_MODEL = "gemini-embedding-001"
DEFAULT_GROQ_MODEL_JSON = "openai/gpt-oss-20b"
DEFAULT_GROQ_MODEL_TEXT = "openai/gpt-oss-120b"
DEFAULT_NVIDIA_MODEL = "nvidia/llama-3.3-nemotron-super-49b-v1.5"
DEFAULT_OPENROUTER_MODEL = "google/gemma-4-31b-it:free"


def obter_chaves_gemini() -> list[str]:
    return [
        chave
        for chave in (os.getenv("GEMINI_API_KEY"), os.getenv("GEMINI_API_KEY_2"))
        if chave
    ]
