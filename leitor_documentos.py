import os
import io
from docx import Document
from google import genai
from google.genai import types

MAX_PDF_SIZE_BYTES = 20 * 1024 * 1024
MAX_EXTRACTED_TEXT_CHARS = 60_000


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
    chaves = [k for k in [os.getenv("GEMINI_API_KEY"), os.getenv("GEMINI_API_KEY_2")] if k]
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
    for chave in chaves:
        try:
            client = genai.Client(api_key=chave)
            resp = client.models.generate_content(
                model=os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite"),
                contents=[
                    types.Part.from_bytes(data=file_bytes, mime_type=mime_type),
                    prompt_extracao
                ],
                config=types.GenerateContentConfig(temperature=0.0)
            )
            if resp.text:
                return resp.text.strip()
        except Exception as e:
            ultimo_erro = e
            continue

    raise RuntimeError(f"Não foi possível ler o arquivo via Gemini Multimodal: {ultimo_erro}")


def extrair_texto_pdf(file_bytes: bytes) -> str:
    if not file_bytes:
        raise ValueError("O arquivo PDF está vazio.")
    if len(file_bytes) > MAX_PDF_SIZE_BYTES:
        raise ValueError("O PDF deve ter no máximo 20 MB.")
    if b"%PDF-" not in file_bytes[:1024]:
        raise ValueError("O arquivo enviado não parece ser um PDF válido.")
    return extrair_texto_multimodal(file_bytes, "application/pdf")


def processar_arquivo_enviado(uploaded_file) -> str:
    nome = uploaded_file.name.lower()
    file_bytes = uploaded_file.getvalue()

    if nome.endswith(".docx"):
        return extrair_texto_docx(file_bytes)
    elif nome.endswith(".pdf"):
        return extrair_texto_multimodal(file_bytes, "application/pdf")
    elif nome.endswith(".png"):
        return extrair_texto_multimodal(file_bytes, "image/png")
    elif nome.endswith((".jpg", ".jpeg")):
        return extrair_texto_multimodal(file_bytes, "image/jpeg")
    elif nome.endswith(".webp"):
        return extrair_texto_multimodal(file_bytes, "image/webp")
    else:
        raise ValueError("Formato não suportado. Envie .docx, .pdf, .png, .jpg ou .webp.")
