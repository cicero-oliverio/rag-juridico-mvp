import unittest
from unittest.mock import MagicMock, Mock, patch

import requests

from consulta_tjsp_esaj import _get_com_tentativas, consultar_partes_tjsp_esaj


FORMULARIO_HTML = """
<form action="/cpopg/search.do" method="get">
  <input name="conversationId" value="teste">
</form>
"""

RESULTADO_HTML = """
<table id="tablePartesPrincipais">
  <tr><td class="label">Reqte</td>
      <td class="nomeParteEAdvogado">Pessoa autora<br>
        <span>Advogado:</span><br>Profissional representante
      </td>
  </tr>
</table>
<table id="tableTodasPartes">
  <tr><td class="label">Reqte</td>
      <td class="nomeParteEAdvogado">Pessoa autora<br>
        <span>Advogado:</span><br>Profissional representante
      </td>
  </tr>
  <tr><td class="label">Reqdo</td>
      <td class="nomeParteEAdvogado">Empresa requerida</td>
  </tr>
  <tr><td class="label">Reqda</td>
      <td class="nomeParteEAdvogado">Espólio de pessoa falecida<br>
        <span>Inventariante:</span><br>Representante do espólio
      </td>
  </tr>
</table>
"""


class TestConsultaTjspEsaj(unittest.TestCase):
    def test_get_repete_falha_tls_transitoria_sem_desativar_validacao(self):
        resposta = Mock()
        sessao = Mock()
        sessao.get.side_effect = [
            requests.exceptions.SSLError("EOF during TLS handshake"),
            resposta,
        ]

        with patch("consulta_tjsp_esaj.time.sleep"):
            resultado = _get_com_tentativas(
                sessao,
                "https://esaj.tjsp.jus.br/cpopg/open.do",
                (10, 30),
            )

        self.assertIs(resultado, resposta)
        self.assertEqual(sessao.get.call_count, 2)

    def test_get_informa_falha_de_conexao_apos_tentativas_limitadas(self):
        sessao = Mock()
        sessao.get.side_effect = requests.exceptions.SSLError(
            "EOF during TLS handshake"
        )

        with (
            patch("consulta_tjsp_esaj.time.sleep"),
            self.assertRaisesRegex(RuntimeError, "após 3 tentativas"),
        ):
            _get_com_tentativas(
                sessao,
                "https://esaj.tjsp.jus.br/cpopg/open.do",
                (10, 30),
            )

        self.assertEqual(sessao.get.call_count, 3)

    def test_consulta_extrai_partes_e_detalhes_sem_repetir_tabela_principal(self):
        pagina_formulario = Mock()
        pagina_formulario.url = "https://esaj.tjsp.jus.br/cpopg/open.do"
        pagina_formulario.text = FORMULARIO_HTML
        pagina_resultado = Mock()
        pagina_resultado.url = (
            "https://esaj.tjsp.jus.br/cpopg/show.do?processo.codigo=teste"
            "&processo.numero=1008699-51.2022.8.26.0564"
        )
        pagina_resultado.text = RESULTADO_HTML

        sessao = MagicMock()
        sessao.__enter__.return_value = sessao
        sessao.__exit__.return_value = False
        sessao.get.side_effect = [pagina_formulario, pagina_resultado]

        with patch("consulta_tjsp_esaj.requests.Session", return_value=sessao):
            resultado = consultar_partes_tjsp_esaj("1008699-51.2022.8.26.0564")

        self.assertEqual(resultado["numero_cnj"], "1008699-51.2022.8.26.0564")
        self.assertEqual(
            resultado["partes"],
            [
                {
                    "papel": "Reqte",
                    "nome": "Pessoa autora",
                    "detalhes": [
                        {"tipo": "Advogado", "nome": "Profissional representante"}
                    ],
                },
                {
                    "papel": "Reqdo",
                    "nome": "Empresa requerida",
                    "detalhes": [],
                },
                {
                    "papel": "Reqda",
                    "nome": "Espólio de pessoa falecida",
                    "detalhes": [
                        {"tipo": "Inventariante", "nome": "Representante do espólio"}
                    ],
                },
            ],
        )
        parametros = sessao.get.call_args.kwargs["params"]
        self.assertIn(
            ("dadosConsulta.valorConsulta", "1008699-51.2022.8.26.0564"),
            parametros,
        )

    def test_consulta_recusa_numero_incompleto_ou_de_outro_tribunal(self):
        with patch("consulta_tjsp_esaj.requests.Session") as criar_sessao:
            with self.assertRaisesRegex(ValueError, "20 dígitos"):
                consultar_partes_tjsp_esaj("1008699-51.2022")
            with self.assertRaisesRegex(ValueError, "apenas para processos do TJSP"):
                consultar_partes_tjsp_esaj("1008699-51.2022.5.02.0564")

        criar_sessao.assert_not_called()

    def test_consulta_falha_explicitamente_quando_nao_ha_tabela_de_partes(self):
        pagina_formulario = Mock()
        pagina_formulario.url = "https://esaj.tjsp.jus.br/cpopg/open.do"
        pagina_formulario.text = FORMULARIO_HTML
        pagina_resultado = Mock()
        pagina_resultado.url = (
            "https://esaj.tjsp.jus.br/cpopg/show.do"
            "?processo.numero=1008699-51.2022.8.26.0564"
        )
        pagina_resultado.text = "<html><body>Não foi possível validar o acesso.</body></html>"

        sessao = MagicMock()
        sessao.__enter__.return_value = sessao
        sessao.__exit__.return_value = False
        sessao.get.side_effect = [pagina_formulario, pagina_resultado]

        with patch("consulta_tjsp_esaj.requests.Session", return_value=sessao):
            with self.assertRaisesRegex(RuntimeError, "não retornou os dados das partes"):
                consultar_partes_tjsp_esaj("1008699-51.2022.8.26.0564")

    def test_consulta_rejeita_resultado_de_numero_diferente(self):
        pagina_formulario = Mock()
        pagina_formulario.url = "https://esaj.tjsp.jus.br/cpopg/open.do"
        pagina_formulario.text = FORMULARIO_HTML
        pagina_resultado = Mock()
        pagina_resultado.url = (
            "https://esaj.tjsp.jus.br/cpopg/show.do"
            "?processo.numero=0000000-00.2022.8.26.0001"
        )
        pagina_resultado.text = RESULTADO_HTML

        sessao = MagicMock()
        sessao.__enter__.return_value = sessao
        sessao.__exit__.return_value = False
        sessao.get.side_effect = [pagina_formulario, pagina_resultado]

        with patch("consulta_tjsp_esaj.requests.Session", return_value=sessao):
            with self.assertRaisesRegex(RuntimeError, "não confirmou o número CNJ"):
                consultar_partes_tjsp_esaj("1008699-51.2022.8.26.0564")


if __name__ == "__main__":
    unittest.main()
