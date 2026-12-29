import os
import unittest
from unittest.mock import Mock, patch

import requests
import ingestao

os.environ.setdefault("SUPABASE_URL", "https://example.supabase.co")
os.environ.setdefault("SUPABASE_KEY", "test-key")
os.environ.setdefault("GEMINI_API_KEY", "test-key")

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


if __name__ == "__main__":
    unittest.main()
