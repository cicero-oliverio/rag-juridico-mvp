import os
import io
import logging
from docx import Document
from google import genai
from google.genai import types
from pypdf import PdfReader
from config import DEFAULT_GEMINI_TEXT_MODEL, obter_chaves_gemini

logger = logging.getLogger(__name__)

MAX_PDF_SIZE_BYTES = 20 * 1024 * 1024
MAX_EXTRACTED_TEXT_CHARS = 60_000
MIN_LOCAL_PDF_CHARS = 80


def extrair_texto_docx(file_bytes: bytes) -> str:
    doc = Document(io.BytesIO(file_bytes))
    partes = []
    for p in doc.paragraphs:
        if p.text.strip():
            partes.append(p.text.strip())
    for tabela in doc.tables:
        for linha in tabela.rows:
            celulas = [c.text.strip() for c in linha.cells if c.text.strip()]
            if celulas:
                partes.append(" | ".join(celulas))
    return "\n".join(partes)

def extrair_texto_multimodal(file_bytes: bytes, mime_type: str) -> str:
    chaves = obter_chaves_gemini()
    if not chaves:
        raise ValueError("Chave GEMINI_API_KEY necessária para leitura de PDF e Imagens.")

    prompt_extracao = (
        "Transcreva integralmente e com máxima fidelidade o conteúdo deste documento jurídico. "
        "Preserve endereçamento, número do processo, nomes e posições das partes, títulos, "
        "numeração, parágrafos, citações legais, fatos, pedidos, decisões, valores, datas, "
        "prazos, cláusulas e assinaturas. Não resuma, não complete trechos ausentes e não "
        "omita conteúdo; marque como [ilegível] qualquer trecho que não consiga ler."
    )

    ultimo_erro = None
    for idx, chave in enumerate(chaves, start=1):
        try:
            client = genai.Client(api_key=chave)
            resp = client.models.generate_content(
                model=os.getenv("GEMINI_TEXT_MODEL", DEFAULT_GEMINI_TEXT_MODEL),
                contents=[
                    types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
                    prompt_extracao
                ],
                config=types.GenerateContentConfig(temperature=0.0)
            )
            if resp.text:
                return resp.text.strip()
        except Exception as e:
            logger.warning("Falha na leitura multimodal (chave Gemini %d): %s", idx, e)
            ultimo_erro = e
            continue

    raise RuntimeError(f"Não foi possível ler o arquivo via Gemini Multimodal: {ultimo_erro}")


def extrair_texto_pdf_local(file_bytes: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(file_bytes))
        if reader.is_encrypted:
            reader.decrypt("")
        partes = []
        for pagina in reader.pages:
            texto_pagina = (pagina.extract_text() or "").strip()
            if texto_pagina:
                partes.append(texto_pagina)
        return "\n\n".join(partes).strip()
    except Exception as erro:
        logger.warning("Extração local de PDF falhou (%s); tentando Gemini OCR.", type(erro).__name__)
        return ""


def extrair_texto_pdf(file_bytes: bytes) -> str:
    if not file_bytes:
        raise ValueError("O arquivo PDF está vazio.")
    if len(file_bytes) > MAX_PDF_SIZE_BYTES:
        raise ValueError("O PDF deve ter no máximo 20 MB.")
    if b"%PDF-" not in file_bytes[:1024]:
        raise ValueError("O arquivo enviado não parece ser um PDF válido.")

    texto_local = extrair_texto_pdf_local(file_bytes)
    if len(texto_local) >= MIN_LOCAL_PDF_CHARS:
        logger.info("PDF extraído localmente via pypdf (%d caracteres).", len(texto_local))
        return texto_local

    logger.info(
        "PDF sem texto selecionável suficiente (%d caracteres); usando Gemini OCR.",
        len(texto_local),
    )
    return extrair_texto_multimodal(file_bytes, "application/pdf")


def processar_arquivo_enviado(uploaded_file) -> str:
    nome = uploaded_file.name.lower()
    file_bytes = uploaded_file.getvalue()

    if nome.endswith(".docx"):
        return extrair_texto_docx(file_bytes)
    elif nome.endswith(".pdf"):
        return extrair_texto_pdf(file_bytes)
    elif nome.endswith(".png"):
        return extrair_texto_multimodal(file_bytes, "image/png")
    elif nome.endswith((".jpg", ".jpeg")):
        return extrair_texto_multimodal(file_bytes, "image/jpeg")
    elif nome.endswith(".webp"):
        return extrair_texto_multimodal(file_bytes, "image/webp")
    else:
        raise ValueError("Formato não suportado. Envie .docx, .pdf, .png, .jpg ou .webp.")
