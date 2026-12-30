import os
import hmac
import html
import json
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv
from agente import gerar_docx, obter_estatisticas_base
from modulos.peticoes import renderizar_analise_resposta_peca, renderizar_redacao_pecas
from modulos.contratos import renderizar_contratos
from modulos.pesquisa_acervo import renderizar_pesquisa, renderizar_acervo
from modulos.analise_decisoes_tjsp import renderizar_analise_decisoes

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

st.set_page_config(
    page_title="LexRAG — Legal Workspace",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded"
)

if "modo_escuro" not in st.session_state:
    st.session_state["modo_escuro"] = False

@st.cache_data
def carregar_css(modo_escuro: bool) -> str:
    base_dir = Path(__file__).parent
    css_path = base_dir / "estilo.css"
    if not css_path.exists():
        return ""
    css = css_path.read_text(encoding="utf-8")
    if modo_escuro:
        tema_path = base_dir / "tema_escuro.css"
        if tema_path.exists():
            css += "\n" + tema_path.read_text(encoding="utf-8")
    return css

css = carregar_css(st.session_state["modo_escuro"])
if css:
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)

def verificar_autenticacao() -> bool:
    senha_correta = os.getenv("APP_PASSWORD")
    cor_subtitulo = "#AAB8CA" if st.session_state["modo_escuro"] else "#64748B"
    if not senha_correta:
        st.error("⚠️ Variável APP_PASSWORD não configurada.")
        st.stop()
    if st.session_state.get("autenticado"):
        return True

    st.write("")
    _, col_c, _ = st.columns([1.2, 1, 1.2])
    with col_c:
        with st.container(border=True):
            st.markdown("<div style='text-align:center; font-size:2.4rem;'>⚖️</div>", unsafe_allow_html=True)
            st.markdown("<h3 style='text-align:center; margin:0;'>LexRAG Workspace</h3>", unsafe_allow_html=True)
            st.markdown(f"<p style='text-align:center; color:{cor_subtitulo}; font-size:0.85rem;'>Inteligência Jurídica & Automação Forense</p>", unsafe_allow_html=True)
            with st.form("form_login"):
                senha = st.text_input("Senha de acesso", type="password", placeholder="••••••••••••")
                ok = st.form_submit_button("Entrar no Sistema", type="primary", use_container_width=True)
            if ok:
                if hmac.compare_digest(senha, senha_correta):
                    st.session_state["autenticado"] = True
                    st.rerun()
                else:
                    st.error("Senha inválida.")
    return False

if not verificar_autenticacao():
    st.stop()

for k, v in [("historico", []), ("menu_idx", 0), ("texto_peticao", ""), ("texto_contrato", ""), ("texto_pesquisa", "")]:
    if k not in st.session_state:
        st.session_state[k] = v

@st.cache_data(ttl=600)
def carregar_metricas():
    return obter_estatisticas_base()

try:
    stats = carregar_metricas()
except Exception:
    st.warning("Não foi possível carregar as métricas da base legislativa.")
    stats = {"total_artigos": None, "diplomas": []}

def botao_copiar_js(texto: str, key_id: str = "cp"):
    texto_json = json.dumps(texto)
    fundo_botao = "#24364D" if st.session_state["modo_escuro"] else "#F8FAFC"
    cor_botao = "#E5EDF7" if st.session_state["modo_escuro"] else "#0F172A"
    cor_borda = "#34445A" if st.session_state["modo_escuro"] else "#CBD5E1"
    components.html(f"""
    <button id="{key_id}" onclick="copy_{key_id}()" style="
        width:100%; height:38px; background:{fundo_botao}; color:{cor_botao};
        border:1px solid {cor_borda}; border-radius:8px; font-family:sans-serif;
        font-size:13px; font-weight:600; cursor:pointer;
    ">📋 Copiar</button>
    <script>
    function copy_{key_id}() {{
        navigator.clipboard.writeText({texto_json}).then(() => {{
            const b = document.getElementById('{key_id}');
            b.innerText = '✅ Copiado!';
            setTimeout(() => {{ b.innerText = '📋 Copiar'; }}, 2200);
        }});
    }}
    </script>
    """, height=44)

def renderizar_resultado(registro: dict, prefixo: str):
    aba_doc, aba_arts = st.tabs(["📄 Documento / Minuta", f"📚 Base Legal ({len(registro['artigos'])})"])
    with aba_doc:
        c1, c2, c3 = st.columns([2.6, 1, 1.2])
        with c1:
            st.caption(f"🤖 **{registro.get('motor', 'Multi-LLM')}** • Gerado às {registro['horario']}")
        with c2:
            botao_copiar_js(registro["texto"], key_id=f"cp_{prefixo}")
        with c3:
            if registro["artigos"]:
                st.download_button(
                    label="📥 Baixar .docx",
                    data=gerar_docx(registro["texto"]),
                    file_name=f"lexrag_{prefixo}.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    type="primary",
                    use_container_width=True,
                    key=f"dl_{prefixo}"
                )
        texto_seguro = html.escape(registro["texto"])
        st.markdown(f'<div class="folha-documento">\n\n{texto_seguro}\n\n</div>', unsafe_allow_html=True)

    with aba_arts:
        with st.expander("🧠 Ver Triagem Jurídica da IA", expanded=False):
            st.json(registro["plano"])
        for art in registro["artigos"]:
            with st.container(border=True):
                ca, cb = st.columns([4, 1])
                ca.markdown(f"**{art.get('diploma')} ({art.get('numero_lei')}) — Art. {art.get('artigo')}**")
                cb.caption(f"Score: `{art.get('score_rrf', 0.0):.4f}`")
                st.caption(art.get("hierarquia", ""))
                st.write(art.get("texto_oficial", ""))

with st.sidebar:
    st.markdown("### ⚖️ LexRAG")
    st.caption("Workspace de inteligência jurídica")

    OPCOES = [
        "Visão geral",
        "Redação de Peças Processuais",
        "Análise de contratos",
        "Pesquisa jurídica",
        "Acervo legislativo",
        "Sentenças TJSP",
        "Analisar e responder a uma peça recebida",
    ]
    GRUPOS_MENU = [
        ("Início", [(0, "🏠", "Visão geral")]),
        ("Peças processuais", [
            (1, "✍️", "Redação de Peças Processuais"),
            (6, "📄", "Analisar e responder a uma peça recebida"),
        ]),
        ("Documentos", [
            (2, "📑", "Análise de contratos"),
        ]),
        ("Pesquisa", [
            (3, "🔎", "Pesquisa jurídica"),
            (4, "📚", "Acervo legislativo"),
            (5, "⚖️", "Sentenças TJSP"),
        ]),
    ]

    for titulo_grupo, itens in GRUPOS_MENU:
        st.markdown(
            f'<div class="sidebar-nav-heading">{titulo_grupo}</div>',
            unsafe_allow_html=True,
        )
        for indice, icone, rotulo in itens:
            if st.button(
                f"{icone}  {rotulo}",
                key=f"nav_page_{indice}",
                type="primary" if st.session_state["menu_idx"] == indice else "secondary",
                use_container_width=True,
            ):
                if st.session_state["menu_idx"] != indice:
                    st.session_state["menu_idx"] = indice
                    st.rerun()

    st.divider()
    st.markdown(
        '<div class="sidebar-nav-heading">Preferências</div>',
        unsafe_allow_html=True,
    )
    st.toggle("🌙 Modo escuro", key="modo_escuro")
    st.caption("MOTOR DE INTELIGÊNCIA")
    provedor_ia = st.selectbox("Motor:", ["Automático (Fallback Inteligente)", "Gemini", "Groq", "NVIDIA NIM", "OpenRouter"], label_visibility="collapsed")

    if st.button("🔒 Bloquear Sessão", use_container_width=True):
        st.session_state["autenticado"] = False
        st.rerun()

pagina = OPCOES[st.session_state["menu_idx"]]

if pagina == "Visão geral":
    st.markdown("""
    <div class="dashboard-hero">
        <div class="dashboard-eyebrow">LexRAG · Workspace jurídico</div>
        <h1 class="dashboard-title">Inteligência jurídica, em um só lugar.</h1>
        <p class="dashboard-copy">Acompanhe sua base legislativa e escolha um fluxo para pesquisar, redigir ou revisar documentos com mais clareza e agilidade.</p>
    </div>
    """, unsafe_allow_html=True)

    k1, k2, k3 = st.columns(3)
    total_artigos = stats["total_artigos"]
    total_diplomas = len(stats["diplomas"]) if total_artigos is not None else "—"
    ultima_atualizacao = stats.get("ultima_atualizacao")
    rodape_base = (
        f"Atualizado em {str(ultima_atualizacao)[:10]}"
        if ultima_atualizacao
        else "Base legislativa disponível"
    )
    k1.markdown(f'<div class="metric-box"><div class="metric-title">📚 &nbsp; ARTIGOS INDEXADOS</div><div class="metric-value">{total_artigos if total_artigos is not None else "—"}</div><div class="metric-foot">{rodape_base}</div></div>', unsafe_allow_html=True)
    k2.markdown(f'<div class="metric-box"><div class="metric-title">🏛️ &nbsp; DIPLOMAS ATIVOS</div><div class="metric-value">{total_diplomas} leis</div><div class="metric-foot">Busca híbrida RRF + lexical</div></div>', unsafe_allow_html=True)
    k3.markdown(f'<div class="metric-box"><div class="metric-title">🗂️ &nbsp; DOCUMENTOS NA SESSÃO</div><div class="metric-value">{len(st.session_state["historico"])}</div><div class="metric-foot">Exportação Word disponível</div></div>', unsafe_allow_html=True)

    st.write("")
    st.markdown("### Como posso ajudar?")
    st.caption("Escolha uma ferramenta para começar. Seus documentos gerados ficam disponíveis no histórico desta sessão.")
    m1, m2, m3 = st.columns(3)
    with m1:
        with st.container(border=True):
            st.markdown('<div class="workflow-icon">✍️</div><div class="workflow-title">Redação de petições</div><p class="workflow-copy">Redija petições e requerimentos com apoio da legislação e exporte em Word.</p>', unsafe_allow_html=True)
            if st.button("Iniciar Petição →", key="btn_go_1", type="primary", use_container_width=True):
                st.session_state["menu_idx"] = 1
                st.rerun()
    with m2:
        with st.container(border=True):
            st.markdown('<div class="workflow-icon">📑</div><div class="workflow-title">Análise de contratos</div><p class="workflow-copy">Revise contratos para identificar cláusulas, omissões e riscos jurídicos.</p>', unsafe_allow_html=True)
            if st.button("Auditar Documento →", key="btn_go_2", type="primary", use_container_width=True):
                st.session_state["menu_idx"] = 2
                st.rerun()
    with m3:
        with st.container(border=True):
            st.markdown('<div class="workflow-icon">🔍</div><div class="workflow-title">Pesquisa jurídica</div><p class="workflow-copy">Encontre artigos de lei aplicáveis à situação que você descreveu.</p>', unsafe_allow_html=True)
            if st.button("Pesquisar Base →", key="btn_go_3", type="primary", use_container_width=True):
                st.session_state["menu_idx"] = 3
                st.rerun()

    if st.session_state["historico"]:
        st.write("")
        st.markdown("### Atividade recente")
        st.caption("Documentos criados nesta sessão.")
        for idx, item in enumerate(st.session_state["historico"]):
            with st.expander(f"[{item['horario']}] {item['titulo']} — {item['relato'][:85]}..."):
                st.markdown(item["texto"])
                st.download_button(
                    label="📥 Baixar (.docx)",
                    data=gerar_docx(item["texto"]),
                    file_name=f"lexrag_hist_{idx+1}.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    key=f"dl_d_{idx}"
                )

elif pagina == "Redação de Peças Processuais":
    renderizar_redacao_pecas(provedor_ia, renderizar_resultado)

elif pagina == "Analisar e responder a uma peça recebida":
    renderizar_analise_resposta_peca(provedor_ia, renderizar_resultado)

elif pagina == "Análise de contratos":
    renderizar_contratos(provedor_ia, renderizar_resultado)

elif pagina == "Pesquisa jurídica":
    renderizar_pesquisa(provedor_ia, renderizar_resultado)

elif pagina == "Acervo legislativo":
    renderizar_acervo()

elif pagina == "Sentenças TJSP":
    renderizar_analise_decisoes()
