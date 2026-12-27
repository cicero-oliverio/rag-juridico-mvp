import os
import hmac
import json
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv
from agente import gerar_docx, obter_estatisticas_base
from modulos.peticoes import renderizar_peticoes
from modulos.contratos import renderizar_contratos
from modulos.pesquisa_acervo import renderizar_pesquisa, renderizar_acervo

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

st.set_page_config(
    page_title="LexRAG — Plataforma de Inteligência Jurídica",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    @import url('https://googleapis.com');
    html, body, [class*="css"] { font-family: 'Plus Jakarta Sans', sans-serif; }
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}

    section[data-testid="stSidebar"] div[role="radiogroup"] > label {
        background-color: transparent;
        padding: 10px 14px;
        border-radius: 8px;
        margin-bottom: 4px;
        border: 1px solid transparent;
        transition: all 0.2s ease;
        font-weight: 500;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] > label:hover {
        background-color: rgba(27, 54, 93, 0.08);
        border-color: rgba(27, 54, 93, 0.15);
    }
    .saas-hero {
        background: linear-gradient(120deg, #0F172A 0%, #1E3A8A 65%, #172554 100%);
        padding: 1.6rem 2rem;
        border-radius: 14px;
        box-shadow: 0 10px 30px -10px rgba(15, 23, 42, 0.35);
        color: #FFFFFF;
        margin-bottom: 1.4rem;
        position: relative;
        overflow: hidden;
    }
    .saas-hero::after {
        content: ""; position: absolute; bottom: 0; left: 0; right: 0; height: 4px;
        background: linear-gradient(90deg, #D97706, #FBBF24, #D97706);
    }
    .saas-badge {
        display: inline-block; background: rgba(251, 191, 36, 0.15); color: #FCD34D;
        border: 1px solid rgba(251, 191, 36, 0.35); padding: 2px 10px; border-radius: 999px;
        font-size: 0.72rem; font-weight: 600; letter-spacing: 0.05em; margin-bottom: 0.5rem;
    }
    .saas-hero h1 { color: #FFFFFF !important; font-size: 1.65rem; font-weight: 700; margin: 0; }
    .saas-hero p { color: #CBD5E1; font-size: 0.92rem; margin: 0.3rem 0 0 0; }
    .stat-card {
        background: #FFFFFF; border: 1px solid #E2E8F0; border-left: 4px solid #D97706;
        border-radius: 10px; padding: 1rem 1.2rem; box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
    }
    .stat-label { font-size: 0.75rem; font-weight: 600; color: #64748B; text-transform: uppercase; }
    .stat-num { font-size: 1.4rem; font-weight: 700; color: #0F172A; margin-top: 0.15rem; }
    .folha-peticao {
        background-color: #FFFFFF; padding: 2.3rem 2.8rem; border-radius: 10px;
        border: 1px solid #E2E8F0; box-shadow: 0 12px 32px rgba(15, 23, 42, 0.06);
        font-family: 'Lora', Georgia, serif; font-size: 1.02rem; line-height: 1.75; color: #1E293B;
    }
</style>
""", unsafe_allow_html=True)

def verificar_autenticacao() -> bool:
    senha_correta = os.getenv("APP_PASSWORD")
    if not senha_correta:
        st.error("⚠️ Variável APP_PASSWORD não configurada nos Secrets / .env.")
        st.stop()
    if st.session_state.get("autenticado"):
        return True

    _, col_centro, _ = st.columns([1, 1.15, 1])
    with col_centro:
        st.markdown("""
        <div class="saas-hero" style="text-align: center; margin-top: 3rem;">
            <span class="saas-badge">ACESSO RESTRITO</span>
            <h1>⚖️ LexRAG Jurídico</h1>
            <p>Workspace de Inteligência, Auditoria e Redação Forense</p>
        </div>
        """, unsafe_allow_html=True)
        with st.container(border=True):
            with st.form("form_login"):
                senha_digitada = st.text_input("Senha de acesso:", type="password")
                entrar = st.form_submit_button("Entrar no Workspace", type="primary", use_container_width=True)
            if entrar:
                if hmac.compare_digest(senha_digitada, senha_correta):
                    st.session_state["autenticado"] = True
                    st.rerun()
                else:
                    st.error("Senha incorreta.")
    return False

if not verificar_autenticacao():
    st.stop()

for chave, padrao in [
    ("historico", []),
    ("menu_atual", "🏠 Visão Geral"),
    ("texto_peticao", ""),
    ("texto_contrato", ""),
    ("texto_pesquisa", "")
]:
    if chave not in st.session_state:
        st.session_state[chave] = padrao

@st.cache_data(ttl=600)
def carregar_metricas():
    return obter_estatisticas_base()

stats = carregar_metricas()

def botao_copiar_js(texto_para_copiar: str, key_id: str = "btn-copy"):
    texto_json = json.dumps(texto_para_copiar)
    html_code = f"""
    <button id="{key_id}" onclick="copiar_{key_id}()" style="
        width: 100%; height: 38px; background-color: #FFFFFF; color: #0F172A;
        border: 1px solid #CBD5E1; border-radius: 8px;
        font-family: 'Plus Jakarta Sans', sans-serif; font-size: 14px; font-weight: 600; cursor: pointer;
    ">📋 Copiar Texto</button>
    <script>
    function copiar_{key_id}() {{
        navigator.clipboard.writeText({texto_json}).then(() => {{
            const btn = document.getElementById('{key_id}');
            btn.innerText = '✅ Copiado!';
            setTimeout(() => {{ btn.innerText = '📋 Copiar Texto'; }}, 2500);
        }});
    }}
    </script>
    """
    components.html(html_code, height=45)

def renderizar_resultado(registro: dict, prefixo_key: str):
    st.divider()
    aba_doc, aba_arts = st.tabs([
        "📄 Documento / Parecer Gerado",
        f"🔍 Base Legal Aplicada ({len(registro['artigos'])} artigos)"
    ])
    with aba_doc:
        c_tit, c_cp, c_dl = st.columns([3, 1.1, 1.2])
        with c_tit:
            st.subheader(registro["titulo"])
            st.caption(f"🤖 Gerado via: **{registro.get('motor', 'Multi-LLM')}** • {registro['horario']}")
        with c_cp:
            botao_copiar_js(registro["texto"], key_id=f"cp_{prefixo_key}")
        with c_dl:
            if registro["artigos"]:
                st.download_button(
                    label="📥 Baixar Word (.docx)",
                    data=gerar_docx(registro["texto"]),
                    file_name=f"lexrag_{prefixo_key}.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    type="primary",
                    use_container_width=True,
                    key=f"dl_{prefixo_key}"
                )
        st.markdown(f'<div class="folha-peticao">\n\n{registro["texto"]}\n\n</div>', unsafe_allow_html=True)

    with aba_arts:
        st.json(registro["plano"])
        for art in registro["artigos"]:
            with st.container(border=True):
                c_a1, c_a2 = st.columns([4, 1])
                c_a1.markdown(f"**{art.get('diploma')} ({art.get('numero_lei')}) — Art. {art.get('artigo')}**")
                c_a2.caption(f"Score RRF: `{art.get('score_rrf', 0.0):.4f}`")
                st.caption(art.get("hierarquia", ""))
                st.write(art.get("texto_oficial", ""))

with st.sidebar:
    st.markdown("## ⚖️ LexRAG")
    st.caption("Inteligência Jurídica & RAG")
    st.divider()
    OPCOES_MENU = [
        "🏠 Visão Geral",
        "✍️ Redação de Petições",
        "📑 Análise de Contratos & Docs",
        "🔍 Pesquisa & Enquadramento",
        "📚 Acervo Legislativo"
    ]
    idx_atual = OPCOES_MENU.index(st.session_state["menu_atual"]) if st.session_state["menu_atual"] in OPCOES_MENU else 0
    menu_escolhido = st.radio("Navegação", OPCOES_MENU, index=idx_atual, label_visibility="collapsed")
    if menu_escolhido != st.session_state["menu_atual"]:
        st.session_state["menu_atual"] = menu_escolhido
        st.rerun()

    st.divider()
    st.markdown("### 🤖 Motor de IA")
    provedor_ia = st.selectbox(
        "Provedor preferido:",
        ["Automático (Fallback Inteligente)", "Gemini", "Groq", "NVIDIA NIM", "OpenRouter"],
        label_visibility="collapsed"
    )
    st.divider()
    if st.button("🔒 Bloquear Sessão", use_container_width=True):
        st.session_state["autenticado"] = False
        st.rerun()

pagina = st.session_state["menu_atual"]

if pagina == "🏠 Visão Geral":
    st.markdown("""
    <div class="saas-hero">
        <span class="saas-badge">WORKSPACE LEGALTECH</span>
        <h1>Bem-vindo ao LexRAG Jurídico</h1>
        <p>Selecione um fluxo de trabalho especializado abaixo ou acompanhe o status da sua base legislativa.</p>
    </div>
    """, unsafe_allow_html=True)

    k1, k2, k3 = st.columns(3)
    k1.markdown(f'<div class="stat-card"><div class="stat-label">📚 Artigos Indexados</div><div class="stat-num">{stats["total_artigos"]} artigos</div></div>', unsafe_allow_html=True)
    k2.markdown(f'<div class="stat-card"><div class="stat-label">🏛️ Diplomas Ativos</div><div class="stat-num">{len(stats["diplomas"])} códigos/leis</div></div>', unsafe_allow_html=True)
    k3.markdown(f'<div class="stat-card"><div class="stat-label">🗂️ Peças na Sessão</div><div class="stat-num">{len(st.session_state["historico"])} geradas</div></div>', unsafe_allow_html=True)

    st.write("")
    st.subheader("🚀 Fluxos de Trabalho Disponíveis")
    m1, m2, m3 = st.columns(3)
    with m1:
        with st.container(border=True):
            st.markdown("### ✍️ Redação de Petições")
            st.caption("Elabore iniciais, contestações e requerimentos com Silogismo Jurídico e exportação em Word.")
            if st.button("Abrir Redação →", key="go_pet", use_container_width=True, type="primary"):
                st.session_state["menu_atual"] = "✍️ Redação de Petições"
                st.rerun()
    with m2:
        with st.container(border=True):
            st.markdown("### 📑 Análise de Contratos")
            st.caption("Upload de PDF, Word (.docx) ou fotos para auditar cláusulas abusivas e riscos legais.")
            if st.button("Abrir Auditoria →", key="go_doc", use_container_width=True, type="primary"):
                st.session_state["menu_atual"] = "📑 Análise de Contratos & Docs"
                st.rerun()
    with m3:
        with st.container(border=True):
            st.markdown("### 🔍 Pesquisa Jurídica")
            st.caption("Mapeie rapidamente quais artigos da legislação fundamentam um caso concreto.")
            if st.button("Abrir Pesquisa →", key="go_pesq", use_container_width=True, type="primary"):
                st.session_state["menu_atual"] = "🔍 Pesquisa & Enquadramento"
                st.rerun()

    if st.session_state["historico"]:
        st.divider()
        st.subheader("🕒 Histórico Recente desta Sessão")
        for idx, item in enumerate(st.session_state["historico"]):
            with st.expander(f"[{item['horario']}] {item['titulo']} — {item['relato'][:80]}..."):
                st.markdown(item["texto"])
                st.download_button(
                    label="📥 Baixar (.docx)",
                    data=gerar_docx(item["texto"]),
                    file_name=f"historico_{idx+1}.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    key=f"hist_dash_{idx}"
                )

elif pagina == "✍️ Redação de Petições":
    renderizar_peticoes(provedor_ia, renderizar_resultado)

elif pagina == "📑 Análise de Contratos & Docs":
    renderizar_contratos(provedor_ia, renderizar_resultado)

elif pagina == "🔍 Pesquisa & Enquadramento":
    renderizar_pesquisa(provedor_ia, renderizar_resultado)

elif pagina == "📚 Acervo Legislativo":
    renderizar_acervo()
