import re
from typing import Any

_PADRAO_ARTIGO_UNICO = re.compile(
    r"\b(?:arts?\.?|artigos?)\s+(\d{1,4}(?:\.\d{3})*(?:\s*[º°o])?(?:-[A-Za-z])?)",
    re.IGNORECASE,
)

_PADRAO_ARTS_LISTA = re.compile(
    r"\b(?:arts\.?|artigos)\s+(\d{1,4}(?:\.\d{3})*(?:\s*[º°o])?(?:-[A-Za-z])?"
    r"(?:\s*(?:,|;|e)\s*\d{1,4}(?:\.\d{3})*(?:\s*[º°o])?(?:-[A-Za-z])?)+)",
    re.IGNORECASE,
)

_PADRAO_NUMERO = re.compile(r"\d{1,4}(?:\.\d{3})*(?:\s*[º°o])?(?:-[A-Za-z])?")


def normalizar_numero_artigo(valor: str) -> str:
    limpo = (valor or "").strip()
    limpo = re.sub(r"^(?:arts?\.?|artigos?)\s*", "", limpo, flags=re.IGNORECASE)
    limpo = limpo.replace(".", "")
    limpo = re.sub(r"[\sº°]+", "", limpo)
    limpo = re.sub(r"(?<=\d)o(?=-|$)", "", limpo, flags=re.IGNORECASE)
    return limpo.casefold()


def extrair_citacoes_artigos(texto: str) -> list[str]:
    if not texto:
        return []

    encontrados: list[tuple[int, str]] = []
    vistos: set[str] = set()

    for match in _PADRAO_ARTS_LISTA.finditer(texto):
        inicio_lista = match.start(1)
        for num_match in _PADRAO_NUMERO.finditer(match.group(1)):
            encontrados.append((inicio_lista + num_match.start(), num_match.group(0).strip()))

    for match in _PADRAO_ARTIGO_UNICO.finditer(texto):
        encontrados.append((match.start(1), match.group(1).strip()))

    encontrados.sort(key=lambda item: item[0])

    resultado: list[str] = []
    for _, bruto in encontrados:
        norm = normalizar_numero_artigo(bruto)
        if norm and norm not in vistos:
            vistos.add(norm)
            resultado.append(f"Art. {bruto}")
    return resultado


def verificar_citacoes(
    texto: str, artigos_recuperados: list[dict[str, Any]]
) -> dict[str, Any]:
    indice_base: dict[str, list[str]] = {}
    for art in artigos_recuperados or []:
        art_num = str(art.get("artigo") or "").strip()
        norm = normalizar_numero_artigo(art_num)
        if not norm:
            continue
        diploma = art.get("diploma") or "Diploma não informado"
        rotulo = f"{diploma} — Art. {art_num}"
        lista = indice_base.setdefault(norm, [])
        if rotulo not in lista:
            lista.append(rotulo)

    citacoes = extrair_citacoes_artigos(texto)
    confirmadas = []
    nao_confirmadas = []

    for citacao in citacoes:
        norm = normalizar_numero_artigo(citacao)
        if norm in indice_base:
            confirmadas.append({
                "citacao": citacao,
                "artigo_norm": norm,
                "correspondencias": indice_base[norm],
            })
        else:
            nao_confirmadas.append({
                "citacao": citacao,
                "artigo_norm": norm,
            })

    return {
        "confirmadas": confirmadas,
        "nao_confirmadas": nao_confirmadas,
        "total": len(citacoes),
    }
