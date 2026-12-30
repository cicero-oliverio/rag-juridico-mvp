import unittest

from verificador_citacoes import (
    extrair_citacoes_artigos,
    normalizar_numero_artigo,
    verificar_citacoes,
)


class TestVerificadorCitacoes(unittest.TestCase):
    def test_normalizar_numero_artigo(self):
        self.assertEqual(normalizar_numero_artigo("1º"), "1")
        self.assertEqual(normalizar_numero_artigo("Art. 1°"), "1")
        self.assertEqual(normalizar_numero_artigo("1o"), "1")
        self.assertEqual(normalizar_numero_artigo("1.694"), "1694")
        self.assertEqual(normalizar_numero_artigo("10-A"), "10-a")

    def test_extrair_citacoes_unicas_e_em_lista_com_deduplicacao(self):
        texto = (
            "Nos termos do art. 18 do CDC e dos arts. 49, 10-A e 1.694, "
            "bem como do artigo 18 novamente e Art. 1º."
        )
        citacoes = extrair_citacoes_artigos(texto)
        self.assertEqual(
            citacoes,
            ["Art. 18", "Art. 49", "Art. 10-A", "Art. 1.694", "Art. 1º"],
        )

    def test_verificar_citacoes_separa_confirmadas_e_nao_confirmadas(self):
        texto = "Aplica-se o art. 18 e o art. 49, além do suposto art. 999."
        artigos = [
            {"diploma": "CDC", "artigo": "18"},
            {"diploma": "CDC", "artigo": "49º"},
        ]
        resultado = verificar_citacoes(texto, artigos)

        self.assertEqual(resultado["total"], 3)
        self.assertEqual(
            [item["citacao"] for item in resultado["confirmadas"]],
            ["Art. 18", "Art. 49"],
        )
        self.assertEqual(
            [item["citacao"] for item in resultado["nao_confirmadas"]],
            ["Art. 999"],
        )

    def test_verificar_citacoes_sem_citacoes(self):
        resultado = verificar_citacoes("Texto sem referência legal.", [])
        self.assertEqual(
            resultado,
            {"confirmadas": [], "nao_confirmadas": [], "total": 0},
        )


if __name__ == "__main__":
    unittest.main()
