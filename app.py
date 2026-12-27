import os
import json
import re
from pathlib import Path
import streamlit as st
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from google import genai
from google.genai import types
from supabase import create_client, Client

# Garante o carregamento do .env na mesma pasta do script
load_dotenv(dotenv_path=Path(__file__).parent / ".env")

st.set_page_config(
    page_title="Agente Jurídico RAG - MVP",
    page_icon="⚖️",
    layout="wide"
)

@st.cache_resource
def init_clients():
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_KEY")
    gemini_key = os.getenv("GEMINI_API_KEY")

    if not supabase_url or not supabase_key or not gemini_key:
        st.error("Credenciais ausentes. Verifique se SUPABASE_URL, SUPABASE_KEY e GEMINI_API_KEY estão no arquivo .env.")
        st.stop()

    supabase: Client = create_client(supabase_url, supabase_key)
    ai_client = genai.Client(api_key=gemini_key)
    return supabase, ai_client

supabase, ai_client = init_clients()

# Schema estruturado para a Etapa 1 (Triagem e Tradução Jurídica)
class TriagemJuridica(BaseModel):
    areas: list[str] = Field(
        description="Lista contendo uma ou mais áreas aplicáveis dentre: 'Civel', 'Criminal', 'Familia', 'Previdenciario'"
    )
    resumo_tecnico: str = Field(
        description="Tradução dos fatos coloquiais para termos técnicos jurídicos."
    )
    query_busca: str = Field(
        description="Palavras-chave jurídicas e institutos legais para buscar nos artigos de lei."
    )

def extrair_json_seguro(texto: str):
    if not texto or not texto.strip():
        return []
    limpo = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto.strip(), flags=re.IGNORECASE)
    try:
        return json.loads(limpo)
    except json.JSONDecodeError:
        st.error(f"Resposta inesperada do Supabase (não é JSON): {limpo[:500]}")
        return []

def analisar_caso(relato_caso: str, area_manual: str):
    # ETAPA 1: Triagem e Tradução Jurídica
    prompt_triagem = f"""
    Analise o relato abaixo e extraia o enquadramento inicial para pesquisa na legislação brasileira.
    Área selecionada pelo usuário (se houver): {area_manual}
    
    Relato do caso:
    {relato_caso}
    """
    resp_triagem = ai_client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt_triagem,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=TriagemJuridica,
            temperature=0.1,
        ),
    )

    # Usa o parser nativo do SDK ou fallback seguro
    if getattr(resp_triagem, "parsed", None):
        triagem = resp_triagem.parsed.model_dump()
    elif resp_triagem.text:
        triagem = extrair_json_seguro(resp_triagem.text)
    else:
        # Fallback caso o modelo não retorne JSON estruturado
        triagem = {
            "areas": ["Civel", "Criminal", "Familia", "Previdenciario"],
            "resumo_tecnico": relato_caso[:300],
            "query_busca": relato_caso[:200]
        }

    areas_filtro = triagem["areas"] if area_manual == "Automática (IA detecta)" else [area_manual]

    # ETAPA 2: Embedding da query técnica + Busca Híbrida RRF no Supabase
    emb_resp = ai_client.models.embed_content(
        model="gemini-embedding-001",
        contents=triagem["query_busca"],
        config=types.EmbedContentConfig(output_dimensionality=768)
    )
    vetor_query = emb_resp.embeddings[0].values

    resultado_db = supabase.rpc(
        "buscar_artigos_hibrido",
        {
            "query_text": triagem["query_busca"],
            "query_embedding": vetor_query,
            "filtro_areas": areas_filtro,
            "match_count": 10
        }
    ).execute()

    # Tratamento seguro do retorno RPC do Supabase
    raw_data = resultado_db.data
    if isinstance(raw_data, str) and raw_data.strip():
        artigos_encontrados = extrair_json_seguro(raw_data)
    elif isinstance(raw_data, list):
        artigos_encontrados = [
            extrair_json_seguro(item) if isinstance(item, str) else item
            for item in raw_data
        ]
    else:
        artigos_encontrados = []

    if not artigos_encontrados:
        return triagem, [], "⚠️ Nenhum artigo correspondente foi encontrado no banco de dados. Verifique se o script `ingestao.py` já populou a tabela `artigos_lei` no Supabase."

    # Monta o contexto com os artigos recuperados
    contexto_leis = "\n\n".join([
        f"[{art.get('diploma', '')} - Lei {art.get('numero_lei', '')} | {art.get('hierarquia', '')}]\n{art.get('texto_oficial', '')}"
        for art in artigos_encontrados
    ])

    # ETAPA 3: Fundamentação Legal Estruturada
    prompt_parecer = f"""
    Você é um assistente jurídico especialista em enquadramento legal no Direito Brasileiro.
    Com base EXCLUSIVAMENTE nos artigos da lei fornecidos no contexto abaixo e no relato do caso, indique quais artigos fundamentam a situação.
    Se os artigos recuperados não forem suficientes para algum ponto, avise explicitamente sem inventar números de artigos.

    RELATO DO CASO:
    {relato_caso}

    RESUMO TÉCNICO IDENTIFICADO:
    {triagem['resumo_tecnico']}

    ARTIGOS RECUPERADOS DA BASE LEGAL:
    {contexto_leis}

    Estruture sua resposta nos seguintes tópicos:
    1. **Enquadramento Fático e Área(s)**
    2. **Artigos Aplicáveis (Fundamentação Legal)** - Cite o diploma, o número do artigo e explique como ele se aplica ao caso.
    3. **Pontos de Atenção / Documentos ou Fatos a Confirmar** - O que falta esclarecer para fechar o enquadramento.
    """

    resp_final = ai_client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt_parecer,
        config=types.GenerateContentConfig(temperature=0.2)
    )

    texto_parecer = resp_final.text or "Não foi possível gerar o parecer textual com os artigos recuperados."
    return triagem, artigos_encontrados, texto_parecer

# --- INTERFACE STREAMLIT ---
st.title("⚖️ Agente de Enquadramento Legal (MVP)")
st.caption("Busca híbrida (Vetorial + Lexical RRF) na legislação brasileira")

col1, col2 = st.columns([2, 1])

with col1:
    relato = st.text_area(
        "Descreva o caso concreto:",
        height=180,
        placeholder="Ex: Comprei um notebook gamer pela internet na semana passada, recebi há 4 dias e o teclado não funciona. A loja recusa o estorno alegando que abri a caixa..."
    )

with col2:
    area_opcao = st.selectbox(
        "Filtrar Vara / Área:",
        ["Automática (IA detecta)", "Civel", "Criminal", "Familia", "Previdenciario"]
    )
    btn_analisar = st.button("Buscar Artigos e Fundamentar", type="primary", use_container_width=True)

if btn_analisar and relato.strip():
    with st.spinner("Analisando fatos e consultando legislação no Supabase..."):
        try:
            triagem, artigos, parecer = analisar_caso(relato, area_opcao)
            
            st.divider()
            st.subheader("📋 Parecer e Fundamentação")
            st.markdown(parecer)

            if artigos:
                with st.expander(f"🔍 Ver os {len(artigos)} artigos recuperados pelo RAG (RRF Score)"):
                    st.markdown("**Triagem Estruturada (Etapa 1):**")
                    st.json(triagem)
                    st.divider()
                    for art in artigos:
                        st.markdown(f"**{art.get('diploma')} ({art.get('numero_lei')}) - Art. {art.get('artigo')}** | Score RRF: `{art.get('score_rrf', 0.0):.4f}`")
                        st.caption(art.get("hierarquia", ""))
                        st.write(art.get("texto_oficial", ""))
                        st.markdown("---")
        except Exception as e:
            st.error(f"Ocorreu um erro durante a análise: {e}")
            st.exception(e)