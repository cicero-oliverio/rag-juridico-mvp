import os
import hmac
import html
import json
import re
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv
from agente import gerar_docx, obter_estatisticas_base
from verificador_citacoes import verificar_citacoes
from modulos.peticoes import renderizar_analise_resposta_peca, renderizar_redacao_pecas
from modulos.contratos import renderizar_contratos
from modulos.pesquisa_acervo import renderizar_pesquisa, renderizar_acervo
from modulos.analise_decisoes_tjsp import renderizar_analise_decisoes
from modulos.calculadoras import renderizar_calculadoras
from modulos.consulta_processos import renderizar_consulta_datajud
from modulos.casos import renderizar_casos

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

SLUGS_MENU = [
    "visao-geral",
    "redacao",
    "contratos",
    "pesquisa",
    "acervo",
    "tjsp",
    "resposta-peca",
    "calculadoras",
    "datajud",
    "casos",
]
SLUG_PARA_INDICE = {slug: idx for idx, slug in enumerate(SLUGS_MENU)}

if "menu_idx" not in st.session_state:
    slug_url = st.query_params.get("pagina")
    st.session_state["menu_idx"] = SLUG_PARA_INDICE.get(slug_url, 0)

for k, v in [("historico", []), ("texto_peticao", ""), ("texto_contrato", ""), ("texto_pesquisa", "")]:
    if k not in st.session_state:
        st.session_state[k] = v


def navegar_para(indice: int) -> None:
    st.session_state["menu_idx"] = indice
    st.query_params["pagina"] = SLUGS_MENU[indice]
    st.rerun()

@st.cache_data(ttl=600)
def carregar_metricas():
    return obter_estatisticas_base()

try:
    stats = carregar_metricas()
except Exception:
    st.warning("Não foi possível carregar as métricas da base legislativa.")
    stats = {"total_artigos": None, "diplomas": []}

def formatar_documento_html(texto_markdown: str) -> str:
    def _inline(linha_escapada: str) -> str:
        linha_escapada = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", linha_escapada)
        linha_escapada = re.sub(r"(?<!\*)\*([^*\n]+?)\*(?!\*)", r"<em>\1</em>", linha_escapada)
        return linha_escapada

    blocos: list[str] = []
    itens_lista: list[str] = []

    def _fechar_lista() -> None:
        if itens_lista:
            blocos.append("<ul>" + "".join(itens_lista) + "</ul>")
            itens_lista.clear()

    for linha in texto_markdown.splitlines():
        limpa = linha.strip()
        if not limpa:
            _fechar_lista()
            continue
        escapada = html.escape(limpa)
        if limpa in {"---", "***", "___"}:
            _fechar_lista()
            blocos.append("<hr>")
        elif limpa.startswith("### "):
            _fechar_lista()
            blocos.append(f"<h3>{_inline(escapada.removeprefix('### '))}</h3>")
        elif limpa.startswith("## "):
            _fechar_lista()
            blocos.append(f"<h2>{_inline(escapada.removeprefix('## '))}</h2>")
        elif limpa.startswith("# "):
            _fechar_lista()
            blocos.append(f"<h1>{_inline(escapada.removeprefix('# '))}</h1>")
        elif limpa.startswith("&gt; ") or limpa.startswith("> "):
            _fechar_lista()
            conteudo = escapada.removeprefix("&gt; ")
            blocos.append(f"<blockquote>{_inline(conteudo)}</blockquote>")
        elif re.match(r"^[-*•]\s+", limpa):
            conteudo = re.sub(r"^[-*•]\s+", "", escapada)
            itens_lista.append(f"<li>{_inline(conteudo)}</li>")
        else:
            _fechar_lista()
            blocos.append(f"<p>{_inline(escapada)}</p>")

    _fechar_lista()
    return "\n".join(blocos)


def botao_copiar_js(texto: str, key_id: str = "cp"):
    texto_json = json.dumps(texto)
    key_seguro = re.sub(r"\W+", "_", key_id)
    fundo_botao = "#24364D" if st.session_state["modo_escuro"] else "#F8FAFC"
    cor_botao = "#E5EDF7" if st.session_state["modo_escuro"] else "#0F172A"
    cor_borda = "#34445A" if st.session_state["modo_escuro"] else "#CBD5E1"
    components.html(f"""
    <button id="{key_seguro}" onclick="copy_{key_seguro}()" style="
        width:100%; height:38px; background:{fundo_botao}; color:{cor_botao};
        border:1px solid {cor_borda}; border-radius:8px; font-family:sans-serif;
        font-size:13px; font-weight:600; cursor:pointer;
    ">📋 Copiar</button>
    <script>
    function copy_{key_seguro}() {{
        const b = document.getElementById('{key_seguro}');
        const texto = {texto_json};
        const confirmar = () => {{
            b.innerText = '✅ Copiado!';
            setTimeout(() => {{ b.innerText = '📋 Copiar'; }}, 2200);
        }};
        const falhar = () => {{
            b.innerText = '⚠️ Selecione o texto';
            setTimeout(() => {{ b.innerText = '📋 Copiar'; }}, 2600);
        }};
        if (navigator.clipboard && navigator.clipboard.writeText) {{
            navigator.clipboard.writeText(texto).then(confirmar).catch(falhar);
        }} else {{
            falhar();
        }}
    }}
    </script>
    """, height=44)

def renderizar_resultado(registro: dict, prefixo: str):
    verificacao = verificar_citacoes(registro["texto"], registro["artigos"])
    confirmadas = verificacao["confirmadas"]
    nao_confirmadas = verificacao["nao_confirmadas"]
    total_citacoes = verificacao["total"]

    rotulo_base = f"📚 Base Legal ({len(registro['artigos'])})"
    if nao_confirmadas:
        rotulo_base += f" • ⚠️ {len(nao_confirmadas)}"

    aba_doc, aba_arts = st.tabs(["📄 Documento / Minuta", rotulo_base])
    with aba_doc:
        c1, c2, c3, c4 = st.columns([2.2, 0.9, 1.1, 0.9])
        with c1:
            st.caption(f"🤖 **{registro.get('motor', 'Multi-LLM')}** • Gerado às {registro['horario']}")
        with c2:
            botao_copiar_js(registro["texto"], key_id=f"cp_{prefixo}")
        with c3:
            if registro["artigos"]:
                st.download_button(
                    label="📥 .docx",
                    data=gerar_docx(registro["texto"]),
                    file_name=f"lexrag_{prefixo}.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    type="primary",
                    use_container_width=True,
                    key=f"dl_{prefixo}"
                )
        with c4:
            st.download_button(
                label="📝 .md",
                data=registro["texto"].encode("utf-8"),
                file_name=f"lexrag_{prefixo}.md",
                mime="text/markdown",
                use_container_width=True,
                key=f"dl_md_{prefixo}",
            )
        if total_citacoes:
            if nao_confirmadas:
                nomes = ", ".join(item["citacao"] for item in nao_confirmadas)
                st.warning(
                    f"⚠️ **{len(nao_confirmadas)} de {total_citacoes} citação(ões)** não foram "
                    f"localizadas nos artigos recuperados ({nomes}). Confira manualmente."
                )
            else:
                st.success(
                    f"✅ **{len(confirmadas)} citação(ões) de artigo** conferida(s) com a base recuperada."
                )
        corpo_html = formatar_documento_html(registro["texto"])
        st.markdown(f'<div class="folha-documento">{corpo_html}</div>', unsafe_allow_html=True)

    with aba_arts:
        with st.container(border=True):
            st.markdown("#### 🔎 Verificador de Citações (Anti-Alucinação)")
            if not total_citacoes:
                st.caption("Nenhuma citação explícita de artigo foi detectada no texto gerado.")
            else:
                cv1, cv2 = st.columns(2)
                with cv1:
                    st.markdown(f"**✅ Confirmadas na base ({len(confirmadas)})**")
                    if confirmadas:
                        for item in confirmadas:
                            refs = "; ".join(item["correspondencias"])
                            st.markdown(f"- **{item['citacao']}** — {refs}")
                    else:
                        st.caption("Nenhuma citação confirmada.")
                with cv2:
                    st.markdown(f"**⚠️ Verificar manualmente ({len(nao_confirmadas)})**")
                    if nao_confirmadas:
                        for item in nao_confirmadas:
                            st.markdown(f"- **{item['citacao']}** (não localizado na base recuperada)")
                    else:
                        st.caption("Todas as citações detectadas constam na base recuperada.")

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
        "Calculadoras jurídicas",
        "Consulta DataJud (CNJ)",
        "Meus casos",
    ]
    GRUPOS_MENU = [
        ("Início", [
            (0, "🏠", "Visão geral"),
            (9, "🗂️", "Meus casos"),
        ]),
        ("Peças processuais", [
            (1, "✍️", "Redação de Peças Processuais"),
            (6, "📄", "Analisar e responder a uma peça recebida"),
        ]),
        ("Documentos", [
            (2, "📑", "Análise de contratos"),
            (7, "🧮", "Calculadoras jurídicas"),
        ]),
        ("Pesquisa", [
            (3, "🔎", "Pesquisa jurídica"),
            (4, "📚", "Acervo legislativo"),
            (5, "⚖️", "Sentenças TJSP"),
            (8, "🏛️", "Consulta DataJud (CNJ)"),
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
                    navegar_para(indice)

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
                navegar_para(1)
    with m2:
        with st.container(border=True):
            st.markdown('<div class="workflow-icon">📑</div><div class="workflow-title">Análise de contratos</div><p class="workflow-copy">Revise contratos para identificar cláusulas, omissões e riscos jurídicos.</p>', unsafe_allow_html=True)
            if st.button("Auditar Documento →", key="btn_go_2", type="primary", use_container_width=True):
                navegar_para(2)
    with m3:
        with st.container(border=True):
            st.markdown('<div class="workflow-icon">🔍</div><div class="workflow-title">Pesquisa jurídica</div><p class="workflow-copy">Encontre artigos de lei aplicáveis à situação que você descreveu.</p>', unsafe_allow_html=True)
            if st.button("Pesquisar Base →", key="btn_go_3", type="primary", use_container_width=True):
                navegar_para(3)

    if st.session_state["historico"]:
        st.write("")
        ch1, ch2 = st.columns([4, 1])
        ch1.markdown("### Atividade recente")
        ch1.caption("Documentos criados nesta sessão.")
        if ch2.button("🧹 Limpar histórico", key="clr_hist", use_container_width=True):
            st.session_state["historico"] = []
            st.rerun()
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

elif pagina == "Calculadoras jurídicas":
    renderizar_calculadoras()

elif pagina == "Consulta DataJud (CNJ)":
    renderizar_consulta_datajud()

elif pagina == "Meus casos":
    renderizar_casos()
