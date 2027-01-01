import os
import unittest
from unittest.mock import Mock, call, patch

import requests

os.environ.update({
    "SUPABASE_URL": "https://example.supabase.co",
    "SUPABASE_KEY": "test-key",
    "GEMINI_API_KEY": "test-key",
    "GEMINI_API_KEY_2": "",
    "GROQ_API_KEY": "",
    "NVIDIA_API_KEY": "",
    "OPENROUTER_API_KEY": "",
})

import ingestao
from ingestao import baixar_e_limpar_html, fatiar_por_artigos


class TestIngestaoHtml(unittest.TestCase):
    def test_extrai_artigos_de_html_utf16_com_bom(self):
        html = (
            "<html><body>"
            "<p>Art. 1º Esta Lei estabelece medidas de proteção.</p>"
            "<p>Art. 2º Toda mulher tem direito à proteção.</p>"
            "</body></html>"
        )
        response = requests.Response()
        response.status_code = 200
        response._content = html.encode("utf-16")

        session = Mock()
        session.get.return_value = response

        texto = baixar_e_limpar_html(session, "https://example.test/lei.htm")
        artigos = fatiar_por_artigos(texto, "Lei de Teste", "1/2000", ["Civel"])

        self.assertEqual([artigo["artigo"] for artigo in artigos], ["1º", "2º"])
        self.assertIn("direito à proteção", artigos[1]["texto_oficial"])

    def test_html_sem_charset_usa_windows_1252_quando_nao_for_utf8(self):
        response = requests.Response()
        response.status_code = 200
        response.headers["Content-Type"] = "text/html"
        response._content = (
            "<html><body>locações dos imóveis urbanos e a Presidência.</body></html>"
        ).encode("windows-1252")

        session = Mock()
        session.get.return_value = response

        texto = baixar_e_limpar_html(session, "https://example.test/lei.htm")

        self.assertIn("locações dos imóveis urbanos", texto)
        self.assertIn("Presidência", texto)
        self.assertNotIn("locaçőes", texto)

    def test_fatia_artigos_e_preserva_hierarquia_sem_texto_revogado(self):
        texto = "\n".join([
            "TÍTULO I",
            "CAPÍTULO I",
            "Art. 1º Primeiro artigo.",
            "Complemento do primeiro artigo.",
            "(Revogado)",
            "Art. 2º Segundo artigo.",
        ])

        artigos = fatiar_por_artigos(
            texto,
            "Lei de Teste",
            "1/2000",
            ["Civel"],
        )

        self.assertEqual([artigo["artigo"] for artigo in artigos], ["1º", "2º"])
        self.assertEqual(
            artigos[0]["hierarquia"],
            "Lei de Teste > TÍTULO I > CAPÍTULO I",
        )
        self.assertNotIn("(Revogado)", artigos[0]["texto_oficial"])
        self.assertEqual(artigos[1]["areas"], ["Civel"])

    def test_hierarquia_estendida_e_artigo_inteiramente_revogado(self):
        texto = "\n".join([
            "PARTE GERAL",
            "LIVRO I",
            "TÍTULO I",
            "CAPÍTULO I",
            "SEÇÃO I",
            "SUBSEÇÃO I",
            "Art. 1º Norma vigente.",
            "Art. 2º (Revogado pela Lei nº 9.999/2020).",
        ])

        artigos = fatiar_por_artigos(
            texto,
            "Lei de Teste",
            "2/2020",
            ["Civel"],
        )

        self.assertEqual(
            artigos[0]["hierarquia"],
            "Lei de Teste > PARTE GERAL > LIVRO I > TÍTULO I > CAPÍTULO I > SEÇÃO I > SUBSEÇÃO I",
        )
        self.assertTrue(artigos[0]["vigente"])
        self.assertFalse(artigos[1]["vigente"])

    def test_catalogo_leis_expandido_e_fatiar_sumulas(self):
        numeros = {lei["numero_lei"] for lei in ingestao.CATALOGO_LEIS}
        self.assertIn("9.099/1995", numeros)
        self.assertIn("8.245/1991", numeros)
        self.assertIn("8.069/1990", numeros)
        self.assertIn("10.741/2003", numeros)
        self.assertIn("13.709/2018", numeros)
        self.assertIn("11.343/2006", numeros)
        self.assertIn("7.210/1984", numeros)
        self.assertIn("9.503/1997", numeros)
        self.assertEqual(len(ingestao.CATALOGO_LEIS), 18)

        texto_sumulas = "\n".join([
            "Súmula Vinculante 11 - Só é lícito o uso de algemas em casos de resistência.",
            "Súmula 54 - Os juros moratórios fluem a partir do evento danoso.",
            "Súmula 999 - Texto antigo. (Cancelada)",
        ])
        sumulas = ingestao.fatiar_sumulas(
            texto_sumulas,
            "Súmulas de Teste",
            "STJ-Sumulas",
            ["Civel"],
        )
        self.assertEqual(len(sumulas), 3)
        self.assertEqual(sumulas[0]["chunk_id"], "sum_stj_sumulas_11")
        self.assertEqual(sumulas[0]["artigo"], "Súmula Vinculante 11")
        self.assertTrue(sumulas[1]["vigente"])
        self.assertFalse(sumulas[2]["vigente"])

    def test_pendentes_registram_status_e_motivo_e_ignoram_inalterados(self):
        artigo = {
            "chunk_id": "lei_1_art_1",
            "diploma": "Lei de teste",
            "numero_lei": "1/2000",
            "artigo": "1º",
            "areas": ["Civel"],
            "hierarquia": "Lei de teste",
            "texto_oficial": "Texto atual",
            "conteudo_embedding": "Lei de teste | Art. 1º: Texto atual",
            "vigente": True,
        }
        existente = artigo.copy()
        artigos = [
            artigo.copy(),
            {**artigo, "chunk_id": "lei_1_art_2", "texto_oficial": "Texto novo"},
            {**artigo, "chunk_id": "lei_1_art_3"},
        ]
        existentes = {
            "lei_1_art_1": existente,
            "lei_1_art_2": {**existente, "texto_oficial": "Texto anterior"},
        }

        pendentes, novos, atualizados = ingestao.preparar_artigos_pendentes(
            artigos,
            existentes,
        )

        self.assertEqual(novos, 1)
        self.assertEqual(atualizados, 1)
        self.assertEqual(
            [artigo["chunk_id"] for artigo in pendentes],
            ["lei_1_art_2", "lei_1_art_3"],
        )
        self.assertEqual(pendentes[0]["status_ingestao"], "atualizado")
        self.assertEqual(
            pendentes[0]["motivo_atualizacao"],
            "Campos alterados: texto_oficial",
        )
        self.assertEqual(pendentes[1]["status_ingestao"], "inserido")
        self.assertEqual(
            pendentes[1]["motivo_atualizacao"],
            "chunk_id ainda não existe no banco",
        )

    def test_embeddings_sao_salvos_em_lotes_e_sem_pausa_real(self):
        client = Mock()
        client.models.embed_content.side_effect = [
            Mock(embeddings=[Mock(values=[0.1]), Mock(values=[0.2])]),
            Mock(embeddings=[Mock(values=[0.3])]),
        ]
        banco = Mock()
        chunks = [
            {
                "chunk_id": f"art-{indice}",
                "conteudo_embedding": f"artigo {indice}",
                "status_ingestao": "atualizado",
                "motivo_atualizacao": "Campos alterados: texto_oficial",
            }
            for indice in range(3)
        ]

        with (
            patch.object(ingestao, "ai_client", client),
            patch.object(ingestao, "supabase", banco),
            patch.object(ingestao.time, "sleep") as dormir,
        ):
            ingestao.gerar_embeddings_e_salvar(chunks, batch_size=2)

        self.assertEqual(client.models.embed_content.call_count, 2)
        self.assertEqual(banco.table.return_value.upsert.call_count, 2)
        self.assertEqual(
            [chunk["embedding"] for chunk in chunks],
            [[0.1], [0.2], [0.3]],
        )
        self.assertEqual(
            banco.table.return_value.upsert.call_args_list[0].args[0][0][
                "motivo_atualizacao"
            ],
            "Campos alterados: texto_oficial",
        )
        self.assertEqual(dormir.call_args_list, [call(13), call(13)])

    def test_cota_diaria_interrompe_sem_repetir_lotes(self):
        client = Mock()
        client.models.embed_content.side_effect = RuntimeError(
            "429 RESOURCE_EXHAUSTED EmbeddingRequestsPerDayPerProjectPerModel-FreeTier"
        )

        with (
            patch.object(ingestao, "ai_client", client),
            patch.object(ingestao, "chaves_gemini", ["test-key"]),
            patch.object(ingestao, "indice_chave", 0),
            patch.object(ingestao.time, "sleep"),
        ):
            with self.assertRaisesRegex(
                ingestao.CotaDiariaEmbeddingsEsgotada,
                "Os lotes anteriores foram salvos no Supabase",
            ):
                ingestao.gerar_embeddings_e_salvar([{"conteudo_embedding": "Artigo de teste"}])

    def test_erro_persistente_interrompe_apos_limite_de_tentativas(self):
        client = Mock()
        client.models.embed_content.side_effect = RuntimeError("erro 500 persistente")

        with (
            patch.object(ingestao, "ai_client", client),
            patch.object(ingestao, "chaves_gemini", ["test-key"]),
            patch.object(ingestao, "indice_chave", 0),
            patch.object(ingestao.time, "sleep") as dormir,
        ):
            with self.assertRaisesRegex(RuntimeError, "após 3 tentativas"):
                ingestao.gerar_embeddings_e_salvar(
                    [{"conteudo_embedding": "Artigo de teste"}],
                    max_retries=3,
                )

        self.assertEqual(client.models.embed_content.call_count, 3)
        self.assertEqual(dormir.call_args_list, [call(60), call(60)])


if __name__ == "__main__":
    unittest.main()
