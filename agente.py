import os
import io
import json
import re
from pathlib import Path
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from google import genai
from google.genai import types
from supabase import create_client, Client
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

class PlanejamentoJuridico(BaseModel):
    areas: list[str] = Field(
        description="Áreas aplicáveis dentre: 'Civel', 'Criminal', 'Familia', 'Previdenciario', 'Trabalhista'"
    )
    juizo_competente: str = Field(
        description="Sugestão de endereçamento forense (ex: Vara Cível, Juizado Especial Cível, Vara de Família)."
    )
    resumo_tecnico: str = Field(
        description="Síntese técnica e cronológica dos fatos relevantes."
    )
    query_material: str = Field(
        description="Termos técnicos jurídicos para buscar artigos de DIREITO MATERIAL (mérito da causa)."
    )
    query_processual: str = Field(
        description="Termos técnicos jurídicos para buscar artigos de DIREITO PROCESSUAL (rito, liminar, provas)."
    )

def obter_clientes():
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    g_key = os.getenv("GEMINI_API_KEY")
    if not url or not key or not g_key:
        raise ValueError("Credenciais ausentes no .env (SUPABASE_URL, SUPABASE_KEY ou GEMINI_API_KEY).")
    return create_client(url, key), genai.Client(api_key=g_key)

def extrair_json(texto: str):
    if not texto or not texto.strip():
        return []
    limpo = texto.strip()
    if limpo.startswith("```"):
        limpo = re.sub(r"^```(?:json)?\s*|\s*```$", "", limpo, flags=re.IGNORECASE)
    try:
        return json.loads(limpo)
    except json.JSONDecodeError:
        return []

def buscar_artigos(supabase: Client, ai_client: genai.Client, query_texto: str, areas: list[str], limite: int = 8) -> list[dict]:
    try:
        emb_resp = ai_client.models.embed_content(
            model="gemini-embedding-001",
            contents=query_texto,
            config=types.EmbedContentConfig(output_dimensionality=768)
        )
        vetor = emb_resp.embeddings[0].values
        res = supabase.rpc(
            "buscar_artigos_hibrido",
            {
                "query_text": query_texto,
                "query_embedding": vetor,
                "filtro_areas": areas,
                "match_count": limite
            }
        ).execute()
    except Exception:
        res = supabase.rpc(
            "buscar_artigos_lexical",
            {
                "query_text": query_texto,
                "filtro_areas": areas,
                "match_count": limite
            }
        ).execute()

    raw = res.data
    if isinstance(raw, str):
        return extrair_json(raw)
    if isinstance(raw, list):
        return [extrair_json(x) if isinstance(x, str) else x for x in raw]
    return []

def gerar_docx(texto_markdown: str) -> io.BytesIO:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)

    for linha in texto_markdown.splitlines():
        linha_limpa = linha.strip()
        if not linha_limpa:
            doc.add_paragraph("")
            continue

        texto_sem_md = re.sub(r"\*\*(.*?)\*\*", r"\1", linha_limpa)

        if linha_limpa.startswith("# "):
            p = doc.add_heading(texto_sem_md.replace("# ", ""), level=1)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif linha_limpa.startswith("## "):
            doc.add_heading(texto_sem_md.replace("## ", ""), level=2)
        elif linha_limpa.startswith("### "):
            doc.add_heading(texto_sem_md.replace("### ", ""), level=3)
        else:
            p = doc.add_paragraph(texto_sem_md)
            p.paragraph_format.line_spacing = 1.5
            if not texto_sem_md.startswith("EXCELENTÍSSIMO"):
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer

def executar_fluxo_juridico(relato: str, area_manual: str, modo: str, tipo_peca: str, polo: str):
    supabase, ai_client = obter_clientes()

    prompt_triagem = (
        f"Analise o caso concreto abaixo e estruture a pesquisa jurídica.\n"
        f"Área informada: {area_manual}\n"
        f"Tipo de peça: {tipo_peca}\n"
        f"Polo do cliente: {polo}\n\n"
        f"Relato do caso:\n{relato}"
    )

    resp_triagem = ai_client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt_triagem,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=PlanejamentoJuridico,
            temperature=0.1,
        ),
    )

    if getattr(resp_triagem, "parsed", None):
        plano = resp_triagem.parsed.model_dump()
    else:
        plano = {
            "areas": ["Civel", "Criminal", "Familia", "Previdenciario", "Trabalhista"],
            "juizo_competente": "Juízo Competente",
            "resumo_tecnico": relato[:400],
            "query_material": relato[:200],
            "query_processual": "petição inicial requisitos tutela urgência provas"
        }

    areas_filtro = plano["areas"] if area_manual == "Automática (IA detecta)" else [area_manual]

    artigos_mat = buscar_artigos(supabase, ai_client, plano["query_material"], areas_filtro, limite=8)
    artigos_proc = buscar_artigos(supabase, ai_client, plano["query_processual"], areas_filtro, limite=5)

    vistos = set()
    artigos_unicos = []
    for art in artigos_mat + artigos_proc:
        cid = art.get("chunk_id")
        if cid and cid not in vistos:
            vistos.add(cid)
            artigos_unicos.append(art)

    if not artigos_unicos:
        return plano, [], "Nenhum artigo encontrado na base para esta área. Verifique se a ingestão já carregou as leis correspondentes."

    contexto_leis = "\n\n".join([
        f"[{art.get('diploma')} - Lei {art.get('numero_lei')} | {art.get('hierarquia')}]\n{art.get('texto_oficial')}"
        for art in artigos_unicos
    ])

    if modo == "Parecer de Enquadramento":
        prompt_final = (
            f"Você é um especialista em enquadramento legal no Direito Brasileiro.\n"
            f"Baseie-se EXCLUSIVAMENTE nos artigos recuperados abaixo. Não invente artigos.\n\n"
            f"RELATO: {relato}\n"
            f"SÍNTESE TÉCNICA: {plano['resumo_tecnico']}\n"
            f"ARTIGOS RECUPERADOS:\n{contexto_leis}\n\n"
            f"Estruture em:\n"
            f"1. Enquadramento Fático e Competência\n"
            f"2. Artigos Aplicáveis (Subsunção Fato-Norma)\n"
            f"3. Riscos, Lacunas e Provas Necessárias"
        )
    else:
        prompt_final = (
            f"Você é um advogado sênior redigindo uma minuta técnica de {tipo_peca} atuando pelo polo {polo}.\n"
            f"REGRAS RÍGIDAS DE EMBASAMENTO E RACIOCÍNIO LÓGICO:\n"
            f"1. Utilize EXCLUSIVAMENTE os artigos fornecidos em ARTIGOS RECUPERADOS DA BASE LEGAL para fundamentar as teses. Se precisar mencionar um instituto processual cujo artigo não esteja no contexto, cite o instituto sem inventar números de artigos.\n"
            f"2. Em cada tópico de mérito, aplique explicitamente o Silogismo Jurídico:\n"
            f"   - Premissa Maior (Norma): Cite o diploma, o artigo exato e transcreva o trecho essencial.\n"
            f"   - Premissa Menor (Fato): Conecte diretamente com a conduta narrada no caso.\n"
            f"   - Conclusão Lógica: Demonstre a consequência jurídica inevitável.\n"
            f"3. Use linguagem forense culta e placeholders em colchetes [NOME COMPLETO], [CPF], [ENDEREÇO], [VALOR DA CAUSA].\n\n"
            f"JUÍZO SUGERIDO: {plano['juizo_competente']}\n"
            f"RELATO DO CASO:\n{relato}\n\n"
            f"ARTIGOS RECUPERADOS DA BASE LEGAL:\n{contexto_leis}\n\n"
            f"ESTRUTURA OBRIGATÓRIA DA PEÇA:\n"
            f"# {tipo_peca.upper()}\n"
            f"- Endereçamento ({plano['juizo_competente']})\n"
            f"- Qualificação das Partes (com placeholders)\n"
            f"- I. DOS FATOS\n"
            f"- II. DO DIREITO (com silogismo jurídico completo e citação fiel dos artigos)\n"
            f"- III. DA TUTELA DE URGÊNCIA / MEDIDAS LIMINARES (se cabível)\n"
            f"- IV. DOS PEDIDOS E REQUERIMENTOS\n"
            f"- Valor da Causa e Fechamento (Local/Data, Advogado/OAB)"
        )

    resp_final = ai_client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt_final,
        config=types.GenerateContentConfig(temperature=0.2)
    )

    return plano, artigos_unicos, (resp_final.text or "Erro ao gerar resposta.")

def obter_estatisticas_base() -> dict:
    try:
        supabase, _ = obter_clientes()
        res_total = supabase.table("artigos_lei").select("id", count="exact").limit(1).execute()
        total_artigos = res_total.count or 0

        res_leis = supabase.table("artigos_lei").select("diploma").limit(2000).execute()
        diplomas = sorted({row["diploma"] for row in (res_leis.data or []) if row.get("diploma")})
        return {"total_artigos": total_artigos, "diplomas": diplomas}
    except Exception:
        return {"total_artigos": 0, "diplomas": []}
