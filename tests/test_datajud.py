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

    def test_consultar_processo_datajud_extrai_todos_campos_e_multiplas_instancias(self):
        resposta = Mock()
        resposta.json.return_value = {
            "hits": {
                "hits": [
                    {
                        "_source": {
                            "id": "TJSP_G1_1",
                            "tribunal": "TJSP",
                            "sistema": {"codigo": 3, "nome": "SAJ"},
                            "formato": {"codigo": 1, "nome": "Eletrônico"},
                            "nivelSigilo": 0,
                            "classe": {"codigo": 7, "nome": "Procedimento Comum Cível"},
                            "orgaoJulgador": {"codigo": 100, "nome": "1ª Vara", "codigoMunicipioIBGE": 3550308},
                            "grau": "G1",
                            "dataAjuizamento": "2025-01-10T00:00:00.000Z",
                            "dataHoraUltimaAtualizacao": "2025-02-01T10:30:00.000Z",
                            "assuntos": [{"codigo": 10433, "nome": "Indenização por Dano Moral"}],
                            "movimentos": [
                                {
                                    "dataHora": "2025-02-01T09:00:00Z",
                                    "codigo": 51,
                                    "nome": "Conclusão",
                                    "complementosTabelados": [{"descricao": "tipo_de_conclusao", "nome": "para sentença"}],
                                    "orgaoJulgador": {"nome": "1ª Vara"},
                                }
                            ],
                        }
                    },
                    {
                        "_source": {
                            "id": "TJSP_G2_2",
                            "tribunal": "TJSP",
                            "grau": "G2",
                            "orgaoJulgador": {"nome": "10ª Câmara"},
                            "movimentos": [],
                        }
                    },
                ]
            }
        }
        with patch("datajud.requests.post", return_value=resposta):
            res = consultar_processo_datajud("0000000-00.2025.8.26.0001", api_key="chave-teste")

        self.assertEqual(len(res["instancias"]), 2)
        self.assertEqual(res["sistema"], "SAJ")
        self.assertEqual(res["sistema_codigo"], 3)
        self.assertEqual(res["formato"], "Eletrônico")
        self.assertEqual(res["orgao_ibge"], 3550308)
        self.assertEqual(res["assuntos_detalhados"][0]["codigo"], 10433)
        self.assertIn("tipo_de_conclusao: para sentença", res["movimentos"][0]["Complementos"])
        self.assertEqual(res["instancias"][1]["grau"], "G2")
        self.assertIn("raw", res)


if __name__ == "__main__":
    unittest.main()
