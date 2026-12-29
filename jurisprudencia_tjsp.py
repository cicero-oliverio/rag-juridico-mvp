from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import re
import time
import unicodedata
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from bs4.element import Tag
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry


URL_BANCO_SENTENCAS = "https://esaj.tjsp.jus.br/cjpg/"
MAX_PAGES_PER_SEARCH = 5
MAX_IMPORTED_HTML_SIZE_BYTES = 10 * 1024 * 1024
# The portal counts both dates; a 365-day difference is rejected as over one year.
MAX_PERIOD_DAYS = 364
MIN_GROUP_SAMPLE = 20


@dataclass(frozen=True)
class DecisaoTjsp:
    classe: str
    assunto: str
    magistrado: str
    comarca: str
    foro: str
    vara: str
    data_disponibilizacao: str
    resultado: str
    regra_classificacao: str


def validar_periodo(data_inicio: date, data_fim: date) -> None:
    if data_inicio > data_fim:
        raise ValueError("A data inicial deve ser anterior ou igual à data final.")
    if (data_fim - data_inicio).days > MAX_PERIOD_DAYS:
        raise ValueError("O TJSP permite consultas com intervalo máximo de um ano.")


def _normalizar(texto: str) -> str:
    normalizado = unicodedata.normalize("NFKD", texto)
    return "".join(char for char in normalizado if not unicodedata.combining(char)).casefold()


def classificar_resultado(texto_decisao: str) -> tuple[str, str]:
    trecho_final = _normalizar(texto_decisao[-3000:])
    padroes = (
        (
            "Parcialmente procedente",
            "procedencia parcial",
            r"\b(?:julgo\s+)?(?:parcialmente\s+procedente|procedente\s+em\s+parte)\b",
        ),
        (
            "Improcedente",
            "improcedencia",
            r"\b(?:julgo\s+)?improcedentes?\b|\bpedido[s]?\s+improcedente[s]?\b",
        ),
        (
            "Procedente",
            "procedencia",
            r"\b(?:julgo\s+)?procedentes?\b|\bpedido[s]?\s+procedente[s]?\b",
        ),
        (
            "Acordo homologado",
            "homologacao de acordo",
            r"\bhomologo\s+(?:o\s+)?acordo\b|\bhomologacao\s+do\s+acordo\b",
        ),
        (
            "Extinto",
            "extincao do processo",
            r"\b(?:julgo\s+)?extinto\s+o\s+processo\b|\bextingo\s+o\s+processo\b",
        ),
    )
    ocorrencias = [
        (match.end(), -prioridade, match.start(), resultado, regra)
        for prioridade, (resultado, regra, padrao) in enumerate(padroes)
        for match in re.finditer(padrao, trecho_final)
    ]
    if not ocorrencias:
        return "Não identificado", ""
    _, _, _, resultado, regra = max(ocorrencias)
    return resultado, regra


def _extrair_valor_rotulado(linha: str) -> tuple[str, str]:
    texto = " ".join(linha.split())
    rotulo, separador, valor = texto.partition(":")
    if not separador:
        return "", texto
    return _normalizar(rotulo.strip()), valor.strip()


def _parsear_registro(linha_registro: Tag) -> DecisaoTjsp | None:
    tabela = linha_registro.find("table")
    if tabela is None:
        return None

    linhas = tabela.find_all("tr")
    if len(linhas) < 8:
        return None

    campos = {}
    for linha in linhas[:-1]:
        rotulo, valor = _extrair_valor_rotulado(linha.get_text(" ", strip=True))
        if rotulo:
            campos[rotulo] = valor

    texto_decisao = linhas[-1].get_text(" ", strip=True)
    resultado, regra = classificar_resultado(texto_decisao)
    return DecisaoTjsp(
        classe=campos.get("classe", ""),
        assunto=campos.get("assunto", ""),
        magistrado=campos.get("magistrado", ""),
        comarca=campos.get("comarca", ""),
        foro=campos.get("foro", ""),
        vara=campos.get("vara", ""),
        data_disponibilizacao=campos.get("data de disponibilizacao", ""),
        resultado=resultado,
        regra_classificacao=regra,
    )


def parsear_decisoes(html: str | bytes) -> list[DecisaoTjsp]:
    soup = BeautifulSoup(html, "html.parser")
    container = soup.find(id="divDadosResultado")
    if container is None:
        texto_pagina = _normalizar(soup.get_text(" ", strip=True))
        if "nao foi encontrado nenhum resultado correspondente a busca realizada" in texto_pagina:
            return []
        raise RuntimeError("O portal do TJSP mudou a estrutura da página de resultados.")

    decisoes = []
    for linha in container.select("tr.fundocinza1"):
        decisao = _parsear_registro(linha)
        if decisao is None:
            raise RuntimeError("O portal do TJSP mudou a estrutura de um resultado.")
        decisoes.append(decisao)
    return decisoes


def importar_paginas_salvas(paginas_html: list[bytes]) -> list[DecisaoTjsp]:
    if not paginas_html:
        raise ValueError("Selecione ao menos uma página HTML do TJSP.")
    if len(paginas_html) > MAX_PAGES_PER_SEARCH:
        raise ValueError(f"É possível importar no máximo {MAX_PAGES_PER_SEARCH} páginas.")

    decisoes = []
    for conteudo in paginas_html:
        if len(conteudo) > MAX_IMPORTED_HTML_SIZE_BYTES:
            raise ValueError("Cada arquivo HTML deve ter no máximo 10 MB.")
        decisoes.extend(parsear_decisoes(conteudo))
    return decisoes


def _paginas_disponiveis(html: str) -> list[int]:
    soup = BeautifulSoup(html, "html.parser")
    paginas = set()
    for ancora in soup.select(".trocaDePagina a[name]"):
        try:
            paginas.add(int(ancora["name"]))
        except (KeyError, ValueError):
            continue
    return sorted(paginas)


def _criar_sessao_tjsp() -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=2,
        connect=2,
        read=2,
        status=1,
        backoff_factor=0.3,
        status_forcelist=(502, 503, 504),
        allowed_methods=frozenset({"GET"}),
        respect_retry_after_header=False,
        raise_on_status=False,
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers.update({
        "Accept-Language": "pt-BR,pt;q=0.9",
        "User-Agent": "LexRAG internal research prototype",
    })
    return session


def pesquisar_sentencas_tjsp(
    tema: str,
    data_inicio: date,
    data_fim: date,
    paginas: int = 3,
) -> list[DecisaoTjsp]:
    tema = tema.strip()
    if not tema:
        raise ValueError("Informe o tema da pesquisa.")
    validar_periodo(data_inicio, data_fim)
    if not 1 <= paginas <= MAX_PAGES_PER_SEARCH:
        raise ValueError(f"Selecione de 1 a {MAX_PAGES_PER_SEARCH} páginas.")

    with _criar_sessao_tjsp() as session:
        formulario_resposta = session.get(URL_BANCO_SENTENCAS, timeout=(10, 30))
        formulario_resposta.raise_for_status()
        formulario_soup = BeautifulSoup(formulario_resposta.text, "html.parser")
        formulario = formulario_soup.find("form")
        if formulario is None:
            raise RuntimeError("Não foi possível localizar o formulário público do TJSP.")

        payload = {}
        for campo in formulario.select("input[name], select[name], textarea[name]"):
            tipo = (campo.get("type") or "").casefold()
            if tipo in {"submit", "button", "image", "file", "reset"}:
                continue
            if tipo in {"radio", "checkbox"} and not campo.has_attr("checked"):
                continue
            payload[campo["name"]] = campo.get("value", "")

        if "dadosConsulta.pesquisaLivre" not in payload:
            raise RuntimeError("O formulário público do TJSP mudou; pesquisa interrompida.")

        payload.update({
            "dadosConsulta.pesquisaLivre": tema,
            "dadosConsulta.dtInicio": data_inicio.strftime("%d/%m/%Y"),
            "dadosConsulta.dtFim": data_fim.strftime("%d/%m/%Y"),
            "dadosConsulta.ordenacao": "DESC",
            "pbSubmit": "Consultar",
        })
        url_pesquisa = urljoin(formulario_resposta.url, formulario.get("action") or "")
        resposta = session.post(url_pesquisa, data=payload, timeout=(10, 45))
        resposta.raise_for_status()

        texto_resposta = BeautifulSoup(resposta.text, "html.parser").get_text(" ", strip=True)
        if "no maximo 1 ano" in _normalizar(texto_resposta):
            raise ValueError("O TJSP permite consultas com intervalo máximo de um ano.")

        decisoes = parsear_decisoes(resposta.text)
        paginas_existentes = _paginas_disponiveis(resposta.text)
        paginas_a_buscar = [
            pagina for pagina in paginas_existentes if 2 <= pagina <= paginas
        ]

        for pagina in paginas_a_buscar:
            time.sleep(0.5)
            url_paginacao = urljoin(resposta.url, "trocarDePagina.do")
            pagina_resposta = session.get(
                url_paginacao,
                params={"pagina": pagina},
                timeout=(10, 45),
            )
            pagina_resposta.raise_for_status()
            decisoes.extend(parsear_decisoes(pagina_resposta.text))

    return decisoes


def resumir_por(decisoes: list[DecisaoTjsp], campo: str) -> list[dict[str, str | int]]:
    agrupamentos = {}
    for decisao in decisoes:
        chave = getattr(decisao, campo).strip() or "Não informado"
        grupo = agrupamentos.setdefault(
            chave,
            {"Total": 0, "Classificáveis": 0, "Procedente": 0,
             "Parcialmente procedente": 0, "Improcedente": 0,
             "Acordo homologado": 0, "Extinto": 0},
        )
        grupo["Total"] += 1
        if decisao.resultado in grupo:
            grupo["Classificáveis"] += 1
            grupo[decisao.resultado] += 1

    resumo = []
    for chave, contagens in agrupamentos.items():
        classificados = contagens["Classificáveis"]
        amostra_suficiente = classificados >= MIN_GROUP_SAMPLE
        amostra = (
            "Percentuais descritivos (sem previsão)"
            if amostra_suficiente
            else f"Amostra insuficiente (<{MIN_GROUP_SAMPLE})"
        )
        percentuais = {
            f"{resultado} %": (
                f"{contagens[resultado] / classificados:.1%}"
                if amostra_suficiente
                else "—"
            )
            for resultado in (
                "Procedente",
                "Parcialmente procedente",
                "Improcedente",
                "Acordo homologado",
                "Extinto",
            )
        }
        resumo.append({
            "Grupo": chave,
            **contagens,
            **percentuais,
            "Leitura": amostra,
        })
    return sorted(resumo, key=lambda item: (-item["Total"], str(item["Grupo"]).casefold()))


def resumir_resultados(decisoes: list[DecisaoTjsp]) -> list[dict[str, str | int]]:
    contagens = {}
    for decisao in decisoes:
        contagens[decisao.resultado] = contagens.get(decisao.resultado, 0) + 1
    classificados = len(decisoes) - contagens.get("Não identificado", 0)
    percentuais_disponiveis = classificados >= MIN_GROUP_SAMPLE
    resultados = []
    for resultado, quantidade in sorted(contagens.items(), key=lambda item: item[0]):
        percentuais = (
            f"{quantidade / classificados:.1%}"
            if percentuais_disponiveis and resultado != "Não identificado"
            else "—"
        )
        resultados.append({
            "Resultado": resultado,
            "Quantidade": quantidade,
            "% dos classificáveis": percentuais,
        })
    return resultados
