import io
import json
import os
import unittest
from unittest.mock import Mock, patch

from docx import Document

os.environ.update({
    "SUPABASE_URL": "https://example.supabase.co",
    "SUPABASE_KEY": "test-key",
    "GEMINI_API_KEY": "test-key",
    "GEMINI_API_KEY_2": "",
    "GROQ_API_KEY": "",
    "NVIDIA_API_KEY": "",
    "OPENROUTER_API_KEY": "",
})

import agente


class TestAgenteParsingAndDocuments(unittest.TestCase):
    def test_extrair_json_aceita_bloco_markdown_e_rejeita_texto_invalido(self):
        resultado = agente.extrair_json('```json\n{"areas": ["Civel"]}\n```')

        self.assertEqual(resultado, {"areas": ["Civel"]})
        self.assertEqual(agente.extrair_json(""), {})
        self.assertEqual(agente.extrair_json("não é JSON"), {})

    def test_gerar_docx_aplica_titulos_e_remove_marcacao_de_negrito(self):
        arquivo = agente.gerar_docx("# Título\n\n**Fato importante**")
        documento = Document(io.BytesIO(arquivo.getvalue()))

        self.assertEqual(documento.paragraphs[0].text, "Título")
        self.assertEqual(documento.paragraphs[-1].text, "Fato importante")
        self.assertEqual(documento.paragraphs[0].style.name, "Heading 1")


class TestAgenteBusca(unittest.TestCase):
    def test_buscar_artigos_usa_embedding_e_busca_hibrida(self):
        supabase = Mock()
        artigos = [{"chunk_id": "art-1"}]
        supabase.rpc.return_value.execute.return_value.data = artigos
        cliente = Mock()
        cliente.models.embed_content.return_value.embeddings = [
            Mock(values=[0.1, 0.2])
        ]

        with patch("agente.genai.Client", return_value=cliente):
            resultado = agente.buscar_artigos(
                supabase,
                "direito do consumidor",
                ["Civel"],
                limite=4,
            )

        self.assertEqual(resultado, artigos)
        supabase.rpc.assert_called_once_with(
            "buscar_artigos_hibrido",
            {
                "query_text": "direito do consumidor",
                "query_embedding": [0.1, 0.2],
                "filtro_areas": ["Civel"],
                "match_count": 4,
            },
        )

    def test_buscar_artigos_recua_para_busca_lexical_sem_chave_gemini(self):
        supabase = Mock()
        artigos = [{"chunk_id": "art-lexical"}]
        supabase.rpc.return_value.execute.return_value.data = artigos

        with patch.dict(
            os.environ,
            {"GEMINI_API_KEY": "", "GEMINI_API_KEY_2": ""},
        ):
            resultado = agente.buscar_artigos(supabase, "termo", None)

        self.assertEqual(resultado, artigos)
        supabase.rpc.assert_called_once_with(
            "buscar_artigos_lexical",
            {
                "query_text": "termo",
                "filtro_areas": None,
                "match_count": 8,
            },
        )

    def test_buscar_artigos_informa_falha_das_duas_buscas(self):
        supabase = Mock()
        supabase.rpc.side_effect = RuntimeError("RPC indisponível")

        with (
            patch.dict(os.environ, {"GEMINI_API_KEY": "", "GEMINI_API_KEY_2": ""}),
            self.assertRaisesRegex(RuntimeError, "híbrida e a busca lexical falharam"),
        ):
            agente.buscar_artigos(supabase, "termo", None)


class TestFallbackProvedor(unittest.TestCase):
    def test_provedor_preferido_sem_chave_avanca_para_proximo_configurado(self):
        cliente_openai = Mock()
        cliente_openai.chat.completions.create.return_value.choices = [
            Mock(message=Mock(content="resposta do Groq"))
        ]

        with (
            patch.dict(
                os.environ,
                {
                    "GEMINI_API_KEY": "",
                    "GEMINI_API_KEY_2": "",
                    "GROQ_API_KEY": "groq-test",
                },
            ),
            patch("agente.OpenAI", return_value=cliente_openai),
        ):
            resultado = agente.chamar_llm_com_fallback(
                "prompt de teste",
                "Gemini",
            )

        self.assertEqual(
            resultado,
            ("resposta do Groq", "Groq (llama-3.3-70b-versatile)"),
        )
        cliente_openai.chat.completions.create.assert_called_once()


class TestFluxoJuridico(unittest.TestCase):
    def setUp(self):
        self.plano = {
            "areas": ["Civel"],
            "juizo_competente": "Vara Cível",
            "resumo_tecnico": "Resumo",
            "query_material": "direito material",
            "query_processual": "tutela provisória",
        }

    def test_fluxo_deduplica_artigos_e_gera_texto_final(self):
        artigos_material = [
            {"chunk_id": "art-1", "texto_oficial": "Norma um"},
            {"chunk_id": "art-2", "texto_oficial": "Norma dois"},
        ]
        artigos_processuais = [
            {"chunk_id": "art-1", "texto_oficial": "Norma um repetida"},
            {"chunk_id": "art-3", "texto_oficial": "Norma três"},
        ]
        chamar_llm = Mock(side_effect=[
            (json.dumps(self.plano), "Gemini"),
            ("Minuta produzida", "Groq"),
        ])

        with (
            patch.object(agente, "obter_supabase", return_value=Mock()),
            patch.object(agente, "chamar_llm_com_fallback", chamar_llm),
            patch.object(
                agente,
                "buscar_artigos",
                side_effect=[artigos_material, artigos_processuais],
            ) as buscar,
        ):
            plano, artigos, texto, provedor = agente.executar_fluxo_juridico(
                "Relato de teste",
                "Automática (IA detecta)",
                "Minuta de Petição Completa",
                "Petição Inicial",
                "Autor",
            )

        self.assertEqual(plano, self.plano)
        self.assertEqual([artigo["chunk_id"] for artigo in artigos], ["art-1", "art-2", "art-3"])
        self.assertEqual((texto, provedor), ("Minuta produzida", "Groq"))
        self.assertEqual(buscar.call_args_list[0].args[2], ["Civel"])
        self.assertEqual(buscar.call_args_list[1].args[2], ["Civel"])
        self.assertEqual(chamar_llm.call_count, 2)

    def test_fluxo_sem_artigos_nao_tenta_gerar_texto_final(self):
        chamar_llm = Mock(return_value=(json.dumps(self.plano), "Gemini"))

        with (
            patch.object(agente, "obter_supabase", return_value=Mock()),
            patch.object(agente, "chamar_llm_com_fallback", chamar_llm),
            patch.object(agente, "buscar_artigos", side_effect=[[], []]),
        ):
            plano, artigos, texto, provedor = agente.executar_fluxo_juridico(
                "Relato sem correspondência",
                "Civel",
                "Parecer de Enquadramento",
                "Parecer Jurídico",
                "Consulente",
            )

        self.assertEqual(plano, self.plano)
        self.assertEqual(artigos, [])
        self.assertEqual(texto, "Nenhum artigo encontrado na base para esta área.")
        self.assertEqual(provedor, "Gemini")
        chamar_llm.assert_called_once()


if __name__ == "__main__":
    unittest.main()
