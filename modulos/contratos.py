import hashlib
from datetime import datetime
import streamlit as st
from agente import executar_fluxo_juridico
from comparador_contratos import comparar_textos, formatar_diff_para_auditoria
from config import OPCOES_AREA_FILTRO
from leitor_documentos import (
    MAX_EXTRACTED_TEXT_CHARS,
    MAX_PDF_SIZE_BYTES,
    processar_arquivo_enviado,
)


def renderizar_contratos(provedor_ia: str, renderizar_resultado_fn):
    upload_id = st.session_state.setdefault("contratos_upload_id", 0)
    st.markdown("""
    <div class="saas-hero">
        <span class="saas-badge">VISÃO MULTIMODAL • AUDITORIA DE RISCO</span>
        <h1>📑 Análise de Contratos e Documentos</h1>
        <p>Envie contratos em PDF, Word (.docx) ou fotos de páginas para identificar cláusulas abusivas, omissões e riscos legais.</p>
    </div>
    """, unsafe_allow_html=True)

    aba_auditoria, aba_comparacao = st.tabs([
        "🔍 Auditoria de Contrato",
        "🆚 Comparar Versões (v1 × v2)",
    ])

    with aba_auditoria:
        st.markdown(
            '<div class="privacy-notice"><strong>Antes de enviar:</strong> DOCX e PDFs digitais '
            "são lidos localmente; imagens e PDFs escaneados vão ao Gemini para OCR. "
            "O texto extraído ou colado pode ser enviado aos provedores de IA configurados "
            "para auditoria.</div>",
            unsafe_allow_html=True,
        )
        with st.expander("Detalhes sobre privacidade, provedores e armazenamento"):
            st.markdown(
                "Arquivos `.docx` são processados localmente. PDFs e imagens são enviados ao "
                "Gemini para transcrição. Durante a auditoria, o conteúdo é enviado ao provedor "
                "selecionado (ou fallback configurado: Gemini → OpenRouter → NVIDIA NIM → Groq). "
                "Termos de busca e embeddings derivados vão ao Supabase; o arquivo e o texto "
                "integral não são gravados lá. Não envie documentos sem autorização."
            )

        c_up, c_cfg = st.columns([2, 1])
        with c_up:
            arquivo = st.file_uploader(
                "Anexar arquivo (PDF, Word .docx, PNG, JPG, WEBP):",
                type=["pdf", "docx", "png", "jpg", "jpeg", "webp"],
                max_upload_size=MAX_PDF_SIZE_BYTES // (1024 * 1024),
                key=f"contratos_upload_{upload_id}",
            )
            hash_arquivo = (
                hashlib.sha256(arquivo.getvalue()).hexdigest()
                if arquivo is not None
                else None
            )
            hash_consentimento = hash_arquivo or "sem_arquivo"
            consentimento = st.checkbox(
                "Autorizo o envio do documento/texto aos provedores de IA configurados para extração e auditoria.",
                key=f"contratos_consentimento_{hash_consentimento}",
            )
            if arquivo is not None:
                if st.button("📄 Ler e Transcrever Documento Anexado", type="primary", use_container_width=True):
                    if not consentimento:
                        st.warning("Confirme a autorização de envio aos serviços de IA antes de ler o arquivo.")
                    else:
                        with st.spinner(f"Extraindo cláusulas de {arquivo.name}..."):
                            try:
                                extraido = processar_arquivo_enviado(arquivo)
                                if len(extraido) > MAX_EXTRACTED_TEXT_CHARS:
                                    raise ValueError(
                                        "O texto extraído excede 60.000 caracteres. "
                                        "Envie um trecho menor ou as cláusulas principais."
                                    )
                                st.session_state["texto_contrato"] = extraido
                                st.success(f"Documento lido com sucesso ({len(extraido)} caracteres)!")
                                st.rerun()
                            except (RuntimeError, ValueError) as e:
                                st.error(f"Falha ao ler arquivo: {e}")

        with c_cfg:
            area_doc = st.selectbox("Natureza do Contrato:", OPCOES_AREA_FILTRO)
            posicao_cliente = st.text_input("Quem você representa / Objetivo:", placeholder="Ex: Sou o locatário; verificar multa")

        texto_doc = st.text_area(
            "Conteúdo extraído do contrato (ou cole o texto diretamente aqui):",
            value=st.session_state["texto_contrato"],
            height=210,
            placeholder="O texto transcrito do PDF/Imagem/Word aparecerá aqui..."
        )
        st.session_state["texto_contrato"] = texto_doc

        col_aud, col_limpar = st.columns([4, 1])
        with col_aud:
            auditar = st.button("🔍 Auditar Cláusulas e Riscos Legais", type="primary", use_container_width=True)
        with col_limpar:
            if st.button("🧹 Limpar", key="clr_contrato", use_container_width=True):
                st.session_state["texto_contrato"] = ""
                st.session_state.pop("ultimo_doc", None)
                st.session_state["contratos_upload_id"] = upload_id + 1
                st.rerun()

        if auditar:
            if not texto_doc.strip():
                st.warning("Anexe um documento e clique em Ler, ou cole o texto do contrato acima.")
            elif not consentimento:
                st.warning("Confirme a autorização de envio aos serviços de IA antes de auditar.")
            elif len(texto_doc) > MAX_EXTRACTED_TEXT_CHARS:
                st.warning("O texto do contrato excede 60.000 caracteres. Reduza o conteúdo para continuar.")
            else:
                contexto_completo = f"OBJETIVO / PARTE REPRESENTADA: {posicao_cliente or 'Análise imparcial'}\n\nTEXTO DO CONTRATO:\n{texto_doc}"
                with st.status("Auditando cláusulas à luz da legislação...", expanded=True) as status:
                    try:
                        plano, artigos, txt_out, motor = executar_fluxo_juridico(
                            contexto_completo, area_doc, "Auditoria de Contrato (Riscos e Cláusulas)", "Auditoria Contratual", "Consulente", provedor_ia
                        )
                        if not artigos:
                            st.session_state.pop("ultimo_doc", None)
                            st.warning(txt_out)
                            status.update(label="⚠️ Nenhum artigo encontrado", state="complete", expanded=False)
                        else:
                            reg = {
                                "horario": datetime.now().strftime("%H:%M:%S"),
                                "titulo": f"Auditoria Contratual ({', '.join(plano.get('areas', []))})",
                                "relato": contexto_completo,
                                "plano": plano,
                                "artigos": artigos,
                                "texto": txt_out,
                                "motor": motor
                            }
                            st.session_state["historico"].insert(0, reg)
                            st.session_state["ultimo_doc"] = reg
                            status.update(label="✅ Auditoria concluída!", state="complete", expanded=False)
                    except Exception as e:
                        status.update(label="❌ Erro na auditoria", state="error")
                        st.error(f"Não foi possível concluir a auditoria: {e}")

        if "ultimo_doc" in st.session_state:
            st.warning(
                "Análise preliminar: confira cláusulas, valores, prazos e referências legais "
                "com profissional habilitado antes de assinar ou enviar contraproposta."
            )
            renderizar_resultado_fn(st.session_state["ultimo_doc"], "contrato")

    with aba_comparacao:
        st.caption(
            "A comparação abaixo é feita 100% localmente usando `difflib`, sem enviar "
            "as versões a provedores de IA. Isso ajuda a identificar rapidamente "
            "cláusulas alteradas e economiza tokens caso decida auditar apenas as mudanças."
        )
        col_v1, col_v2 = st.columns(2)
        with col_v1:
            texto_v1 = st.text_area(
                "Versão original (v1):",
                height=240,
                placeholder="Cole aqui o texto da versão original do contrato...",
                key="contrato_diff_v1",
            )
        with col_v2:
            texto_v2 = st.text_area(
                "Versão revisada (v2):",
                height=240,
                placeholder="Cole aqui o texto da versão revisada/contraproposta...",
                key="contrato_diff_v2",
            )

        if st.button("🆚 Comparar versões", type="primary", use_container_width=True, key="btn_comparar_contratos"):
            if not texto_v1.strip() or not texto_v2.strip():
                st.warning("Cole o texto das duas versões (v1 e v2) para comparar.")
                st.session_state.pop("ultimo_diff_contrato", None)
            else:
                st.session_state["ultimo_diff_contrato"] = comparar_textos(texto_v1, texto_v2)

        resultado_diff = st.session_state.get("ultimo_diff_contrato")
        if resultado_diff:
            m1, m2, m3 = st.columns(3)
            m1.metric("Similaridade", f"{resultado_diff['similaridade'] * 100:.1f}%")
            m2.metric("Linhas adicionadas", resultado_diff["adicionadas"])
            m3.metric("Linhas removidas", resultado_diff["removidas"])

            if resultado_diff["identicos"]:
                st.success("As duas versões são idênticas linha a linha.")
            else:
                st.code(resultado_diff["unified_diff"], language="diff")
                cd1, cd2 = st.columns(2)
                with cd1:
                    st.download_button(
                        label="📥 Baixar diff (.diff)",
                        data=resultado_diff["unified_diff"].encode("utf-8"),
                        file_name="comparacao_contrato.diff",
                        mime="text/plain",
                        use_container_width=True,
                        key="dl_diff_contrato",
                    )
                with cd2:
                    if st.button(
                        "↪️ Enviar alterações para aba de Auditoria",
                        use_container_width=True,
                        key="btn_diff_para_auditoria",
                    ):
                        st.session_state["texto_contrato"] = formatar_diff_para_auditoria(resultado_diff)
                        st.info("Alterações copiadas para a aba **Auditoria de Contrato**. Confirme o consentimento lá para auditar com IA.")
