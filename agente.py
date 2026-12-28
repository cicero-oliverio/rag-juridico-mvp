import os
import io
import json
import logging
import re
from pathlib import Path
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from google import genai
from google.genai import types
from openai import OpenAI
from supabase import create_client, Client
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

logger = logging.getLogger(__name__)

class PlanejamentoJuridico(BaseModel):
    areas: list[str] = Field(
        description="Áreas aplicáveis dentre: 'Civel', 'Criminal', 'Familia', 'Previdenciario', 'Trabalhista'"
    )
    juizo_competente: str = Field(
        description="Sugestão de endereçamento forense (ex: Vara Cível, Juizado Especial Cível)."
    )
    resumo_tecnico: str = Field(
        description="Síntese técnica e cronológica dos fatos relevantes."
    )
    query_material: str = Field(
        description="Palavras-chave jurídicas essenciais para buscar artigos de DIREITO MATERIAL."
    )
    query_processual: str = Field(
        description="Palavras-chave jurídicas essenciais para buscar artigos de DIREITO PROCESSUAL."
    )

def obter_supabase() -> Client:
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    if not url or not key:
        raise ValueError("SUPABASE_URL ou SUPABASE_KEY ausentes.")
    return create_client(url, key)

def extrair_json(texto: str):
    if not texto or not texto.strip():
        return {}
    limpo = texto.strip()
    if limpo.startswith("```"):
        limpo = re.sub(r"^```(?:json)?\s*|\s*```$", "", limpo, flags=re.IGNORECASE)
    try:
        return json.loads(limpo)
    except json.JSONDecodeError:
        return {}

def chamar_llm_com_fallback(prompt: str, provedor_preferido: str, exigir_json: bool = False, temperatura: float = 0.2) -> tuple[str, str]:
    ordem_provedores = ["Gemini", "Groq", "NVIDIA NIM", "OpenRouter"]
    if provedor_preferido in ordem_provedores:
        ordem_provedores.remove(provedor_preferido)
        ordem_provedores.insert(0, provedor_preferido)

    erros = []

    for prov in ordem_provedores:
        try:
            if prov == "Gemini":
                chaves_g = [k for k in [os.getenv("GEMINI_API_KEY"), os.getenv("GEMINI_API_KEY_2")] if k]
                for idx_g, api_key in enumerate(chaves_g):
                    try:
                        client = genai.Client(api_key=api_key)
                        cfg = types.GenerateContentConfig(temperature=temperatura)
                        if exigir_json:
                            cfg.response_mime_type = "application/json"
                            cfg.response_schema = PlanejamentoJuridico
                        resp = client.models.generate_content(
                            model="gemini-3.5-flash-lite",
                            contents=prompt,
                            config=cfg
                        )
                        if resp.text:
                            return resp.text, f"Google Gemini (Chave {idx_g + 1})"
                    except Exception as e_g:
                        if idx_g + 1 == len(chaves_g):
                            raise e_g

            elif prov == "Groq":
                api_key = os.getenv("GROQ_API_KEY")
                if not api_key:
                    continue
                client = OpenAI(api_key=api_key, base_url="https://api.groq.com/openai/v1")
                modelo = "llama-3.1-8b-instant" if exigir_json else "llama-3.3-70b-versatile"
                kwargs = {
                    "model": modelo,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": temperatura
                }
                if exigir_json:
                    kwargs["response_format"] = {"type": "json_object"}
                resp = client.chat.completions.create(**kwargs)
                texto = resp.choices[0].message.content
                if texto:
                    return texto, f"Groq ({modelo})"

            elif prov == "NVIDIA NIM":
                api_key = os.getenv("NVIDIA_API_KEY")
                if not api_key:
                    continue
                client = OpenAI(api_key=api_key, base_url="https://integrate.api.nvidia.com/v1")
                modelo = "meta/llama-3.3-70b-instruct"
                resp = client.chat.completions.create(
                    model=modelo,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=temperatura,
                    max_tokens=4096
                )
                texto = resp.choices[0].message.content
                if texto:
                    return texto, f"NVIDIA NIM ({modelo})"

            elif prov == "OpenRouter":
                api_key = os.getenv("OPENROUTER_API_KEY")
                if not api_key:
                    continue
                client = OpenAI(api_key=api_key, base_url="https://openrouter.ai/api/v1")
                modelo = "meta-llama/llama-3.3-70b-instruct:free"
                resp = client.chat.completions.create(
                    model=modelo,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=temperatura
                )
                texto = resp.choices[0].message.content
                if texto:
                    return texto, f"OpenRouter ({modelo})"

        except Exception as e:
            erros.append(f"{prov}: {str(e)[:120]}")
            continue

    raise RuntimeError(f"Todos os provedores falharam ou estão sem chave. Detalhes: {' | '.join(erros)}")

def buscar_artigos(supabase: Client, query_texto: str, areas: list[str] | None, limite: int = 8) -> list[dict]:
    try:
        chaves_g = [k for k in [os.getenv("GEMINI_API_KEY"), os.getenv("GEMINI_API_KEY_2")] if k]
        if not chaves_g:
            raise ValueError("Sem chave Gemini para embedding")
        vetor = None
        for g_key in chaves_g:
            try:
                ai_client = genai.Client(api_key=g_key)
                emb_resp = ai_client.models.embed_content(
                    model="gemini-embedding-001",
                    contents=query_texto,
                    config=types.EmbedContentConfig(output_dimensionality=768)
                )
                vetor = emb_resp.embeddings[0].values
                break
            except Exception:
                continue
        if vetor is None:
            raise ValueError("Cota de embedding esgotada nas chaves Gemini")

        res = supabase.rpc(
            "buscar_artigos_hibrido",
            {
                "query_text": query_texto,
                "query_embedding": vetor,
                "filtro_areas": areas,
                "match_count": limite
            }
        ).execute()
    except Exception as erro_hibrido:
        logger.warning(
            "Busca híbrida indisponível; tentando busca lexical (%s)",
            type(erro_hibrido).__name__
        )
        try:
            res = supabase.rpc(
                "buscar_artigos_lexical",
                {
                    "query_text": query_texto,
                    "filtro_areas": areas,
                    "match_count": limite
                }
            ).execute()
        except Exception as erro_lexical:
            raise RuntimeError("A busca híbrida e a busca lexical falharam.") from erro_lexical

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

def executar_fluxo_juridico(relato: str, area_manual: str, modo: str, tipo_peca: str, polo: str, provedor_ia: str = "Automático (Fallback Inteligente)"):
    supabase = obter_supabase()
    pref = "Gemini" if provedor_ia.startswith("Automático") else provedor_ia

    prompt_triagem = (
        f"Analise o caso concreto abaixo e retorne APENAS um JSON válido com as chaves exatas: "
        f"'areas' (lista contendo valores dentre: 'Civel', 'Criminal', 'Familia', 'Previdenciario', 'Trabalhista'), "
        f"'juizo_competente' (string), 'resumo_tecnico' (string), 'query_material' (string com 4 palavras-chave), "
        f"'query_processual' (string com 4 palavras-chave).\n\n"
        f"Área informada: {area_manual}\nTipo de peça: {tipo_peca}\nPolo: {polo}\nRelato:\n{relato}"
    )

    texto_json, prov_triagem = chamar_llm_com_fallback(prompt_triagem, pref, exigir_json=True, temperatura=0.1)
    plano = extrair_json(texto_json)

    if not isinstance(plano, dict) or "query_material" not in plano:
        plano = {
            "areas": ["Civel", "Criminal", "Familia", "Previdenciario", "Trabalhista"],
            "juizo_competente": "Juízo Competente",
            "resumo_tecnico": relato[:400],
            "query_material": " ".join(relato.split()[:8]),
            "query_processual": "petição inicial tutela urgência provas"
        }

    areas_filtro = plano["areas"] if area_manual == "Automática (IA detecta)" else [area_manual]

    artigos_mat = buscar_artigos(supabase, plano["query_material"], areas_filtro, limite=8)
    artigos_proc = buscar_artigos(supabase, plano["query_processual"], areas_filtro, limite=5)

    vistos = set()
    artigos_unicos = []
    for art in artigos_mat + artigos_proc:
        cid = art.get("chunk_id")
        if cid and cid not in vistos:
            vistos.add(cid)
            artigos_unicos.append(art)

    if not artigos_unicos:
        return plano, [], "Nenhum artigo encontrado na base para esta área.", prov_triagem

    contexto_leis = "\n\n".join([
        f"[{art.get('diploma')} - Lei {art.get('numero_lei')} | {art.get('hierarquia')}]\n{art.get('texto_oficial')}"
        for art in artigos_unicos
    ])

    if modo == "Auditoria de Contrato (Riscos e Cláusulas)":
        prompt_final = (
            f"Você é um advogado especialista em Direito Contratual e Análise de Riscos.\n"
            f"Analise o contrato e o contexto informados abaixo, fundamentando cada apontamento EXCLUSIVAMENTE nos artigos fornecidos em ARTIGOS RECUPERADOS.\n\n"
            f"CONTEXTO / CONTRATO:\n{relato}\n\n"
            f"ARTIGOS RECUPERADOS DA BASE LEGAL:\n{contexto_leis}\n\n"
            f"Estruture sua auditoria nos seguintes tópicos:\n"
            f"1. **Resumo Executivo do Contrato** (Objeto, Partes, Prazos e Valores)\n"
            f"2. **Mapeamento de Riscos e Cláusulas Abusivas / Nulas** (Cite a cláusula específica, o artigo de lei aplicável e o motivo jurídico)\n"
            f"3. **Omissões Críticas** (O que faltou prever para proteger o cliente)\n"
            f"4. **Sugestões Práticas de Alteração / Contraproposta** (Redação sugerida para ajustar as cláusulas problemáticas)"
        )
    elif modo == "Parecer de Enquadramento":
        prompt_final = (
            f"Você é um especialista em enquadramento legal no Direito Brasileiro.\n"
            f"Baseie-se EXCLUSIVAMENTE nos artigos recuperados abaixo. Não invente artigos.\n\n"
            f"RELATO: {relato}\nSÍNTESE TÉCNICA: {plano['resumo_tecnico']}\n"
            f"ARTIGOS RECUPERADOS:\n{contexto_leis}\n\n"
            f"Estruture em:\n1. Enquadramento Fático e Competência\n2. Artigos Aplicáveis (Subsunção Fato-Norma)\n3. Riscos, Lacunas e Provas Necessárias"
        )
    else:
        prompt_final = (
            f"Você é um advogado sênior redigindo uma minuta técnica de {tipo_peca} atuando pelo polo {polo}.\n"
            f"REGRAS RÍGIDAS DE EMBASAMENTO E RACIOCÍNIO LÓGICO:\n"
            f"1. Utilize EXCLUSIVAMENTE os artigos fornecidos em ARTIGOS RECUPERADOS DA BASE LEGAL para fundamentar as teses. Não invente números de artigos.\n"
            f"2. Em cada tópico de mérito, aplique explicitamente o Silogismo Jurídico:\n"
            f"   - Premissa Maior (Norma): Cite o diploma, o artigo exato e transcreva o trecho essencial.\n"
            f"   - Premissa Menor (Fato): Conecte diretamente com a conduta narrada no caso.\n"
            f"   - Conclusão Lógica: Demonstre a consequência jurídica inevitável.\n"
            f"3. Use linguagem forense culta e placeholders em colchetes [NOME COMPLETO], [CPF], [ENDEREÇO], [VALOR DA CAUSA].\n\n"
            f"JUÍZO SUGERIDO: {plano['juizo_competente']}\nRELATO DO CASO:\n{relato}\n\n"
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

    texto_final, prov_redacao = chamar_llm_com_fallback(prompt_final, pref, exigir_json=False, temperatura=0.2)
    return plano, artigos_unicos, texto_final, prov_redacao

def obter_estatisticas_base() -> dict:
    supabase = obter_supabase()
    res_total = supabase.table("artigos_lei").select("id", count="exact").limit(1).execute()
    total_artigos = res_total.count or 0
    res_leis = supabase.table("artigos_lei").select("diploma").limit(2000).execute()
    diplomas = sorted({row["diploma"] for row in (res_leis.data or []) if row.get("diploma")})
    return {"total_artigos": total_artigos, "diplomas": diplomas}

def obter_detalhes_acervo() -> list[dict]:
    supabase = obter_supabase()
    res = supabase.table("artigos_lei").select("diploma, numero_lei, areas").limit(5000).execute()
    agrupado = {}
    for row in (res.data or []):
        chave = (row.get("diploma", "Desconhecido"), row.get("numero_lei", ""))
        if chave not in agrupado:
            agrupado[chave] = {
                "Diploma": chave[0],
                "Lei / Norma": chave[1],
                "Áreas": ", ".join(row.get("areas") or []),
                "Artigos Indexados": 0
            }
        agrupado[chave]["Artigos Indexados"] += 1
    return sorted(agrupado.values(), key=lambda x: x["Artigos Indexados"], reverse=True)

def pesquisar_acervo_direto(termo: str, area: str = "Todas", limite: int = 15) -> list[dict]:
    supabase = obter_supabase()
    filtro = None if area == "Todas" else [area]
    return buscar_artigos(supabase, termo, filtro, limite=limite)
