import os
import unittest
from unittest.mock import patch

import requests
from streamlit.testing.v1 import AppTest

os.environ.update({
    "APP_PASSWORD": "test-password",
    "SUPABASE_URL": "https://example.supabase.co",
    "SUPABASE_KEY": "test-key",
    "GEMINI_API_KEY": "test-key",
    "GEMINI_API_KEY_2": "",
    "GROQ_API_KEY": "",
    "NVIDIA_API_KEY": "",
    "OPENROUTER_API_KEY": "",
})


def _render_peticoes():
    import streamlit as st
    from modulos.peticoes import renderizar_peticoes

    st.session_state["historico"] = []
    st.session_state["texto_peticao"] = ""
    renderizar_peticoes("Automático (Fallback Inteligente)", lambda *_: None)


def _render_contratos():
    import streamlit as st
    from modulos.contratos import renderizar_contratos

    st.session_state["historico"] = []
    st.session_state["texto_contrato"] = ""
    renderizar_contratos("Automático (Fallback Inteligente)", lambda *_: None)


def _render_pesquisa():
    import streamlit as st
    from modulos.pesquisa_acervo import renderizar_pesquisa

    st.session_state["historico"] = []
    st.session_state["texto_pesquisa"] = ""
    renderizar_pesquisa("Automático (Fallback Inteligente)", lambda *_: None)


def _render_acervo():
    from modulos.pesquisa_acervo import renderizar_acervo

    renderizar_acervo()


def _render_analise_decisoes():
    from modulos.analise_decisoes_tjsp import renderizar_analise_decisoes

    renderizar_analise_decisoes()


class TestTelasStreamlit(unittest.TestCase):
    def _rodar(self, funcao):
        return AppTest.from_function(funcao, default_timeout=10).run()

    def _clicar(self, app, rotulo):
        botao = next(botao for botao in app.button if botao.label == rotulo)
        botao.click()
        return app.run()

    def test_tela_peticoes_valida_relato_vazio(self):
        app = self._rodar(_render_peticoes)
        app = self._clicar(app, "🚀 Gerar Minuta Fundamentada")

        self.assertIn(
            "Descreva os fatos do caso antes de gerar.",
            [aviso.value for aviso in app.warning],
        )
        self.assertEqual(len(app.exception), 0)

    def test_tela_contratos_valida_documento_vazio(self):
        app = self._rodar(_render_contratos)
        app = self._clicar(app, "🔍 Auditar Cláusulas e Riscos Legais")

        self.assertIn(
            "Anexe um documento e clique em Ler, ou cole o texto do contrato acima.",
            [aviso.value for aviso in app.warning],
        )
        self.assertEqual(len(app.exception), 0)

    def test_tela_pesquisa_valida_consulta_vazia(self):
        app = self._rodar(_render_pesquisa)
        app = self._clicar(app, "⚖️ Mapear Artigos e Gerar Parecer")

        self.assertIn(
            "Digite a situação para pesquisar.",
            [aviso.value for aviso in app.warning],
        )
        self.assertEqual(len(app.exception), 0)

    def test_tela_analise_decisoes_renderiza_e_recusa_tema_vazio(self):
        app = self._rodar(_render_analise_decisoes)
        app = self._clicar(app, "Pesquisar sentenças públicas")

        self.assertTrue(
            any("Informe o tema da pesquisa." in erro.value for erro in app.error)
        )
        self.assertEqual(len(app.exception), 0)

    def test_importacao_manual_sem_arquivo_mostra_aviso(self):
        app = self._rodar(_render_analise_decisoes)
        app = self._clicar(app, "Analisar páginas HTML importadas")

        self.assertIn(
            "Selecione ao menos um arquivo HTML do TJSP.",
            [aviso.value for aviso in app.warning],
        )
        self.assertEqual(len(app.exception), 0)

    def test_falha_tls_expande_alternativa_de_importacao_html(self):
        from modulos import analise_decisoes_tjsp

        with patch.object(
            analise_decisoes_tjsp,
            "pesquisar_sentencas_tjsp",
            side_effect=requests.exceptions.SSLError("TLS encerrado"),
        ):
            app = self._rodar(_render_analise_decisoes)
            app.text_input[0].set_value("pensão")
            app = self._clicar(app, "Pesquisar sentenças públicas")

        self.assertTrue(any("TLS encerrado" in erro.value for erro in app.error))
        self.assertEqual(len(app.exception), 0)

    def test_tela_acervo_exibe_busca_direta_sem_chamar_servicos_reais(self):
        from modulos import pesquisa_acervo

        detalhes = [{
            "Diploma": "Código de Teste",
            "Lei / Norma": "1/2000",
            "Áreas": "Civel",
            "Artigos Indexados": 1,
        }]
        with (
            patch.object(pesquisa_acervo, "obter_detalhes_acervo", return_value=detalhes),
            patch.object(
                pesquisa_acervo,
                "pesquisar_acervo_direto",
                return_value=[{"diploma": "Código de Teste", "artigo": "1º"}],
            ) as pesquisar,
        ):
            app = self._rodar(_render_acervo)
            app.text_input[0].set_value("termo")
            app = self._clicar(app, "Buscar na Legislação")

        pesquisar.assert_called_once_with("termo", "Todas", limite=12)
        self.assertEqual(len(app.exception), 0)

    def test_aplicacao_principal_renderiza_dashboard_sem_acessar_servicos_reais(self):
        from pathlib import Path

        import agente

        caminho_app = Path(__file__).resolve().parents[1] / "app.py"
        with patch.object(
            agente,
            "obter_estatisticas_base",
            return_value={"total_artigos": 2, "diplomas": ["Código de Teste"]},
        ):
            app = AppTest.from_file(str(caminho_app), default_timeout=10)
            app.session_state["autenticado"] = True
            app.run()

        self.assertEqual(len(app.exception), 0)
        self.assertTrue(
            any("Inteligência jurídica, em um só lugar." in item.value for item in app.markdown)
        )


if __name__ == "__main__":
    unittest.main()
