import unittest
from unittest.mock import Mock, patch

from datajud import (
    _limpar_api_key,
    consultar_processo_datajud,
    formatar_numero_cnj,
    identificar_alias_tribunal,
    normalizar_numero_cnj,
)


class TestDataJud(unittest.TestCase):
    def test_limpar_api_key_remove_prefixos(self):
        self.assertEqual(_limpar_api_key("Authorization: APIKey abc123=="), "abc123==")
        self.assertEqual(_limpar_api_key("APIKey abc123=="), "abc123==")
        self.assertEqual(_limpar_api_key("  abc123==  "), "abc123==")

    def test_normalizar_e_formatar_numero_cnj(self):
        limpo = normalizar_numero_cnj("1234567-89.2025.8.26.0001")
        self.assertEqual(limpo, "12345678920258260001")
        self.assertEqual(formatar_numero_cnj(limpo), "1234567-89.2025.8.26.0001")

        with self.assertRaises(ValueError):
            normalizar_numero_cnj("12345")

    def test_identificar_alias_tribunal(self):
        self.assertEqual(identificar_alias_tribunal("0000000-00.2025.8.26.0001"), "api_publica_tjsp")
        self.assertEqual(identificar_alias_tribunal("0000000-00.2025.4.03.6100"), "api_publica_trf3")
        self.assertEqual(identificar_alias_tribunal("0000000-00.2025.5.02.0001"), "api_publica_trt2")

    def test_consultar_processo_datajud_sem_chave_falha(self):
        with patch.dict("os.environ", {"DATAJUD_API_KEY": ""}):
            with self.assertRaisesRegex(ValueError, "DATAJUD_API_KEY"):
                consultar_processo_datajud("0000000-00.2025.8.26.0001")

    def test_consultar_processo_datajud_mapeia_resposta(self):
        resposta = Mock()
        resposta.json.return_value = {
            "hits": {
                "hits": [{
                    "_source": {
                        "tribunal": "TJSP",
                        "classe": {"nome": "Procedimento Comum Cível"},
                        "orgaoJulgador": {"nome": "1ª Vara Cível"},
                        "grau": "G1",
                        "dataAjuizamento": "2025-01-10T00:00:00.000Z",
                        "dataHoraUltimaAtualizacao": "2025-02-01T10:30:00.000Z",
                        "assuntos": [{"nome": "Indenização por Dano Moral"}],
                        "movimentos": [
                            {"dataHora": "2025-01-15T12:00:00Z", "codigo": 26, "nome": "Distribuição"},
                            {"dataHora": "2025-02-01T09:00:00Z", "codigo": 193, "nome": "Julgamento"},
                        ],
                    }
                }]
            }
        }
        with patch("datajud.requests.post", return_value=resposta) as post_mock:
            res = consultar_processo_datajud("0000000-00.2025.8.26.0001", api_key="chave-teste")

        self.assertTrue(res["encontrado"])
        self.assertEqual(res["tribunal"], "TJSP")
        self.assertEqual(res["classe"], "Procedimento Comum Cível")
        self.assertEqual(res["movimentos"][0]["Movimento"], "Julgamento")
        self.assertIn("api_publica_tjsp/_search", post_mock.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
