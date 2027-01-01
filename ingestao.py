import os
import re
import time
from pathlib import Path
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup
from dotenv import load_dotenv
from google import genai
from google.genai import types
from supabase import create_client, Client
from config import DEFAULT_GEMINI_EMBEDDING_MODEL, obter_chaves_gemini

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

supabase: Client | None = None
chaves_gemini: list[str] = []
indice_chave = 0
ai_client = None


def obter_supabase_ingestao() -> Client:
    global supabase
    if supabase is not None:
        return supabase
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    if not url or not key:
        raise ValueError("SUPABASE_URL ou SUPABASE_KEY ausentes para ingestão.")
    supabase = create_client(url, key)
    return supabase


def obter_chaves_ingestao() -> list[str]:
    global chaves_gemini
    if not chaves_gemini:
        chaves_gemini = obter_chaves_gemini()
    if not chaves_gemini:
        raise ValueError("Nenhuma GEMINI_API_KEY configurada para embeddings.")
    return chaves_gemini


def obter_cliente_gemini_ingestao():
    global ai_client
    if ai_client is not None:
        return ai_client
    chaves = obter_chaves_ingestao()
    ai_client = genai.Client(api_key=chaves[indice_chave])
    return ai_client

class CotaDiariaEmbeddingsEsgotada(RuntimeError):
    pass

HOST_PLANALTO = "/".join(["https:/", "www.planalto.gov.br", "ccivil_03", ""])

CATALOGO_LEIS = [
    {
        "diploma": "Código de Defesa do Consumidor",
        "numero_lei": "8.078/1990",
        "caminho": "leis/l8078compilado.htm",
        "areas": ["Civel"]
    },
    {
        "diploma": "Lei Maria da Penha",
        "numero_lei": "11.340/2006",
        "caminho": "_ato2004-2006/2006/lei/l11340.htm",
        "areas": ["Criminal", "Familia"]
    },
    {
        "diploma": "Lei de Alimentos",
        "numero_lei": "5.478/1968",
        "caminho": "leis/l5478.htm",
        "areas": ["Familia"]
    },
    {
        "diploma": "Lei de Benefícios da Previdência Social",
        "numero_lei": "8.213/1991",
        "caminho": "leis/l8213cons.htm",
        "areas": ["Previdenciario"]
    },
    {
        "diploma": "Código Penal",
        "numero_lei": "2.848/1940",
        "caminho": "decreto-lei/del2848compilado.htm",
        "areas": ["Criminal"]
    },
    {
        "diploma": "Código de Processo Penal",
        "numero_lei": "3.689/1941",
        "caminho": "decreto-lei/del3689compilado.htm",
        "areas": ["Criminal"]
    },
    {
        "diploma": "Consolidação das Leis do Trabalho (CLT)",
        "numero_lei": "5.452/1943",
        "caminho": "decreto-lei/del5452compilado.htm",
        "areas": ["Trabalhista"]
    },
    {
        "diploma": "Código Civil",
        "numero_lei": "10.406/2002",
        "caminho": "leis/2002/l10406compilada.htm",
        "areas": ["Civel", "Familia"]
    },
    {
        "diploma": "Código de Processo Civil",
        "numero_lei": "13.105/2015",
        "caminho": "_ato2015-2018/2015/lei/l13105.htm",
        "areas": ["Civel", "Familia", "Previdenciario"]
    },
    {
        "diploma": "Constituição Federal",
        "numero_lei": "CF/1988",
        "caminho": "constituicao/constituicaocompilado.htm",
        "areas": ["Civel", "Criminal", "Familia", "Previdenciario", "Trabalhista"]
    },
    {
        "diploma": "Lei dos Juizados Especiais",
        "numero_lei": "9.099/1995",
        "caminho": "leis/l9099.htm",
        "areas": ["Civel", "Criminal"]
    },
    {
        "diploma": "Lei de Locações (Inquilinato)",
        "numero_lei": "8.245/1991",
        "caminho": "leis/l8245.htm",
        "areas": ["Civel"]
    },
    {
        "diploma": "Estatuto da Criança e do Adolescente (ECA)",
        "numero_lei": "8.069/1990",
        "caminho": "leis/l8069.htm",
        "areas": ["Familia", "Criminal", "Civel"]
    },
    {
        "diploma": "Estatuto da Pessoa Idosa",
        "numero_lei": "10.741/2003",
        "caminho": "leis/2003/l10.741.htm",
        "areas": ["Civel", "Familia", "Previdenciario"]
    },
    {
        "diploma": "Lei Geral de Proteção de Dados (LGPD)",
        "numero_lei": "13.709/2018",
        "caminho": "_ato2015-2018/2018/lei/l13709.htm",
        "areas": ["Civel", "Trabalhista"]
    },
    {
        "diploma": "Lei de Drogas",
        "numero_lei": "11.343/2006",
        "caminho": "_ato2004-2006/2006/lei/l11343.htm",
        "areas": ["Criminal"]
    },
    {
        "diploma": "Lei de Execução Penal (LEP)",
        "numero_lei": "7.210/1984",
        "caminho": "leis/l7210.htm",
        "areas": ["Criminal"]
    },
    {
        "diploma": "Código de Trânsito Brasileiro (CTB)",
        "numero_lei": "9.503/1997",
        "caminho": "leis/l9503compilado.htm",
        "areas": ["Civel", "Criminal"]
    }
]

CATALOGO_SUMULAS = [
    {
        "diploma": "Súmulas Vinculantes do STF",
        "numero_lei": "STF-SV",
        "url": "https://portal.stf.jus.br/jurisprudencia/sumulas/sumulas.asp?pesquisa=S&sistema=vinculantes",
        "areas": ["Civel", "Criminal", "Familia", "Previdenciario", "Trabalhista"]
    },
    {
        "diploma": "Súmulas do STJ",
        "numero_lei": "STJ-Sumulas",
        "url": "https://www.stj.jus.br/sites/portalp/Jurisprudencia/Sumulas",
        "areas": ["Civel", "Criminal", "Familia", "Previdenciario"]
    },
]

def criar_sessao_http() -> requests.Session:
    session = requests.Session()
    retries = Retry(total=4, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504])
    session.mount("https://", HTTPAdapter(max_retries=retries))
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "pt-BR,pt;q=0.9",
        "Referer": HOST_PLANALTO
    })
    return session

def buscar_artigos_existentes(numero_lei: str) -> dict[str, dict]:
    campos = (
        "diploma, numero_lei, artigo, areas, hierarquia, "
        "texto_oficial, conteudo_embedding, vigente"
    )
    existentes = {}
    inicio = 0
    tamanho_pagina = 1000

    while True:
        resp = (
            obter_supabase_ingestao().table("artigos_lei")
            .select(f"chunk_id, {campos}")
            .eq("numero_lei", numero_lei)
            .range(inicio, inicio + tamanho_pagina - 1)
            .execute()
        )
        pagina = resp.data or []
        existentes.update({row["chunk_id"]: row for row in pagina})
        if len(pagina) < tamanho_pagina:
            return existentes
        inicio += tamanho_pagina

def preparar_artigos_pendentes(
    artigos: list[dict],
    existentes: dict[str, dict],
) -> tuple[list[dict], int, int]:
    campos_comparados = (
        "diploma", "numero_lei", "artigo", "areas", "hierarquia",
        "texto_oficial", "conteudo_embedding", "vigente"
    )
    pendentes = []
    novos = 0
    atualizados = 0

    for artigo in artigos:
        existente = existentes.get(artigo["chunk_id"])
        if existente is None:
            artigo["status_ingestao"] = "inserido"
            artigo["motivo_atualizacao"] = "chunk_id ainda não existe no banco"
            novos += 1
        else:
            campos_alterados = [
                campo
                for campo in campos_comparados
                if artigo.get(campo) != existente.get(campo)
            ]
            if not campos_alterados:
                continue
            artigo["status_ingestao"] = "atualizado"
            artigo["motivo_atualizacao"] = (
                "Campos alterados: " + ", ".join(campos_alterados)
            )
            atualizados += 1

        pendentes.append(artigo)

    return pendentes, novos, atualizados

def baixar_e_limpar_html(session: requests.Session, url: str) -> str:
    resp = session.get(url, timeout=60)
    resp.raise_for_status()
    conteudo = resp.content
    if conteudo.startswith((b"\xff\xfe", b"\xfe\xff")):
        resp.encoding = "utf-16"
    else:
        cabecalho = resp.headers.get("Content-Type", "")
        charset = re.search(r"charset\s*=\s*[\"']?([\w.-]+)", cabecalho, re.IGNORECASE)
        if charset is None:
            charset = re.search(
                rb"charset\s*=\s*[\"']?([\w.-]+)",
                conteudo[:4096],
                re.IGNORECASE,
            )
        if charset:
            valor_charset = charset.group(1)
            resp.encoding = (
                valor_charset.decode("ascii")
                if isinstance(valor_charset, bytes)
                else valor_charset
            )
        else:
            try:
                conteudo.decode("utf-8")
            except UnicodeDecodeError:
                resp.encoding = "windows-1252"
            else:
                resp.encoding = "utf-8"
    soup = BeautifulSoup(resp.text, "html.parser")

    for tag in soup.find_all(["strike", "del", "s"]):
        tag.decompose()

    texto_limpo = soup.get_text(separator="\n")
    linhas = [re.sub(r"[\s\xa0]+", " ", linha).strip() for linha in texto_limpo.splitlines() if linha.strip()]
    return "\n".join(linhas)

def _artigo_revogado_ou_vetado(texto_oficial: str) -> bool:
    corpo = re.sub(
        r"^Art\.?\s*\d+[\sº°o]?(?:-[A-Z])?\.?\s*",
        "",
        texto_oficial,
        flags=re.IGNORECASE,
    ).strip()
    if not corpo:
        return False
    return bool(re.match(r"^\((?:revogado|vetado|suprimido)[^)]*\)\.?$", corpo, flags=re.IGNORECASE))


def fatiar_por_artigos(texto: str, diploma: str, numero_lei: str, areas: list[str]) -> list[dict]:
    chunks_dict = {}
    livro_atual = ""
    parte_atual = ""
    titulo_atual = ""
    capitulo_atual = ""
    secao_atual = ""
    subsecao_atual = ""
    artigo_atual = None
    buffer_texto = []

    # Regex flexível para capturar "Art. 1º", "Art. 1o", "Art 1°", "Art. 10-A", etc.
    padrao_artigo = re.compile(r"^Art\.?\s*(\d+[\sº°o]?(?:-[A-Z])?)\.?\s*(.*)", re.IGNORECASE)

    def salvar_artigo():
        if artigo_atual and buffer_texto:
            texto_oficial = " ".join(buffer_texto).strip()
            texto_para_vetor = texto_oficial[:7500]
            hierarquia = " > ".join(
                filter(
                    None,
                    [diploma, parte_atual, livro_atual, titulo_atual, capitulo_atual, secao_atual, subsecao_atual],
                )
            )
            conteudo_embedding = f"{hierarquia} | Art. {artigo_atual}: {texto_para_vetor}"
            slug_lei = re.sub(r"\W+", "_", numero_lei)
            num_limpo = re.sub(r"[\sº°o]+", "", artigo_atual.lower())
            chunk_id = f"lei_{slug_lei}_art_{num_limpo}"
            vigente = not _artigo_revogado_ou_vetado(texto_oficial)

            chunks_dict[chunk_id] = {
                "chunk_id": chunk_id,
                "diploma": diploma,
                "numero_lei": numero_lei,
                "artigo": artigo_atual.strip(),
                "areas": areas,
                "hierarquia": hierarquia,
                "texto_oficial": texto_oficial,
                "conteudo_embedding": conteudo_embedding,
                "vigente": vigente
            }

    for linha in texto.splitlines():
        if re.match(r"^PARTE\s+(?:GERAL|ESPECIAL|[IVXLCDM]+)", linha, re.IGNORECASE):
            salvar_artigo()
            artigo_atual, buffer_texto = None, []
            parte_atual = linha[:120]
            livro_atual = titulo_atual = capitulo_atual = secao_atual = subsecao_atual = ""
        elif re.match(r"^LIVRO\s+[IVXLCDM]+", linha, re.IGNORECASE):
            salvar_artigo()
            artigo_atual, buffer_texto = None, []
            livro_atual = linha[:120]
            titulo_atual = capitulo_atual = secao_atual = subsecao_atual = ""
        elif re.match(r"^TÍTULO\s+[IVXLCDM]+", linha, re.IGNORECASE):
            salvar_artigo()
            artigo_atual, buffer_texto = None, []
            titulo_atual = linha[:120]
            capitulo_atual = secao_atual = subsecao_atual = ""
        elif re.match(r"^CAPÍTULO\s+[IVXLCDM]+", linha, re.IGNORECASE):
            salvar_artigo()
            artigo_atual, buffer_texto = None, []
            capitulo_atual = linha[:120]
            secao_atual = subsecao_atual = ""
        elif re.match(r"^SEÇÃO\s+[IVXLCDM]+", linha, re.IGNORECASE):
            salvar_artigo()
            artigo_atual, buffer_texto = None, []
            secao_atual = linha[:120]
            subsecao_atual = ""
        elif re.match(r"^SUBSEÇÃO\s+[IVXLCDM]+", linha, re.IGNORECASE):
            salvar_artigo()
            artigo_atual, buffer_texto = None, []
            subsecao_atual = linha[:120]
        else:
            match = padrao_artigo.match(linha)
            if match:
                salvar_artigo()
                artigo_atual = match.group(1)
                buffer_texto = [linha]
            elif artigo_atual:
                if not linha.startswith("(Revogado") and not linha.startswith("(Vetado"):
                    buffer_texto.append(linha)

    salvar_artigo()
    return list(chunks_dict.values())

def fatiar_sumulas(texto: str, diploma: str, numero_lei: str, areas: list[str]) -> list[dict]:
    chunks_dict = {}
    sumula_atual = None
    buffer_texto = []

    padrao_sumula = re.compile(
        r"^(S[úu]mula(?:\s+Vinculante)?\s*(?:n[º°o.]?\s*)?(\d+))\b\s*[-–:.]?\s*(.*)",
        re.IGNORECASE,
    )

    def salvar_sumula():
        if sumula_atual and buffer_texto:
            texto_oficial = " ".join(buffer_texto).strip()
            texto_para_vetor = texto_oficial[:7500]
            slug_fonte = re.sub(r"\W+", "_", numero_lei).lower()
            numero_limpo = re.sub(r"\D+", "", sumula_atual)
            chunk_id = f"sum_{slug_fonte}_{numero_limpo}"
            vigente = not bool(
                re.search(r"\((?:cancelada|revogada|superada)[^)]*\)", texto_oficial, re.IGNORECASE)
            )
            conteudo_embedding = f"{diploma} | {sumula_atual}: {texto_para_vetor}"
            chunks_dict[chunk_id] = {
                "chunk_id": chunk_id,
                "diploma": diploma,
                "numero_lei": numero_lei,
                "artigo": sumula_atual,
                "areas": areas,
                "hierarquia": diploma,
                "texto_oficial": texto_oficial,
                "conteudo_embedding": conteudo_embedding,
                "vigente": vigente,
            }

    for linha in texto.splitlines():
        match = padrao_sumula.match(linha)
        if match:
            salvar_sumula()
            tipo = "Súmula Vinculante" if "vinculante" in match.group(1).casefold() else "Súmula"
            sumula_atual = f"{tipo} {match.group(2)}"
            resto = match.group(3).strip()
            buffer_texto = [f"{sumula_atual}: {resto}" if resto else sumula_atual]
        elif sumula_atual:
            buffer_texto.append(linha)

    salvar_sumula()
    return list(chunks_dict.values())


def gerar_embeddings_e_salvar(chunks: list[dict], batch_size: int = 20, max_retries: int = 3):
    global ai_client, indice_chave
    total = len(chunks)
    i = 0
    tentativas = 0
    while i < total:
        lote = chunks[i:i + batch_size]
        textos = [item["conteudo_embedding"] for item in lote]

        try:
            response = obter_cliente_gemini_ingestao().models.embed_content(
                model=DEFAULT_GEMINI_EMBEDDING_MODEL,
                contents=textos,
                config=types.EmbedContentConfig(output_dimensionality=768)
            )
            for item, emb in zip(lote, response.embeddings):
                item["embedding"] = emb.values

            obter_supabase_ingestao().table("artigos_lei").upsert(lote, on_conflict="chunk_id").execute()
            print(f"   -> {min(i + batch_size, total)}/{total} artigos sincronizados.")
            i += batch_size
            tentativas = 0
            time.sleep(13)  # Mantém abaixo de 100 req/min no Free Tier
        except Exception as e:
            erro_str = str(e)
            print(f"   [Detalhe do erro]: {erro_str[:220]}")
            if "429" in erro_str or "RESOURCE_EXHAUSTED" in erro_str:
                chaves = obter_chaves_ingestao()
                if indice_chave + 1 < len(chaves):
                    indice_chave += 1
                    ai_client = genai.Client(api_key=chaves[indice_chave])
                    print(f"\n[Trocando Chave] Alternando para GEMINI_API_KEY_{indice_chave + 1}...")
                    continue
                if "PerDay" in erro_str or "requests per day" in erro_str.lower():
                    raise CotaDiariaEmbeddingsEsgotada(
                        "O Google Gemini atingiu a cota diária de embeddings. "
                        "Os lotes anteriores foram salvos no Supabase; execute a ingestão "
                        "novamente após a renovação da cota. Os artigos já sincronizados "
                        "serão ignorados."
                    ) from e
            tentativas += 1
            if tentativas >= max_retries:
                raise RuntimeError(
                    f"Falha persistente ao sincronizar o lote {i} após {max_retries} tentativas: {erro_str[:220]}"
                ) from e
            print(f"   [Aviso] Tentativa {tentativas}/{max_retries}. Aguardando 60s para retomar lote {i}...")
            time.sleep(60)

if __name__ == "__main__":
    try:
        sessao = criar_sessao_http()

        for lei in CATALOGO_LEIS:
            print(f"\nVerificando: {lei['diploma']} ({lei['numero_lei']})...")
            existentes = buscar_artigos_existentes(lei["numero_lei"])

            url_completa = HOST_PLANALTO + lei["caminho"]
            texto = baixar_e_limpar_html(sessao, url_completa)
            todos_artigos = fatiar_por_artigos(texto, lei["diploma"], lei["numero_lei"], lei["areas"])
            if not todos_artigos:
                raise RuntimeError(f"Nenhum artigo foi extraído de {lei['diploma']}; ingestão interrompida.")

            pendentes, novos, atualizados = preparar_artigos_pendentes(
                todos_artigos,
                existentes,
            )
            print(
                f"Total extraído: {len(todos_artigos)} | Já no banco: {len(existentes)} "
                f"| Novos: {novos} | Atualizados: {atualizados} "
                f"| Pendentes: {len(pendentes)}"
            )

            if pendentes:
                gerar_embeddings_e_salvar(pendentes)
            else:
                print("   -> Nada novo a ingerir para esta lei.")

        for fonte in CATALOGO_SUMULAS:
            print(f"\nVerificando súmulas: {fonte['diploma']} ({fonte['numero_lei']})...")
            try:
                existentes = buscar_artigos_existentes(fonte["numero_lei"])
                texto_sumulas = baixar_e_limpar_html(sessao, fonte["url"])
                todas_sumulas = fatiar_sumulas(
                    texto_sumulas,
                    fonte["diploma"],
                    fonte["numero_lei"],
                    fonte["areas"],
                )
                if not todas_sumulas:
                    print(f"   [Aviso] Nenhuma súmula extraída de {fonte['diploma']}; verifique o layout do portal.")
                    continue
                pendentes, novos, atualizados = preparar_artigos_pendentes(
                    todas_sumulas,
                    existentes,
                )
                print(
                    f"Total extraído: {len(todas_sumulas)} | Já no banco: {len(existentes)} "
                    f"| Novos: {novos} | Atualizados: {atualizados} "
                    f"| Pendentes: {len(pendentes)}"
                )
                if pendentes:
                    gerar_embeddings_e_salvar(pendentes)
                else:
                    print("   -> Nada novo a ingerir para esta fonte de súmulas.")
            except CotaDiariaEmbeddingsEsgotada:
                raise
            except Exception as erro_sumula:
                print(f"   [Aviso] Falha ao sincronizar {fonte['diploma']}: {erro_sumula}")

        print("\nCatálogo completo sincronizado com o Supabase!")
    except CotaDiariaEmbeddingsEsgotada as erro:
        print(f"\n[Ingestão pausada] {erro}")
        raise SystemExit(1) from None