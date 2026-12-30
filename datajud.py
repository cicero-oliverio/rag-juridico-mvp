from __future__ import annotations

import os
import re
import requests


URL_BASE_DATAJUD = "https://api-publica.datajud.cnj.jus.br"

TRIBUNAIS_ESTADUAIS: dict[str, str] = {
    "01": "api_publica_tjac",
    "02": "api_publica_tjal",
    "03": "api_publica_tjap",
    "04": "api_publica_tjam",
    "05": "api_publica_tjba",
    "06": "api_publica_tjce",
    "07": "api_publica_tjdft",
    "08": "api_publica_tjes",
    "09": "api_publica_tjgo",
    "10": "api_publica_tjma",
    "11": "api_publica_tjmt",
    "12": "api_publica_tjms",
    "13": "api_publica_tjmg",
    "14": "api_publica_tjpa",
    "15": "api_publica_tjpb",
    "16": "api_publica_tjpr",
    "17": "api_publica_tjpe",
    "18": "api_publica_tjpi",
    "19": "api_publica_tjrj",
    "20": "api_publica_tjrn",
    "21": "api_publica_tjrs",
    "22": "api_publica_tjro",
    "23": "api_publica_tjrr",
    "24": "api_publica_tjsc",
    "25": "api_publica_tjse",
    "26": "api_publica_tjsp",
    "27": "api_publica_tjto",
}

TRIBUNAIS_SUPERIORES: dict[str, str] = {
    "STJ": "api_publica_stj",
    "TST": "api_publica_tst",
    "TSE": "api_publica_tse",
    "STM": "api_publica_stm",
}


def normalizar_numero_cnj(numero: str) -> str:
    digitos = re.sub(r"\D+", "", numero or "")
    if len(digitos) != 20:
        raise ValueError(
            "Número CNJ inválido. Informe os 20 dígitos (ex.: 0000000-00.0000.8.26.0001)."
        )
    return digitos


def formatar_numero_cnj(numero_limpo: str) -> str:
    d = normalizar_numero_cnj(numero_limpo)
    return f"{d[0:7]}-{d[7:9]}.{d[9:13]}.{d[13]}.{d[14:16]}.{d[16:20]}"


def identificar_alias_tribunal(numero_cnj: str) -> str | None:
    d = normalizar_numero_cnj(numero_cnj)
    justica = d[13]
    tribunal = d[14:16]
    if justica == "8":
        return TRIBUNAIS_ESTADUAIS.get(tribunal)
    if justica == "4" and tribunal in {"01", "02", "03", "04", "05", "06"}:
        return f"api_publica_trf{int(tribunal)}"
    if justica == "5":
        num_trt = int(tribunal)
        if 1 <= num_trt <= 24:
            return f"api_publica_trt{num_trt}"
    return None


def _limpar_api_key(valor: str) -> str:
    limpa = (valor or "").strip()
    limpa = re.sub(r"^Authorization\s*:\s*", "", limpa, flags=re.IGNORECASE).strip()
    limpa = re.sub(r"^APIKey\s+", "", limpa, flags=re.IGNORECASE).strip()
    return limpa


def parsear_resposta_datajud(dados: dict, numero_cnj: str, alias_tribunal: str) -> dict:
    digitos = normalizar_numero_cnj(numero_cnj)
    hits = ((dados.get("hits") or {}).get("hits")) or []
    if not hits:
        return {
            "encontrado": False,
            "numero_cnj": formatar_numero_cnj(digitos),
            "tribunal_alias": alias_tribunal,
            "movimentos": [],
        }

    fonte = hits[0].get("_source") or {}
    movimentos = sorted(
        fonte.get("movimentos") or [],
        key=lambda m: str(m.get("dataHora") or ""),
        reverse=True,
    )
    assuntos = [a.get("nome") for a in (fonte.get("assuntos") or []) if isinstance(a, dict) and a.get("nome")]
    return {
        "encontrado": True,
        "numero_cnj": formatar_numero_cnj(digitos),
        "tribunal": fonte.get("tribunal") or alias_tribunal.replace("api_publica_", "").upper(),
        "tribunal_alias": alias_tribunal,
        "classe": (fonte.get("classe") or {}).get("nome") or "Não informada",
        "orgao_julgador": (fonte.get("orgaoJulgador") or {}).get("nome") or "Não informado",
        "grau": fonte.get("grau") or "Não informado",
        "data_ajuizamento": str(fonte.get("dataAjuizamento") or "")[:10] or "Não informada",
        "ultima_atualizacao": str(fonte.get("dataHoraUltimaAtualizacao") or "")[:19].replace("T", " "),
        "assuntos": assuntos,
        "movimentos": [
            {
                "Data": str(m.get("dataHora") or "")[:19].replace("T", " "),
                "Código": m.get("codigo", ""),
                "Movimento": m.get("nome", ""),
            }
            for m in movimentos[:50]
        ],
    }


def consultar_processo_datajud(
    numero_cnj: str,
    api_key: str | None = None,
    alias_tribunal: str | None = None,
    timeout: tuple[int, int] | int = (10, 45),
) -> dict:
    chave = _limpar_api_key(api_key or os.getenv("DATAJUD_API_KEY") or "")
    if not chave:
        raise ValueError(
            "Variável DATAJUD_API_KEY não configurada. Gere a chave pública gratuita "
            "no portal do CNJ (DataJud) e adicione ao .env."
        )

    digitos = normalizar_numero_cnj(numero_cnj)
    alias = alias_tribunal or identificar_alias_tribunal(digitos)
    if not alias:
        raise ValueError(
            "Não foi possível identificar automaticamente o tribunal pelo número CNJ. "
            "Selecione o tribunal manualmente."
        )

    url = f"{URL_BASE_DATAJUD}/{alias}/_search"
    headers = {
        "Authorization": f"APIKey {chave}",
        "Content-Type": "application/json",
        "User-Agent": "LexRAG/1.0",
    }
    payload = {
        "size": 5,
        "query": {
            "match": {
                "numeroProcesso": digitos,
            }
        },
    }

    resp = requests.post(url, json=payload, headers=headers, timeout=timeout)
    resp.raise_for_status()
    return parsear_resposta_datajud(resp.json(), digitos, alias)
