import io
import os
import unittest
from unittest.mock import Mock, patch

from docx import Document

# Configurar ambiente de teste ANTES de importar módulos que usam config
os.environ.update({
    "GEMINI_API_KEY": "test-key",
    "GEMINI_API_KEY_2": "",
    "SUPABASE_URL": "https://example.supabase.co",
    "SUPABASE_KEY": "test-key",
    "APP_PASSWORD": "test-password",
})

import leitor_documentos
from leitor_documentos import MAX_PDF_SIZE_BYTES
from config import _reset_settings_cache, _override_settings


class TestLeitorDocumentos(unittest.TestCase):
    def test_extrai_paragrafos_e_celulas_de_docx(self):
        documento = Document()
        documento.add_paragraph("Cláusula primeira")
        tabela = documento.add_table(rows=1, cols=2)
        tabela.cell(0, 0).text = "Prazo"
        tabela.cell(0, 1).text = "12 meses"
        buffer = io.BytesIO()
        documento.save(buffer)

        texto = leitor_documentos.extrair_texto_docx(buffer.getvalue())

        self.assertIn("Cláusula primeira", texto)
        self.assertIn("Prazo | 12 meses", texto)

    def test_processa_docx_localmente(self):
        arquivo = Mock(name="contrato.DOCX")
        arquivo.name = "contrato.DOCX"
        arquivo.getvalue.return_value = b"conteudo-docx"

        with patch.object(
            leitor_documentos,
            "extrair_texto_docx",
            return_value="texto extraído",
        ) as extrair:
            resultado = leitor_documentos.processar_arquivo_enviado(arquivo)

        self.assertEqual(resultado, "texto extraído")
        extrair.assert_called_once_with(b"conteudo-docx")

    def test_pdf_e_enviado_com_mime_type_correto(self):
        arquivo = Mock(name="contrato.PDF")
        arquivo.name = "contrato.PDF"
        arquivo.getvalue.return_value = b"%PDF-1.7\nconteudo-pdf"

        with patch.object(
            leitor_documentos,
            "extrair_texto_multimodal",
            return_value="texto do PDF",
        ) as extrair:
            resultado = leitor_documentos.processar_arquivo_enviado(arquivo)

        self.assertEqual(resultado, "texto do PDF")
        extrair.assert_called_once_with(b"%PDF-1.7\nconteudo-pdf", "application/pdf")

    def test_processar_arquivo_enviado_rejeita_pdf_invalido(self):
        arquivo = Mock(name="falso.pdf")
        arquivo.name = "falso.pdf"
        arquivo.getvalue.return_value = b"nao e um pdf"

        with self.assertRaises(ValueError):
            leitor_documentos.processar_arquivo_enviado(arquivo)

    def test_pdf_rejeita_arquivo_invalido_vazio_e_maior_que_o_limite(self):
        for conteudo in (
            b"",
            b"nao e pdf",
            b"%PDF-1.7\n" + b"x" * MAX_PDF_SIZE_BYTES,
        ):
            with self.subTest(tamanho=len(conteudo)):
                with self.assertRaises(ValueError):
                    leitor_documentos.extrair_texto_pdf(conteudo)

    def test_pdf_valido_chama_extrator_multimodal(self):
        with patch.object(
            leitor_documentos,
            "extrair_texto_multimodal",
            return_value="texto do PDF",
        ) as extrair:
            resultado = leitor_documentos.extrair_texto_pdf(b"%PDF-1.7\nconteudo")

        self.assertEqual(resultado, "texto do PDF")
        extrair.assert_called_once_with(b"%PDF-1.7\nconteudo", "application/pdf")

    def test_pdf_digital_e_extraido_localmente_sem_chamar_gemini(self):
        texto_longo = "Cláusula primeira do contrato de prestação de serviços. " * 3
        with (
            patch.object(
                leitor_documentos,
                "extrair_texto_pdf_local",
                return_value=texto_longo,
            ),
            patch.object(
                leitor_documentos,
                "extrair_texto_multimodal",
            ) as extrair_multimodal,
        ):
            resultado = leitor_documentos.extrair_texto_pdf(b"%PDF-1.7\nconteudo")

        self.assertEqual(resultado, texto_longo)
        extrair_multimodal.assert_not_called()

    def test_pdf_escaneado_com_pouco_texto_faz_fallback_para_gemini(self):
        with (
            patch.object(
                leitor_documentos,
                "extrair_texto_pdf_local",
                return_value="p. 1",
            ),
            patch.object(
                leitor_documentos,
                "extrair_texto_multimodal",
                return_value="texto via OCR",
            ) as extrair_multimodal,
        ):
            resultado = leitor_documentos.extrair_texto_pdf(b"%PDF-1.7\nconteudo")

        self.assertEqual(resultado, "texto via OCR")
        extrair_multimodal.assert_called_once_with(b"%PDF-1.7\nconteudo", "application/pdf")

    def test_extrair_texto_pdf_local_retorna_vazio_em_erro(self):
        with patch.object(
            leitor_documentos,
            "PdfReader",
            side_effect=RuntimeError("PDF corrompido"),
        ):
            resultado = leitor_documentos.extrair_texto_pdf_local(b"%PDF-1.7\ninvalido")

        self.assertEqual(resultado, "")

    def test_extrair_texto_pdf_local_junta_paginas(self):
        pagina_1 = Mock()
        pagina_1.extract_text.return_value = "Página um"
        pagina_2 = Mock()
        pagina_2.extract_text.return_value = "Página dois"
        leitor = Mock(is_encrypted=False, pages=[pagina_1, pagina_2])

        with patch.object(leitor_documentos, "PdfReader", return_value=leitor):
            resultado = leitor_documentos.extrair_texto_pdf_local(b"%PDF-1.7\nok")

        self.assertEqual(resultado, "Página um\n\nPágina dois")

    def test_imagens_sao_enviadas_com_mime_type_correspondente(self):
        formatos = {
            "pagina.png": "image/png",
            "pagina.jpg": "image/jpeg",
            "pagina.jpeg": "image/jpeg",
            "pagina.webp": "image/webp",
        }
        with patch.object(
            leitor_documentos,
            "extrair_texto_multimodal",
            return_value="texto",
        ) as extrair:
            for nome, mime_type in formatos.items():
                with self.subTest(nome=nome):
                    arquivo = Mock()
                    arquivo.name = nome
                    arquivo.getvalue.return_value = b"imagem"

                    self.assertEqual(
                        leitor_documentos.processar_arquivo_enviado(arquivo),
                        "texto",
                    )
                    self.assertEqual(
                        extrair.call_args.args,
                        (b"imagem", mime_type),
                    )

    def test_rejeita_extensao_nao_suportada(self):
        arquivo = Mock(name="contrato.txt")
        arquivo.name = "contrato.txt"
        arquivo.getvalue.return_value = b"texto"

        with self.assertRaisesRegex(ValueError, "Formato não suportado"):
            leitor_documentos.processar_arquivo_enviado(arquivo)

    def test_leitura_multimodal_tenta_a_segunda_chave_apos_falha(self):
        primeira = Mock()
        primeira.models.generate_content.side_effect = RuntimeError("cota")
        segunda = Mock()
        segunda.models.generate_content.return_value.text = "  texto lido  "

        # Usar override temporário das settings para testar múltiplas chaves
        with _override_settings(
            gemini_api_key="chave-1",
            gemini_api_key_2="chave-2",
        ):
            with patch(
                "leitor_documentos.genai.Client",
                side_effect=[primeira, segunda],
            ) as criar_cliente:
                resultado = leitor_documentos.extrair_texto_multimodal(
                    b"imagem",
                    "image/png",
                )

        self.assertEqual(resultado, "texto lido")
        self.assertEqual(criar_cliente.call_count, 2)

    def test_leitura_multimodal_sem_chaves_falha_explicitamente(self):
        # Usar override temporário das settings para testar sem chaves
        with _override_settings(gemini_api_key="", gemini_api_key_2=""):
            with self.assertRaisesRegex(ValueError, "GEMINI_API_KEY"):
                leitor_documentos.extrair_texto_multimodal(
                    b"pdf",
                    "application/pdf",
                )
        # Resetar cache para não afetar outros testes
        _reset_settings_cache()


if __name__ == "__main__":
    unittest.main()
