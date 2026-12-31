import difflib
from typing import Any


def comparar_textos(texto_v1: str, texto_v2: str) -> dict[str, Any]:
    linhas_v1 = (texto_v1 or "").splitlines()
    linhas_v2 = (texto_v2 or "").splitlines()

    identicos = linhas_v1 == linhas_v2
    similaridade = difflib.SequenceMatcher(None, "\n".join(linhas_v1), "\n".join(linhas_v2)).ratio()

    unified = "\n".join(
        difflib.unified_diff(
            linhas_v1,
            linhas_v2,
            fromfile="contrato_v1",
            tofile="contrato_v2",
            lineterm="",
            n=2,
        )
    )

    adicionadas = 0
    removidas = 0
    inalteradas = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, linhas_v1, linhas_v2).get_opcodes():
        if tag == "equal":
            inalteradas += i2 - i1
        elif tag == "insert":
            adicionadas += j2 - j1
        elif tag == "delete":
            removidas += i2 - i1
        elif tag == "replace":
            removidas += i2 - i1
            adicionadas += j2 - j1

    return {
        "unified_diff": unified,
        "adicionadas": adicionadas,
        "removidas": removidas,
        "inalteradas": inalteradas,
        "similaridade": similaridade,
        "identicos": identicos,
    }


def formatar_diff_para_auditoria(
    resultado_diff: dict[str, Any], rotulo_v1: str = "v1", rotulo_v2: str = "v2"
) -> str:
    return (
        f"COMPARAÇÃO ENTRE VERSÕES ({rotulo_v1} -> {rotulo_v2})\n"
        f"Similaridade: {resultado_diff['similaridade'] * 100:.1f}% | "
        f"Adições: {resultado_diff['adicionadas']} linha(s) | "
        f"Remoções: {resultado_diff['removidas']} linha(s)\n\n"
        f"ALTERAÇÕES IDENTIFICADAS (UNIFIED DIFF):\n"
        f"{resultado_diff['unified_diff']}"
    )
