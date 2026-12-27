import os
import hmac
from datetime import datetime
from pathlib import Path
import streamlit as st
from dotenv import load_dotenv
from agente import executar_fluxo_juridico, gerar_docx, obter_estatisticas_base

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

st.set_page_config(
    page_title="LexRAG — Inteligência e Redação Jurídica",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded"
)

def verificar_autenticacao() -> bool:
    senha_correta = os.getenv("APP_PASSWORD")
    if not senha_correta:
        st.error("⚠️ Variável APP_PASSWORD não configurada nos Secrets / .env.")
        st.stop()

    if st.session_state.get("autenticado"):
        return True

    _, col_centro, _ = st.columns([1, 1.2, 1])
    with col_centro:
        with st.container(border=True):
            st.markdown("## ⚖️ LexRAG Jurídico")
            st.caption("Acesso restrito ao ambiente de inteligência e redação forense")
            with st.form("form_login"):
                senha_digitada = st.text_input("Senha de acesso:", type="password", placeholder="Digite sua senha...")
                entrar = st.form_submit_button("Acessar Plataforma", type="primary", use_container_width=True)

            if entrar:
                if hmac.compare_digest(senha_digitada, senha_correta):
                    st.session_state["autenticado"] = True
                    st.rerun()
                else:
                    st.error("Senha incorreta. Tente novamente.")

    return False

if not verificar_autenticacao():
    st.stop()

if "historico" not in st.session_state:
    st.session_state["historico"] = []
if "relato_input" not in st.session_state:
    st.session_state["relato_input"] = ""

@st.cache_data(ttl=600)
def carregar_metricas():
    return obter_estatisticas_base()

stats = carregar_metricas()

with st.container(border=True):
    st.markdown("# ⚖️ LexRAG — Inteligência e Redação Jurídica")
    st.caption("Enquadramento legal e elaboração de minutas fundamentadas com Silogismo Jurídico e Busca Híbrida")

k1, k2, k3 = st.columns(3)
k1.metric("📚 Artigos Indexados na Base", f"{stats['total_artigos']} artigos")
k2.metric("🏛️ Diplomas Legislativos Ativos", f"{len(stats['diplomas'])} leis/códigos")
k3.metric("⚡ Arquitetura de Recuperação", "RAG Híbrido + RRF")

with st.sidebar:
    st.markdown("### ⚙️ Parâmetros da Peça")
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
        tipo_peca = "Parecer Jurídico"
        polo_cliente = "Consulente"

    if stats["diplomas"]:
        with st.expander("📖 Leis disponíveis na base"):
            for d in stats["diplomas"]:
                st.caption(f"• {d}")

    st.divider()
    if st.button("🔒 Sair / Bloquear Tela", use_container_width=True):
        st.session_state["autenticado"] = False
        st.rerun()

st.markdown("**⚡ Preencher com caso-exemplo para teste rápido:**")
ex1, ex2, ex3, ex4 = st.columns(4)

CASOS_EXEMPLO = {
    "civel": "Em 15/12/2026, o autor adquiriu pelo site da loja TechStore um notebook profissional por R$ 6.200,00 via PIX. Recebeu em 20/12/2026 com defeito na tela e teclado. Em 22/12/2026 (2 dias após a entrega), solicitou o cancelamento por arrependimento e reembolso integral, mas a empresa recusou alegando que a caixa foi aberta e exigiu envio para assistência técnica.",
    "prev": "Trabalhador rural segurado especial sofreu acidente típico com máquina agrícola em 10/12/2026, sofrendo fratura no fêmur e incapacidade temporária por 90 dias conforme laudo médico. O INSS indeferiu o auxílio por incapacidade temporária alegando apenas 5 meses de contribuição, desconsiderando a isenção de carência para acidentes.",
    "familia": "Os menores Lucas (8 anos) e Sofia (5 anos), representados pela genitora, buscam fixação de alimentos contra o genitor, que deixou o lar em outubro/2026 e não auxilia nas despesas básicas. O réu possui emprego formal com renda de R$ 4.800,00. Pede-se alimentos provisórios de 30% dos rendimentos líquidos.",
    "criminal": "A vítima teve seu aparelho celular e carteira subtraídos mediante grave ameaça exercida com simulacro de arma de fogo ao sair do trabalho no período noturno. O autor do fato foi detido em flagrante minutos depois na posse dos bens subtraídos."
}

if ex1.button("🛒 Consumidor (Arrependimento)", use_container_width=True):
    st.session_state["relato_input"] = CASOS_EXEMPLO["civel"]
    st.rerun()
if ex2.button("🏥 INSS (Auxílio Acidente)", use_container_width=True):
    st.session_state["relato_input"] = CASOS_EXEMPLO["prev"]
    st.rerun()
if ex3.button("👨‍👧 Família (Alimentos)", use_container_width=True):
    st.session_state["relato_input"] = CASOS_EXEMPLO["familia"]
    st.rerun()
if ex4.button("🚨 Criminal (Roubo)", use_container_width=True):
    st.session_state["relato_input"] = CASOS_EXEMPLO["criminal"]
    st.rerun()

relato = st.text_area(
    "Descreva detalhadamente os fatos do caso, datas, valores e o objetivo do cliente:",
    value=st.session_state["relato_input"],
    height=170,
    placeholder="Insira aqui a narrativa fática completa..."
)
st.session_state["relato_input"] = relato

col_btn, col_limpar = st.columns([3, 1])
with col_btn:
    gerar = st.button("🚀 Gerar Minuta / Análise Fundamentada", type="primary", use_container_width=True)
with col_limpar:
    if st.button("🧹 Limpar Texto", use_container_width=True):
        st.session_state["relato_input"] = ""
        st.rerun()

if gerar:
    if not relato.strip():
        st.warning("Por favor, descreva os fatos do caso ou escolha um dos exemplos acima.")
    else:
        with st.spinner("Analisando fatos, consultando artigos no Supabase e aplicando silogismo jurídico..."):
            try:
                plano, artigos, resultado_texto = executar_fluxo_juridico(
                    relato, area_opcao, modo_operacao, tipo_peca, polo_cliente
                )
                registro = {
                    "horario": datetime.now().strftime("%H:%M:%S"),
                    "titulo": f"{tipo_peca} ({', '.join(plano.get('areas', []))})",
                    "relato": relato,
                    "plano": plano,
                    "artigos": artigos,
                    "texto": resultado_texto
                }
                st.session_state["historico"].insert(0, registro)
            except Exception as e:
                st.error(f"Erro durante a execução: {e}")

if st.session_state["historico"]:
    atual = st.session_state["historico"][0]
    st.divider()

    aba_minuta, aba_artigos, aba_historico = st.tabs([
        "📄 Minuta / Parecer Gerado",
        f"🔍 Base Legal Aplicada ({len(atual['artigos'])} artigos)",
        f"🕒 Histórico da Sessão ({len(st.session_state['historico'])})"
    ])

    with aba_minuta:
        c_tit, c_dl = st.columns([3, 1])
        with c_tit:
            st.subheader(atual["titulo"])
        with c_dl:
            if atual["artigos"]:
                docx_buffer = gerar_docx(atual["texto"])
                st.download_button(
                    label="📥 Baixar em Word (.docx)",
                    data=docx_buffer,
                    file_name="minuta_lexrag.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    type="primary",
                    use_container_width=True
                )
        with st.container(border=True):
            st.markdown(atual["texto"])

    with aba_artigos:
        st.markdown("**Planejamento & Triagem Jurídica da IA:**")
        st.json(atual["plano"])
        st.markdown("### Artigos Recuperados do Banco de Dados")
        for art in atual["artigos"]:
            with st.container(border=True):
                c_a1, c_a2 = st.columns([4, 1])
                c_a1.markdown(f"**{art.get('diploma')} ({art.get('numero_lei')}) — Art. {art.get('artigo')}**")
                c_a2.caption(f"Score RRF: `{art.get('score_rrf', 0.0):.4f}`")
                st.caption(art.get("hierarquia", ""))
                st.write(art.get("texto_oficial", ""))

    with aba_historico:
        for idx, item in enumerate(st.session_state["historico"]):
            with st.expander(f"[{item['horario']}] {item['titulo']} — {item['relato'][:75]}..."):
                st.markdown(item["texto"])
                if item["artigos"]:
                    st.download_button(
                        label="📥 Baixar esta versão (.docx)",
                        data=gerar_docx(item["texto"]),
                        file_name=f"minuta_{idx+1}.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        key=f"dl_hist_{idx}"
                    )
