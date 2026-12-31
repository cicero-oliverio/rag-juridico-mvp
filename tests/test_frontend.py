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


def _render_peticoes_com_analise_pdf():
    import streamlit as st
    from modulos.peticoes import renderizar_peticoes

    texto = "Conteúdo processual para teste."
    hash_documento = "hash-de-teste"
    valores_iniciais = {
        "historico": [],
        "texto_peticao": "",
        "resposta_pdf_upload_id": 0,
        "resposta_pdf_texto": texto,
        "resposta_pdf_hash_fonte": hash_documento,
        "resposta_pdf_hash_consentido": hash_documento,
        f"resposta_pdf_consentimento_{hash_documento}": True,
        "resposta_pdf_polo": "Autor / Requerente",
        "resposta_pdf_contexto_analise": (
            texto,
            "Automática (IA detecta)",
            "Contestação",
            "Autor / Requerente",
        ),
        "resposta_pdf_analise": "Análise preliminar de teste.",
        "resposta_pdf_plano": {"areas": ["Civel"]},
        "resposta_pdf_artigos": [{"diploma": "Código", "texto_oficial": "Artigo."}],
        "resposta_pdf_motor": "Gemini",
        "resposta_pdf_conversa": [],
    }
    for chave, valor in valores_iniciais.items():
        st.session_state.setdefault(chave, valor)
    renderizar_peticoes("Automático (Fallback Inteligente)", lambda *_: None)


def _render_peticoes_pdf_sem_consentimento():
    import streamlit as st
    from modulos.peticoes import renderizar_peticoes

    st.session_state["historico"] = []
    st.session_state["texto_peticao"] = ""
    texto = "Conteúdo processual para teste."
    hash_documento = "hash-de-teste"
    st.session_state.update({
        "resposta_pdf_upload_id": 0,
        "resposta_pdf_texto": texto,
        "resposta_pdf_hash_fonte": hash_documento,
        "resposta_pdf_hash_consentido": "",
        f"resposta_pdf_consentimento_{hash_documento}": False,
        "resposta_pdf_polo": "Réu / Requerido",
    })
    renderizar_peticoes("Automático (Fallback Inteligente)", lambda *_: None)


def _render_peticoes_pdf_autorizado():
    import streamlit as st
    from modulos.peticoes import renderizar_peticoes

    st.session_state["historico"] = []
    st.session_state["texto_peticao"] = ""
    texto = "Conteúdo processual para teste."
    hash_documento = "hash-de-teste"
    st.session_state.update({
        "resposta_pdf_upload_id": 0,
        "resposta_pdf_texto": texto,
        "resposta_pdf_hash_fonte": hash_documento,
        "resposta_pdf_hash_consentido": hash_documento,
        f"resposta_pdf_consentimento_{hash_documento}": True,
        "resposta_pdf_polo": "Réu / Requerido",
    })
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


def _render_acervo_escuro():
    import streamlit as st
    from modulos.pesquisa_acervo import renderizar_acervo

    st.session_state["modo_escuro"] = True
    renderizar_acervo()


def _render_analise_decisoes():
    from modulos.analise_decisoes_tjsp import renderizar_analise_decisoes

    renderizar_analise_decisoes()


def _render_consulta_processos():
    from modulos.consulta_processos import renderizar_consulta_datajud

    renderizar_consulta_datajud()


class TestTelasStreamlit(unittest.TestCase):
    def _rodar(self, funcao):
        return AppTest.from_function(funcao, default_timeout=10).run()

    def _clicar(self, app, rotulo):
        botao = next(botao for botao in app.button if botao.label == rotulo)
        botao.click()
        return app.run()

    def test_consulta_datajud_carrega_partes_tjsp_automaticamente_na_aba_dados(self):
        from modulos import consulta_processos

        numero = "1008699-51.2022.8.26.0564"
        processo = {
            "numero_cnj": "1008699-51.2022.8.26.0564",
            "encontrado": True,
            "tribunal": "TJSP",
            "tribunal_alias": "api_publica_tjsp",
            "grau": "G1",
            "data_ajuizamento": "2022-04-08",
            "ultima_atualizacao": "2023-12-19 10:00:00",
            "sistema": "SAJ",
            "formato": "Eletrônico",
            "movimentos": [],
            "classe": "Consignação em Pagamento",
            "orgao_julgador": "5ª Vara Cível",
            "id": "TJSP_G1_10086995120228260564",
            "assuntos": [],
            "assuntos_detalhados": [],
        }
        consulta_esaj = {
            "numero_cnj": numero,
            "numero_digitos": "10086995120228260564",
            "partes": [
                {
                    "papel": "Reqte",
                    "nome": "Parte de teste",
                    "detalhes": [],
                }
            ],
            "url_fonte": "https://esaj.tjsp.jus.br/cpopg/show.do?processo.codigo=teste",
        }
        with patch.object(
            consulta_processos,
            "consultar_processo_datajud",
            return_value=processo,
        ) as consultar_datajud, patch.object(
            consulta_processos,
            "consultar_partes_tjsp_esaj",
            return_value=consulta_esaj,
        ) as consultar_esaj:
            app = self._rodar(_render_consulta_processos)
            app.text_input[0].set_value(numero)
            app = self._clicar(app, "🔎 Consultar no DataJud")

        consultar_datajud.assert_called_once()
        consultar_esaj.assert_called_once_with(numero)
        self.assertTrue(
            any("Partes (cadastro público do e-SAJ/TJSP)" in item.value for item in app.markdown)
        )
        self.assertEqual(app.dataframe[0].value.iloc[0]["Parte"], "Parte de teste")
        self.assertEqual(len(app.exception), 0)

    def test_falha_do_esaj_preserva_resultado_datajud_e_oferece_tentativa(self):
        from modulos import consulta_processos

        processo = {
            "numero_cnj": "1008699-51.2022.8.26.0564",
            "encontrado": True,
            "tribunal": "TJSP",
            "tribunal_alias": "api_publica_tjsp",
            "grau": "G1",
            "data_ajuizamento": "2022-04-08",
            "ultima_atualizacao": "2023-12-19 10:00:00",
            "sistema": "SAJ",
            "formato": "Eletrônico",
            "movimentos": [],
            "classe": "Consignação em Pagamento",
            "orgao_julgador": "5ª Vara Cível",
            "id": "TJSP_G1_10086995120228260564",
            "assuntos": [],
            "assuntos_detalhados": [],
        }
        with patch.object(
            consulta_processos,
            "consultar_processo_datajud",
            return_value=processo,
        ), patch.object(
            consulta_processos,
            "consultar_partes_tjsp_esaj",
            side_effect=RuntimeError("portal indisponível"),
        ):
            app = self._rodar(_render_consulta_processos)
            app.text_input[0].set_value(processo["numero_cnj"])
            app = self._clicar(app, "🔎 Consultar no DataJud")

        self.assertTrue(any("Processo localizado" in item.value for item in app.success))
        self.assertTrue(
            any("portal indisponível" in item.value for item in app.warning)
        )
        self.assertTrue(
            any("Tentar novamente buscar as partes" in button.label for button in app.button)
        )
        self.assertEqual(len(app.exception), 0)

    def test_tela_peticoes_valida_relato_vazio(self):
        app = self._rodar(_render_peticoes)
        app = self._clicar(app, "🚀 Gerar Minuta Fundamentada")

        self.assertIn(
            "Descreva os fatos do caso antes de gerar.",
            [aviso.value for aviso in app.warning],
        )
        self.assertEqual(len(app.exception), 0)

    def test_fluxo_resposta_pdf_exige_anexo_e_exibe_aviso_de_privacidade(self):
        app = self._rodar(_render_peticoes)

        self.assertTrue(
            any("Antes de enviar:" in item.value for item in app.markdown)
        )
        self.assertTrue(
            any("Detalhes sobre privacidade, provedores e armazenamento" in item.label for item in app.expander)
        )
        self.assertFalse(any("Limpar documento e análise" in botao.label for botao in app.button))
        app = self._clicar(app, "📥 Extrair texto do PDF")

        self.assertIn(
            "Anexe um PDF antes de iniciar a leitura.",
            [aviso.value for aviso in app.warning],
        )
        self.assertEqual(len(app.exception), 0)

    def test_tela_resposta_pdf_renderiza_analise_e_chat(self):
        app = self._rodar(_render_peticoes_com_analise_pdf)

        self.assertTrue(
            any("Análise preliminar de teste." in item.value for item in app.markdown)
        )
        self.assertEqual(len(app.exception), 0)

    def test_chat_exibe_resposta_e_atualiza_estrategia_na_mesma_interacao(self):
        from modulos import peticoes

        resposta = (
            "## Resposta direta\nConsidere o documento juntado.\n\n"
            "## Estratégia consolidada para a minuta\nImpugnar o fundamento X.\n\n"
            "## Pontos que ainda precisam de confirmação\nConferir as datas dos autos."
        )
        with patch.object(
            peticoes,
            "responder_chat_peca",
            return_value=(resposta, "Groq (openai/gpt-oss-120b)"),
        ) as responder:
            app = self._rodar(_render_peticoes_com_analise_pdf)
            app.chat_input[0].set_value("Inclua o documento juntado.")
            app.run()

        self.assertIn(resposta, app.session_state["resposta_pdf_estrategia_atualizada"])
        self.assertEqual(
            app.session_state["resposta_pdf_conversa"][-1],
            {"role": "assistant", "content": resposta},
        )
        self.assertTrue(any("Estratégia consolidada que será usada na minuta" in item.value for item in app.markdown))
        responder.assert_called_once()
        self.assertEqual(len(app.exception), 0)

    def test_minuta_recebe_estrategia_consolidada_do_chat(self):
        from modulos import peticoes

        plano = {"areas": ["Civel"]}
        artigos = [{"chunk_id": "art-1", "texto_oficial": "Norma."}]
        estrategia = "Impugnar o fundamento X e requerer a produção de prova Y."
        app = AppTest.from_function(
            _render_peticoes_com_analise_pdf,
            default_timeout=10,
        )
        app.session_state["resposta_pdf_estrategia_atualizada"] = estrategia
        app.run()

        with patch.object(
            peticoes,
            "executar_fluxo_juridico",
            return_value=(plano, artigos, "Minuta de resposta", "Gemini"),
        ) as gerar:
            app = self._clicar(app, "📝 Gerar minuta de resposta ou recurso")

        self.assertIn("ESTRATÉGIA CONSOLIDADA MAIS RECENTE DO CHAT", gerar.call_args.args[0])
        self.assertIn(estrategia, gerar.call_args.args[0])
        self.assertEqual(len(app.exception), 0)

    def test_analise_pdf_nao_chama_ia_sem_consentimento(self):
        from modulos import peticoes

        with patch.object(peticoes, "executar_fluxo_juridico") as executar:
            app = self._rodar(_render_peticoes_pdf_sem_consentimento)
            app = self._clicar(app, "⚖️ Analisar documento e estratégia")

        self.assertIn(
            "Confirme a autorização de envio aos serviços de IA para continuar.",
            [aviso.value for aviso in app.warning],
        )
        executar.assert_not_called()
        self.assertEqual(len(app.exception), 0)

    def test_analise_pdf_recupera_estrategia_e_exibe_resultado(self):
        from modulos import peticoes

        plano = {"areas": ["Civel"]}
        artigos = [{"diploma": "Código", "texto_oficial": "Artigo aplicável"}]
        with patch.object(
            peticoes,
            "executar_fluxo_juridico",
            return_value=(plano, artigos, "Estratégia inicial.", "Gemini"),
        ) as executar:
            app = self._rodar(_render_peticoes_pdf_autorizado)
            app = self._clicar(app, "⚖️ Analisar documento e estratégia")

        self.assertTrue(
            any("Estratégia inicial." in item.value for item in app.markdown)
        )
        executar.assert_called_once_with(
            "Conteúdo processual para teste.",
            "Automática (IA detecta)",
            "Parecer de Enquadramento",
            "Contestação",
            "Réu / Requerido",
            "Automático (Fallback Inteligente)",
        )
        self.assertEqual(len(app.exception), 0)

    def test_tela_contratos_valida_documento_vazio(self):
        app = self._rodar(_render_contratos)
        self.assertTrue(any("Antes de enviar:" in item.value for item in app.markdown))
        app = self._clicar(app, "🔍 Auditar Cláusulas e Riscos Legais")

        self.assertIn(
            "Anexe um documento e clique em Ler, ou cole o texto do contrato acima.",
            [aviso.value for aviso in app.warning],
        )
        self.assertEqual(len(app.exception), 0)

    def test_tela_contratos_exige_consentimento_antes_de_auditar(self):
        from modulos import contratos

        with patch.object(contratos, "executar_fluxo_juridico") as executar:
            app = self._rodar(_render_contratos)
            app.text_area[0].set_value("Cláusula primeira: prazo de 12 meses.")
            app = self._clicar(app, "🔍 Auditar Cláusulas e Riscos Legais")

        self.assertIn(
            "Confirme a autorização de envio aos serviços de IA antes de auditar.",
            [aviso.value for aviso in app.warning],
        )
        executar.assert_not_called()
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
            app = self._rodar(_render_acervo_escuro)
            app.text_input[0].set_value("termo")
            app = self._clicar(app, "Buscar na Legislação")

        pesquisar.assert_called_once_with("termo", "Todas", limite=12)
        self.assertEqual(app.dataframe[0].value.iloc[0]["Diploma"], "Código de Teste")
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
            app.session_state["modo_escuro"] = True
            app.run()

        self.assertEqual(len(app.exception), 0)
        css_escuro = "\n".join(
            item.value for item in app.markdown if "<style>" in item.value
        )
        self.assertIn('[data-testid="stDateInputCalendar"]', css_escuro)
        self.assertIn(
            '[data-testid="stAlert"] [data-testid="stAlertContainer"]',
            css_escuro,
        )
        self.assertIn('[data-testid="stVegaLiteChart"] svg', css_escuro)
        self.assertTrue(
            any("Inteligência jurídica, em um só lugar." in item.value for item in app.markdown)
        )
        self.assertTrue(any("Peças processuais" in item.value for item in app.markdown))
        self.assertTrue(any("Preferências" in item.value for item in app.markdown))
        self.assertTrue(any(botao.label.endswith("Sentenças TJSP") for botao in app.button))

    def test_menu_navega_para_pagina_selecionada(self):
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
            app = self._clicar(app, "✍️  Redação de Peças Processuais")

        self.assertEqual(app.session_state["menu_idx"], 1)
        self.assertTrue(any("Gerar Minuta Fundamentada" in botao.label for botao in app.button))
        self.assertFalse(any("Antes de enviar:" in item.value for item in app.markdown))
        self.assertEqual(len(app.exception), 0)

    def test_menu_abre_fluxo_de_analise_de_peca_separadamente(self):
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
            app = self._clicar(
                app,
                "📄  Analisar e responder a uma peça recebida",
            )

        self.assertEqual(app.session_state["menu_idx"], 6)
        self.assertTrue(
            any("Analisar e responder a uma peça recebida" in item.value for item in app.markdown)
        )
        self.assertTrue(any("Antes de enviar:" in item.value for item in app.markdown))
        self.assertFalse(any("Gerar Minuta Fundamentada" in botao.label for botao in app.button))
        self.assertEqual(len(app.exception), 0)


if __name__ == "__main__":
    unittest.main()
