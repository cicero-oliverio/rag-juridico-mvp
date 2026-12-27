import os
import hmac
import streamlit as st
from dotenv import load_dotenv
from pathlib import Path
from agente import executar_fluxo_juridico, gerar_docx

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

st.set_page_config(
    page_title="Agente Jurídico RAG - Petições e Enquadramento",
    page_icon="⚖️",
    layout="wide"
)

def verificar_autenticacao() -> bool:
    senha_correta = os.getenv("APP_PASSWORD")
    if not senha_correta:
        st.error("⚠️ Variável APP_PASSWORD não configurada nos Secrets / .env.")
        st.stop()

    if st.session_state.get("autenticado"):
        return True

    st.title("🔒 Acesso Restrito — Agente Jurídico RAG")
    st.caption("Digite a senha de acesso para utilizar o sistema.")

    with st.form("form_login"):
        senha_digitada = st.text_input("Senha de acesso:", type="password")
        entrar = st.form_submit_button("Entrar", type="primary")

    if entrar:
        if hmac.compare_digest(senha_digitada, senha_correta):
            st.session_state["autenticado"] = True
            st.rerun()
        else:
            st.error("Senha incorreta.")

    return False

if not verificar_autenticacao():
    st.stop()

# --- APLICAÇÃO PRINCIPAL (SÓ CARREGA APÓS LOGIN) ---
st.title("⚖️ Agente Jurídico RAG — Enquadramento e Petições")
st.caption("Busca Híbrida Dupla (Material + Processual) com Silogismo Jurídico")

with st.sidebar:
    st.header("⚙️ Configuração da Peça")
    modo_operacao = st.radio(
        "Modo de Saída:",
        ["Minuta de Petição Completa", "Parecer de Enquadramento"]
    )
    area_opcao = st.selectbox(
        "Vara / Área do Direito:",
        ["Automática (IA detecta)", "Civel", "Criminal", "Familia", "Previdenciario", "Trabalhista"]
    )
    if modo_operacao == "Minuta de Petição Completa":
        tipo_peca = st.selectbox(
            "Tipo de Peça:",
            ["Petição Inicial", "Contestação / Defesa", "Requerimento Administrativo (INSS)", "Pedido de Medida Protetiva / Urgência"]
        )
        polo_cliente = st.selectbox(
            "Polo do Cliente:",
            ["Autor / Requerente", "Réu / Requerido"]
        )
    else:
        tipo_peca = "Parecer"
        polo_cliente = "Consulente"

    st.divider()
    if st.button("Sair / Bloquear Tela", use_container_width=True):
        st.session_state["autenticado"] = False
        st.rerun()

relato = st.text_area(
    "Descreva detalhadamente os fatos do caso, datas, valores e o objetivo do cliente:",
    height=200,
    placeholder="Ex: Em 10/11/2026, o autor adquiriu pela internet um notebook gamer no valor de R$ 5.400,00..."
)

if st.button("Gerar Análise / Minuta Fundamentada", type="primary"):
    if not relato.strip():
        st.warning("Por favor, descreva os fatos do caso antes de gerar.")
    else:
        with st.spinner("Executando triagem, busca dupla na legislação e raciocínio jurídico..."):
            try:
                plano, artigos, resultado_texto = executar_fluxo_juridico(
                    relato, area_opcao, modo_operacao, tipo_peca, polo_cliente
                )

                st.divider()
                col_res, col_dl = st.columns([3, 1])
                with col_res:
                    titulo_exibicao = tipo_peca if modo_operacao == "Minuta de Petição Completa" else "Parecer Jurídico"
                    st.subheader(f"📄 {titulo_exibicao}")
                with col_dl:
                    if artigos:
                        docx_buffer = gerar_docx(resultado_texto)
                        st.download_button(
                            label="📥 Baixar em Word (.docx)",
                            data=docx_buffer,
                            file_name="minuta_juridica_rag.docx",
                            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            use_container_width=True
                        )

                st.markdown(resultado_texto)

                if artigos:
                    with st.expander(f"🔍 Auditoria RAG: Ver {len(artigos)} artigos usados como base"):
                        st.json(plano)
                        for art in artigos:
                            st.markdown(f"**{art.get('diploma')} ({art.get('numero_lei')}) - Art. {art.get('artigo')}** | Score RRF: `{art.get('score_rrf', 0.0):.4f}`")
                            st.caption(art.get("hierarquia", ""))
                            st.write(art.get("texto_oficial", ""))
                            st.markdown("---")
            except Exception as e:
                st.error(f"Erro durante a execução: {e}")
