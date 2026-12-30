from __future__ import annotations

import re
import time
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from bs4 import BeautifulSoup


URL_CONSULTA_TJSP = "https://esaj.tjsp.jus.br/cpopg/open.do"
HOST_ESAJ_TJSP = "esaj.tjsp.jus.br"
MAX_GET_ATTEMPTS = 3


def _get_com_tentativas(
    session: requests.Session,
    url: str,
    timeout: tuple[int, int] | int,
    params: list[tuple[str, str]] | None = None,
) -> requests.Response:
    for tentativa in range(MAX_GET_ATTEMPTS):
        try:
            return session.get(url, params=params, timeout=timeout)
        except (
            requests.exceptions.ConnectionError,
            requests.exceptions.Timeout,
        ) as erro:
            if tentativa == MAX_GET_ATTEMPTS - 1:
                raise RuntimeError(
                    "Não foi possível estabelecer uma conexão HTTPS com o e-SAJ "
                    f"após {MAX_GET_ATTEMPTS} tentativas. Tente novamente ou use o "
                    "portal oficial; a validação do certificado permanece ativa."
                ) from erro
            time.sleep(0.4 * (2 ** tentativa))
    raise RuntimeError("A consulta ao e-SAJ terminou sem resposta.")


def _normalizar_numero_cnj(numero: str) -> tuple[str, str]:
    digitos = re.sub(r"\D+", "", numero or "")
    if len(digitos) != 20:
        raise ValueError(
            "Informe o número CNJ completo com 20 dígitos "
            "(ex.: 0000000-00.0000.8.26.0001)."
        )
    if digitos[13:16] != "826":
        raise ValueError("A consulta de partes pelo e-SAJ está disponível apenas para processos do TJSP.")
    numero_formatado = (
        f"{digitos[:7]}-{digitos[7:9]}.{digitos[9:13]}."
        f"{digitos[13]}.{digitos[14:16]}.{digitos[16:]}"
    )
    return digitos, numero_formatado


def _extrair_partes(html: str) -> list[dict[str, object]]:
    soup = BeautifulSoup(html, "html.parser")
    tabela = soup.find(id="tableTodasPartes") or soup.find(id="tablePartesPrincipais")
    if tabela is None:
        raise RuntimeError(
            "O e-SAJ não retornou os dados das partes. Verifique se o processo é público "
            "ou tente novamente mais tarde."
        )

    partes = []
    identificadores = set()
    for linha in tabela.select("tr"):
        celula_papel = linha.select_one("td.label")
        celula_dados = linha.select_one("td.nomeParteEAdvogado")
        if celula_papel is None or celula_dados is None:
            continue

        papel = " ".join(celula_papel.get_text(" ", strip=True).split())
        linhas_dados = [
            " ".join(item.split())
            for item in celula_dados.get_text("\n", strip=True).splitlines()
            if item.strip()
        ]
        if not papel or not linhas_dados:
            continue

        nome = linhas_dados[0]
        identificador = (papel.casefold(), nome.casefold())
        if identificador in identificadores:
            continue
        identificadores.add(identificador)

        detalhes = []
        indice = 1
        while indice < len(linhas_dados):
            linha_detalhe = linhas_dados[indice]
            rotulo, separador, valor = linha_detalhe.partition(":")
            if separador:
                valor = valor.strip()
                if not valor and indice + 1 < len(linhas_dados):
                    indice += 1
                    valor = linhas_dados[indice]
                detalhes.append({"tipo": rotulo.strip(), "nome": valor})
            else:
                detalhes.append({"tipo": "Informação", "nome": linha_detalhe})
            indice += 1

        partes.append({
            "papel": papel,
            "nome": nome,
            "detalhes": detalhes,
        })

    if not partes:
        raise RuntimeError("O e-SAJ retornou a página, mas não foi possível ler as partes.")
    return partes


def consultar_partes_tjsp_esaj(
    numero_cnj: str,
    timeout: tuple[int, int] | int = (10, 30),
) -> dict[str, object]:
    digitos, numero_formatado = _normalizar_numero_cnj(numero_cnj)

    with requests.Session() as session:
        session.headers.update({
            "Accept-Language": "pt-BR,pt;q=0.9",
            "User-Agent": "Mozilla/5.0 (compatible; LexRAG/1.0)",
        })
        pagina_formulario = _get_com_tentativas(
            session,
            URL_CONSULTA_TJSP,
            timeout,
        )
        pagina_formulario.raise_for_status()
        soup = BeautifulSoup(pagina_formulario.text, "html.parser")
        formulario = next(
            (
                form for form in soup.find_all("form")
                if "search.do" in (form.get("action") or "")
            ),
            None,
        )
        if formulario is None:
            raise RuntimeError("Não foi possível localizar a busca pública de processos do TJSP.")

        url_busca = urljoin(pagina_formulario.url, formulario.get("action") or "")
        if urlparse(url_busca).hostname != HOST_ESAJ_TJSP:
            raise RuntimeError("O formulário do e-SAJ apontou para um endereço inesperado.")

        parte_numero = f"{digitos[:7]}-{digitos[7:9]}.{digitos[9:13]}"
        parametros = [
            ("conversationId", ""),
            ("cbPesquisa", "NUMPROC"),
            ("numeroDigitoAnoUnificado", parte_numero),
            ("foroNumeroUnificado", digitos[16:]),
            ("dadosConsulta.valorConsultaNuUnificado", numero_formatado),
            ("dadosConsulta.valorConsultaNuUnificado", "UNIFICADO"),
            ("dadosConsulta.tipoNuProcesso", "UNIFICADO"),
            ("dadosConsulta.valorConsulta", numero_formatado),
            ("cdForo", "-1"),
        ]
        resposta = _get_com_tentativas(
            session,
            url_busca,
            timeout,
            params=parametros,
        )
        resposta.raise_for_status()
        if urlparse(resposta.url).hostname != HOST_ESAJ_TJSP:
            raise RuntimeError("A consulta do e-SAJ redirecionou para um endereço inesperado.")
        numero_retorno = parse_qs(urlparse(resposta.url).query).get(
            "processo.numero", [""]
        )[0]
        if numero_retorno != numero_formatado:
            raise RuntimeError("O e-SAJ não confirmou o número CNJ consultado.")

    partes = _extrair_partes(resposta.text)
    return {
        "numero_cnj": numero_formatado,
        "numero_digitos": digitos,
        "partes": partes,
        "url_fonte": resposta.url,
    }
