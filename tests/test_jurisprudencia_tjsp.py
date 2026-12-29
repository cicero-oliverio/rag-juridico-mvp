import unittest
from datetime import date, timedelta
from unittest.mock import MagicMock, Mock, patch

from jurisprudencia_tjsp import (
    DecisaoTjsp,
    MAX_IMPORTED_HTML_SIZE_BYTES,
    MAX_PAGES_PER_SEARCH,
    URL_BANCO_SENTENCAS,
    _criar_sessao_tjsp,
    classificar_resultado,
    importar_paginas_salvas,
    parsear_decisoes,
    pesquisar_sentencas_tjsp,
    resumir_por,
    validar_periodo,
)


def _html_resultado(texto_decisao):
    campos = [
        ("Classe", "Procedimento Comum Cível"),
        ("Assunto", "Indenização por dano material"),
        ("Magistrado", "Magistrado de teste"),
        ("Comarca", "Comarca de teste"),
        ("Foro", "Foro de teste"),
        ("Vara", "1ª Vara Cível"),
        ("Data de Disponibilização", "01/02/2025"),
    ]
    linhas = "".join(
        f"<tr><td>{rotulo}: {valor}</td></tr>" for rotulo, valor in campos
    )
    return (
        '<div id="divDadosResultado"><table>'
        '<tr class="fundocinza1"><td><table>'
        f"{linhas}<tr><td>{texto_decisao}</td></tr>"
        "</table></td></tr></table></div>"
    )


class TestJurisprudenciaTjsp(unittest.TestCase):
    def test_parser_extrai_metadados_e_nao_retorna_texto_integral(self):
        decisoes = parsear_decisoes(
            _html_resultado("Ante o exposto, JULGO PROCEDENTE o pedido.")
        )

        self.assertEqual(len(decisoes), 1)
        self.assertEqual(decisoes[0].magistrado, "Magistrado de teste")
        self.assertEqual(decisoes[0].vara, "1ª Vara Cível")
        self.assertEqual(decisoes[0].resultado, "Procedente")
        self.assertNotIn("texto_decisao", decisoes[0].__dataclass_fields__)

    def test_parser_reconhece_resposta_sem_resultados(self):
        decisoes = parsear_decisoes(
            "<div>Não foi encontrado nenhum resultado correspondente à busca realizada.</div>"
        )

        self.assertEqual(decisoes, [])

    def test_parser_detecta_charset_de_html_salvo_em_bytes(self):
        html = (
            '<meta charset="windows-1252">'
            + _html_resultado("JULGO PROCEDENTE o pedido.")
        ).encode("windows-1252")

        decisoes = parsear_decisoes(html)

        self.assertEqual(decisoes[0].assunto, "Indenização por dano material")
        self.assertEqual(decisoes[0].resultado, "Procedente")

    def test_importa_varias_paginas_html_sem_manter_o_conteudo_bruto(self):
        paginas = [
            _html_resultado("JULGO PROCEDENTE o pedido.").encode("utf-8"),
            _html_resultado("JULGO IMPROCEDENTE o pedido.").encode("utf-8"),
        ]

        decisoes = importar_paginas_salvas(paginas)

        self.assertEqual(len(decisoes), 2)
        self.assertEqual(
            [decisao.resultado for decisao in decisoes],
            ["Procedente", "Improcedente"],
        )
        self.assertFalse(any(hasattr(decisao, "texto_decisao") for decisao in decisoes))

    def test_importacao_valida_quantidade_e_tamanho_de_arquivos(self):
        with self.assertRaisesRegex(ValueError, "ao menos"):
            importar_paginas_salvas([])
        with self.assertRaisesRegex(ValueError, str(MAX_PAGES_PER_SEARCH)):
            importar_paginas_salvas([b""] * (MAX_PAGES_PER_SEARCH + 1))
        with self.assertRaisesRegex(ValueError, "10 MB"):
            importar_paginas_salvas([b"x" * (MAX_IMPORTED_HTML_SIZE_BYTES + 1)])

    def test_classificacao_considera_expressao_dispositiva_mais_ao_final(self):
        resultado, regra = classificar_resultado(
            "A parte cita decisão anterior que julgou procedente. "
            "Ante o exposto, julgo parcialmente procedente o pedido."
        )

        self.assertEqual(resultado, "Parcialmente procedente")
        self.assertEqual(regra, "procedencia parcial")

    def test_periodo_tem_limite_de_365_datas_consecutivas(self):
        inicio = date(2024, 1, 1)
        validar_periodo(inicio, inicio + timedelta(days=364))

        with self.assertRaisesRegex(ValueError, "máximo de um ano"):
            validar_periodo(inicio, inicio + timedelta(days=365))

    def test_percentuais_so_aparecem_com_amostra_minima(self):
        insuficientes = [
            DecisaoTjsp("", "", "Juiz A", "", "", "Vara A", "", "Procedente", "procedencia")
            for _ in range(19)
        ]
        suficientes = insuficientes + [
            DecisaoTjsp("", "", "Juiz A", "", "", "Vara A", "", "Improcedente", "improcedencia")
        ]

        resumo_insuficiente = resumir_por(insuficientes, "magistrado")[0]
        resumo_suficiente = resumir_por(suficientes, "magistrado")[0]

        self.assertEqual(resumo_insuficiente["Procedente %"], "—")
        self.assertEqual(resumo_suficiente["Procedente %"], "95.0%")
        self.assertEqual(resumo_suficiente["Improcedente %"], "5.0%")

    def test_pesquisa_envia_filtros_e_nao_excede_paginas_selecionadas(self):
        pagina_formulario = Mock()
        pagina_formulario.url = "https://esaj.tjsp.jus.br/cjpg/"
        pagina_formulario.text = (
            '<form action="/cjpg/pesquisar.do;jsessionid=teste">'
            '<input name="dadosConsulta.pesquisaLivre" value="">'
            '<input name="dadosConsulta.dtInicio" value="">'
            '<input name="dadosConsulta.dtFim" value="">'
            '<input name="dadosConsulta.ordenacao" type="radio" value="DESC">'
            "</form>"
        )
        pagina_resultados = Mock()
        pagina_resultados.url = (
            "https://esaj.tjsp.jus.br/cjpg/pesquisar.do;jsessionid=teste"
        )
        pagina_resultados.text = (
            _html_resultado("JULGO PROCEDENTE o pedido.")
            + '<div class="trocaDePagina">'
            '<a name="2">2</a><a name="3">3</a></div>'
        )
        pagina_dois = Mock()
        pagina_dois.text = _html_resultado("JULGO IMPROCEDENTE o pedido.")
        sessao = MagicMock()
        sessao.__enter__.return_value = sessao
        sessao.__exit__.return_value = False
        sessao.get.side_effect = [pagina_formulario, pagina_dois]
        sessao.post.return_value = pagina_resultados

        with (
            patch("jurisprudencia_tjsp.requests.Session", return_value=sessao),
            patch("jurisprudencia_tjsp.time.sleep"),
        ):
            decisoes = pesquisar_sentencas_tjsp(
                "dano moral",
                date(2025, 1, 1),
                date(2025, 1, 2),
                paginas=2,
            )

        self.assertEqual(len(decisoes), 2)
        self.assertEqual(
            [decisao.resultado for decisao in decisoes],
            ["Procedente", "Improcedente"],
        )
        payload = sessao.post.call_args.kwargs["data"]
        self.assertEqual(payload["dadosConsulta.pesquisaLivre"], "dano moral")
        self.assertEqual(payload["dadosConsulta.dtInicio"], "01/01/2025")
        self.assertEqual(payload["dadosConsulta.dtFim"], "02/01/2025")
        self.assertEqual(sessao.get.call_count, 2)
        self.assertEqual(sessao.get.call_args.kwargs["params"], {"pagina": 2})

    def test_parametros_invalidos_nao_abrem_sessao_http(self):
        with patch("jurisprudencia_tjsp.requests.Session") as criar_sessao:
            with self.assertRaisesRegex(ValueError, "tema"):
                pesquisar_sentencas_tjsp(
                    " ",
                    date(2025, 1, 1),
                    date(2025, 1, 2),
                )
            with self.assertRaisesRegex(ValueError, "um ano"):
                pesquisar_sentencas_tjsp(
                    "dano moral",
                    date(2024, 1, 1),
                    date(2025, 1, 1),
                )
        criar_sessao.assert_not_called()

    def test_sessao_tem_retry_limitado_para_get_sem_repetir_post(self):
        sessao = _criar_sessao_tjsp()
        try:
            retries = sessao.get_adapter(URL_BANCO_SENTENCAS).max_retries

            self.assertEqual(retries.total, 2)
            self.assertEqual(retries.read, 2)
            self.assertEqual(retries.status_forcelist, (502, 503, 504))
            self.assertIn("GET", retries.allowed_methods)
            self.assertNotIn("POST", retries.allowed_methods)
        finally:
            sessao.close()


if __name__ == "__main__":
    unittest.main()
