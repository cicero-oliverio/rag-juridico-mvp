from datetime import datetime
import streamlit as st
from agente import executar_fluxo_juridico
from leitor_documentos import processar_arquivo_enviado

def renderizar_contratos(provedor_ia: str, renderizar_resultado_fn):
    st.markdown("""
    <div class="saas-hero">
        <span class="saas-badge">VISÃO MULTIMODAL • AUDITORIA DE RISCO</span>
        <h1>📑 Análise de Contratos e Documentos</h1>
        <p>Envie contratos em PDF, Word (.docx) ou fotos de páginas para identificar cláusulas abusivas, omissões e riscos legais.</p>
    </div>
    """, unsafe_allow_html=True)

    c_up, c_cfg = st.columns([2, 1])
    with c_up:
        arquivo = st.file_uploader(
            "Anexar arquivo (PDF, Word .docx, PNG, JPG, WEBP):",
            type=["pdf", "docx", "png", "jpg", "jpeg", "webp"]
        )
        if arquivo is not None:
            if st.button("📄 Ler e Transcrever Documento Anexado", type="primary", use_container_width=True):
                with st.spinner(f"Extraindo cláusulas de {arquivo.name}..."):
                    try:
                        extraido = processar_arquivo_enviado(arquivo)
                        st.session_state["texto_contrato"] = extraido
                        st.success(f"Documento lido com sucesso ({len(extraido)} caracteres)!")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Falha ao ler arquivo: {e}")

    with c_cfg:
        area_doc = st.selectbox("Natureza do Contrato:", ["Automática (IA detecta)", "Civel", "Trabalhista", "Familia", "Previdenciario"])
        posicao_cliente = st.text_input("Quem você representa / Objetivo:", placeholder="Ex: Sou o locatário; verificar multa")

    texto_doc = st.text_area(
        "Conteúdo extraído do contrato (ou cole o texto diretamente aqui):",
        value=st.session_state["texto_contrato"],
        height=210,
        placeholder="O texto transcrito do PDF/Imagem/Word aparecerá aqui..."
    )
    st.session_state["texto_contrato"] = texto_doc

    if st.button("🔍 Auditar Cláusulas e Riscos Legais", type="primary", use_container_width=True):
        if not texto_doc.strip():
            st.warning("Anexe um documento e clique em Ler, ou cole o texto do contrato acima.")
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
                    st.error(f"Erro: {e}")

    if "ultimo_doc" in st.session_state:
        renderizar_resultado_fn(st.session_state["ultimo_doc"], "contrato")
