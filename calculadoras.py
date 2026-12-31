from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import requests


SERIES_BCB: dict[str, int] = {
    "IPCA": 433,
    "INPC": 188,
    "IGP-M": 189,
    "SELIC (mensal)": 4390,
    "TR": 226,
}

URL_SGS_BCB = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.{codigo}/dados"


def _calcular_pascoa(ano: int) -> date:
    """Algoritmo gregoriano anônimo (Meeus/Jones/Butcher)."""
    a = ano % 19
    b = ano // 100
    c = ano % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l_valor = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_valor) // 451
    mes = (h + l_valor - 7 * m + 114) // 31
    dia = ((h + l_valor - 7 * m + 114) % 31) + 1
    return date(ano, mes, dia)


def feriados_nacionais(ano: int) -> set[date]:
    pascoa = _calcular_pascoa(ano)
    fixos = {
        date(ano, 1, 1),   # Confraternização Universal
        date(ano, 4, 21),  # Tiradentes
        date(ano, 5, 1),   # Dia do Trabalho
        date(ano, 9, 7),   # Independência
        date(ano, 10, 12), # Nossa Senhora Aparecida
        date(ano, 11, 2),  # Finados
        date(ano, 11, 15), # Proclamação da República
        date(ano, 11, 20), # Consciência Negra (Lei 14.759/2023)
        date(ano, 12, 25), # Natal
    }
    moveis = {
        pascoa - timedelta(days=48),  # Segunda de Carnaval
        pascoa - timedelta(days=47),  # Terça de Carnaval
        pascoa - timedelta(days=2),   # Sexta-feira Santa
        pascoa + timedelta(days=60),  # Corpus Christi
    }
    return fixos | moveis


def _eh_dia_util(dia: date, feriados: set[date]) -> bool:
    return dia.weekday() < 5 and dia not in feriados


def calcular_prazo_processual(
    data_inicio: date,
    dias: int,
    modo: str = "uteis",
    feriados_extras: set[date] | None = None,
) -> dict[str, Any]:
    if dias < 1:
        raise ValueError("O prazo deve ter pelo menos 1 dia.")
    if modo not in {"uteis", "corridos"}:
        raise ValueError("Modo inválido. Use 'uteis' ou 'corridos'.")

    extras = set(feriados_extras or set())
    feriados_cache: dict[int, set[date]] = {}

    def obter_feriados(ano: int) -> set[date]:
        if ano not in feriados_cache:
            feriados_cache[ano] = feriados_nacionais(ano) | extras
        return feriados_cache[ano]

    # CPC art. 224: exclui o dia do começo e inicia no primeiro dia útil seguinte.
    atual = data_inicio + timedelta(days=1)
    while not _eh_dia_util(atual, obter_feriados(atual.year)):
        atual += timedelta(days=1)
    primeiro_dia = atual

    dias_pulados: list[date] = []
    if modo == "uteis":
        contados = 1
        while contados < dias:
            atual += timedelta(days=1)
            if _eh_dia_util(atual, obter_feriados(atual.year)):
                contados += 1
            else:
                dias_pulados.append(atual)
    else:
        atual = primeiro_dia + timedelta(days=dias - 1)
        while not _eh_dia_util(atual, obter_feriados(atual.year)):
            dias_pulados.append(atual)
            atual += timedelta(days=1)

    return {
        "data_inicio": data_inicio,
        "primeiro_dia": primeiro_dia,
        "data_final": atual,
        "dias": dias,
        "modo": modo,
        "dias_nao_uteis_pulados": len(dias_pulados),
    }


def consultar_serie_bcb(
    codigo_serie: int,
    data_inicio: date,
    data_fim: date,
    timeout: int = 20,
) -> list[dict[str, Any]]:
    if data_inicio > data_fim:
        raise ValueError("A data inicial deve ser anterior ou igual à data final.")

    url = URL_SGS_BCB.format(codigo=codigo_serie)
    params = {
        "formato": "json",
        "dataInicial": data_inicio.strftime("%d/%m/%Y"),
        "dataFinal": data_fim.strftime("%d/%m/%Y"),
    }
    resp = requests.get(url, params=params, timeout=timeout)
    resp.raise_for_status()
    dados = resp.json()
    if not isinstance(dados, list):
        raise RuntimeError("Resposta inesperada da API do Banco Central.")
    return dados


def calcular_correcao_monetaria(
    valor_inicial: float,
    indices_mensais: list[dict[str, Any]],
    juros_mensal_pct: float = 0.0,
) -> dict[str, Any]:
    if valor_inicial < 0:
        raise ValueError("O valor inicial não pode ser negativo.")
    if juros_mensal_pct < 0:
        raise ValueError("A taxa de juros mensal não pode ser negativa.")

    fator = 1.0
    detalhes = []
    for item in indices_mensais:
        bruto = str(item.get("valor", "0")).replace(",", ".")
        try:
            taxa_pct = float(bruto)
        except ValueError:
            continue
        fator *= 1.0 + (taxa_pct / 100.0)
        detalhes.append({
            "Competência": item.get("data", ""),
            "Índice (%)": round(taxa_pct, 4),
            "Fator acumulado": round(fator, 6),
        })

    meses = len(detalhes)
    valor_corrigido = valor_inicial * fator
    correcao = valor_corrigido - valor_inicial
    juros = valor_corrigido * (juros_mensal_pct / 100.0) * meses
    total = valor_corrigido + juros

    return {
        "valor_inicial": round(valor_inicial, 2),
        "valor_corrigido": round(valor_corrigido, 2),
        "correcao": round(correcao, 2),
        "juros": round(juros, 2),
        "valor_total": round(total, 2),
        "fator_acumulado": fator,
        "variacao_pct": (fator - 1.0) * 100.0,
        "meses": meses,
        "detalhes": detalhes,
    }
