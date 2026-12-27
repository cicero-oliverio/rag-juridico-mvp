import os
import hmac
import json
from datetime import datetime
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv
from agente import executar_fluxo_juridico, gerar_docx, obter_estatisticas_base
from leitor_documentos import processar_arquivo_enviado

load_dotenv(dotenv_path=Path(__file__).parent / ".env")

st.set_page_config(
    page_title="LexRAG — Inteligência e Redação Jurídica",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    @import url('https://googleapis.com');

    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', sans-serif;
    }

    /* Esconde menu padrão e rodapé do Streamlit para visual SaaS limpo */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}

    .saas-hero {
        background: linear-gradient(120deg, #0F172A 0%, #1E3A8A 65%, #172554 100%);
        padding: 1.8rem 2.2rem;
        border-radius: 14px;
        border: 1px solid rgba(255, 255, 255, 0.1);
        box-shadow: 0 10px 30px -10px rgba(15, 23, 42, 0.35);
        color: #FFFFFF;
        margin-bottom: 1.5rem;
        position: relative;
        overflow: hidden;
    }
    .saas-hero::after {
        content: "";
        position: absolute;
        bottom: 0; left: 0; right: 0;
        height: 4px;
        background: linear-gradient(90deg, #D97706, #FBBF24, #D97706);
    }
    .saas-badge {
        display: inline-block;
        background: rgba(251, 191, 36, 0.15);
        color: #FCD34D;
        border: 1px solid rgba(251, 191, 36, 0.35);
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 600;
        letter-spacing: 0.05em;
        margin-bottom: 0.6rem;
    }
    .saas-hero h1 {
        color: #FFFFFF !important;
        font-size: 1.85rem;
        font-weight: 700;
        margin: 0;
        letter-spacing: -0.02em;
    }
    .saas-hero p {
        color: #CBD5E1;
        font-size: 0.95rem;
        margin: 0.35rem 0 0 0;
    }

    .stat-card {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 1.1rem 1.3rem;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }
    .stat-card:hover {
        transform: translateY(-2px);
        box-shadow: 0 8px 20px rgba(15, 23, 42, 0.08);
    }
    .stat-label {
        font-size: 0.78rem;
        font-weight: 600;
        color: #64748B;
        text-transform: uppercase;
        letter-spacing: 0.05em;
    }
    .stat-num {
        font-size: 1.5rem;
        font-weight: 700;
        color: #0F172A;
        margin-top: 0.2rem;
    }

    /* Folha de papel editorial para a Petição */
    .folha-peticao {
        background-color: #FFFFFF;
        padding: 2.5rem 3rem;
        border-radius: 10px;
        border: 1px solid #E2E8F0;
        box-shadow: 0 12px 32px rgba(15, 23, 42, 0.06);
        font-family: 'Lora', Georgia, serif;
        font-size: 1.02rem;
        line-height: 1.75;
        color: #1E293B;
        margin-top: 0.8rem;
    }
    .folha-peticao h1, .folha-peticao h2, .folha-peticao h3 {
        font-family: 'Plus Jakarta Sans', sans-serif;
        color: #0F172A;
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
            <span class="saas-badge">AMBIENTE SEGURO</span>
            <h1>⚖️ LexRAG Jurídico</h1>
            <p>Plataforma de Enquadramento e Redação Forense</p>
        </div>
        """, unsafe_allow_html=True)

        with st.container(border=True):
            with st.form("form_login"):
                senha_digitada = st.text_input("Credencial de Acesso:", type="password", placeholder="Digite sua senha...")
                entrar = st.form_submit_button("Entrar no Workspace", type="primary", use_container_width=True)

            if entrar:
                if hmac.compare_digest(senha_digitada, senha_correta):
                    st.session_state["autenticado"] = True
                    st.rerun()
                else:
                    st.error("Credencial inválida.")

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

st.markdown("""
<div class="saas-hero">
    <span class="saas-badge">LEGALTECH AI • RAG HÍBRIDO</span>
    <h1>⚖️ LexRAG — Inteligência e Redação Jurídica</h1>
    <p>Busca semântica e lexical na legislação brasileira com estruturação por Silogismo Jurídico</p>
</div>
""", unsafe_allow_html=True)

c1, c2, c3 = st.columns(3)
c1.markdown(f"""
<div class="stat-card">
    <div class="stat-label">📚 Base Legislativa</div>
    <div class="stat-num">{stats['total_artigos']} artigos</div>
</div>
""", unsafe_allow_html=True)
c2.markdown(f"""
<div class="stat-card">
    <div class="stat-label">🏛️ Diplomas Ativos</div>
    <div class="stat-num">{len(stats['diplomas'])} códigos/leis</div>
</div>
""", unsafe_allow_html=True)
c3.markdown("""
<div class="stat-card">
    <div class="stat-label">⚡ Motor Jurídico</div>
    <div class="stat-num">Silogismo + RRF</div>
</div>
""", unsafe_allow_html=True)

st.write("")

def botao_copiar_js(texto_para_copiar: str):
    texto_json = json.dumps(texto_para_copiar)
    html_code = f"""
    <button id="btn-copy" onclick="copiarTexto()" style="
        width: 100%;
        height: 38px;
        background-color: #FFFFFF;
        color: #0F172A;
        border: 1px solid #CBD5E1;
        border-radius: 8px;
        font-family: 'Plus Jakarta Sans', sans-serif;
        font-size: 14px;
        font-weight: 600;
        cursor: pointer;
        transition: all 0.2s;
    ">📋 Copiar Texto</button>
    <script>
    function copiarTexto() {{
        const texto = {texto_json};
        navigator.clipboard.writeText(texto).then(() => {{
            const btn = document.getElementById('btn-copy');
            btn.innerText = '✅ Copiado!';
            btn.style.backgroundColor = '#DCFCE7';
            btn.style.borderColor = '#22C55E';
            btn.style.color = '#166534';
            setTimeout(() => {{
                btn.innerText = '📋 Copiar Texto';
                btn.style.backgroundColor = '#FFFFFF';
                btn.style.borderColor = '#CBD5E1';
                btn.style.color = '#0F172A';
            }}, 2500);
        }});
    }}
    </script>
    """
    components.html(html_code, height=45)

with st.sidebar:
    st.markdown("### ⚙️ Configuração da Peça")
    provedor_ia = st.selectbox(
        "🤖 Motor de IA (Redação):",
        ["Automático (Fallback Inteligente)", "Gemini", "Groq", "NVIDIA NIM", "OpenRouter"]
    )
    modo_operacao = st.radio(
        "Modo de Saída:",
        ["Minuta de Petição Completa", "Auditoria de Contrato (Riscos e Cláusulas)", "Parecer de Enquadramento"]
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
        with st.expander("📖 Leis indexadas no banco"):
            for d in stats["diplomas"]:
                st.caption(f"• {d}")

    st.divider()
    if st.button("🔒 Bloquear Sessão", use_container_width=True):
        st.session_state["autenticado"] = False
        st.rerun()

st.markdown("**⚡ Casos-modelo para demonstração rápida:**")
ex1, ex2, ex3, ex4 = st.columns(4)

CASOS_EXEMPLO = {
    "civel": "Em 15/12/2026, o autor adquiriu pelo site da loja TechStore um notebook profissional por R$ 6.200,00 via PIX. Recebeu em 20/12/2026 com defeito na tela e teclado. Em 22/12/2026 (2 dias após a entrega), solicitou o cancelamento por arrependimento e reembolso integral, mas a empresa recusou alegando que a caixa foi aberta e exigiu envio para assistência técnica.",
    "prev": "Trabalhador rural segurado especial sofreu acidente típico com máquina agrícola em 10/12/2026, sofrendo fratura no fêmur e incapacidade temporária por 90 dias conforme laudo médico. O INSS indeferiu o auxílio por incapacidade temporária alegando apenas 5 meses de contribuição, desconsiderando a isenção de carência para acidentes.",
    "familia": "Os menores Lucas (8 anos) e Sofia (5 anos), representados pela genitora, buscam fixação de alimentos contra o genitor, que deixou o lar em outubro/2026 e não auxilia nas despesas básicas. O réu possui emprego formal com renda de R$ 4.800,00. Pede-se alimentos provisórios de 30% dos rendimentos líquidos.",
    "criminal": "A vítima teve seu aparelho celular e carteira subtraídos mediante grave ameaça exercida com simulacro de arma de fogo ao sair do trabalho no período noturno. O autor do fato foi detido em flagrante minutos depois na posse dos bens subtraídos."
}

if ex1.button("🛒 Consumidor", use_container_width=True):
    st.session_state["relato_input"] = CASOS_EXEMPLO["civel"]
    st.rerun()
if ex2.button("🏥 Previdenciário", use_container_width=True):
    st.session_state["relato_input"] = CASOS_EXEMPLO["prev"]
    st.rerun()
if ex3.button("👨‍👧 Família", use_container_width=True):
    st.session_state["relato_input"] = CASOS_EXEMPLO["familia"]
    st.rerun()
if ex4.button("🚨 Criminal", use_container_width=True):
    st.session_state["relato_input"] = CASOS_EXEMPLO["criminal"]
    st.rerun()

arquivo_anexo = st.file_uploader(
    "📎 Anexar Contrato ou Documento (Opcional — PDF, Word .docx ou Imagem):",
    type=["pdf", "docx", "png", "jpg", "jpeg", "webp"]
)
if arquivo_anexo is not None:
    if st.button("📄 Extrair Texto do Documento Anexado", use_container_width=True):
        with st.spinner(f"Lendo e transcrevendo {arquivo_anexo.name}..."):
            try:
                texto_extraido = processar_arquivo_enviado(arquivo_anexo)
                st.session_state["relato_input"] = texto_extraido
                st.success(f"Texto extraído com sucesso ({len(texto_extraido)} caracteres)! Revise abaixo e clique em Gerar.")
                st.rerun()
            except Exception as e:
                st.error(f"Erro ao ler arquivo: {e}")

relato = st.text_area(
    "Narrativa fática do caso (datas, valores, partes e pedido):",
    value=st.session_state["relato_input"],
    height=165,
    placeholder="Descreva os fatos com clareza para o enquadramento..."
)
st.session_state["relato_input"] = relato

col_btn, col_limpar = st.columns([4, 1])
with col_btn:
    gerar = st.button("🚀 Gerar Peça / Análise Fundamentada", type="primary", use_container_width=True)
with col_limpar:
    if st.button("🧹 Limpar", use_container_width=True):
        st.session_state["relato_input"] = ""
        st.rerun()

if gerar:
    if not relato.strip():
        st.warning("Por favor, insira os fatos do caso ou selecione um dos modelos acima.")
    else:
        with st.status("Processando raciocínio jurídico...", expanded=True) as status:
            st.write("1️⃣ Decompondo fatos e identificando institutos legais...")
            try:
                plano, artigos, resultado_texto, motor_usado = executar_fluxo_juridico(
                    relato, area_opcao, modo_operacao, tipo_peca, polo_cliente, provedor_ia
                )
                st.write(f"2️⃣ Recuperados {len(artigos)} artigos relevantes na base...")
                st.write("3️⃣ Estruturando silogismo jurídico e redação final...")
                registro = {
                    "horario": datetime.now().strftime("%H:%M:%S"),
                    "titulo": f"{tipo_peca} ({', '.join(plano.get('areas', []))})",
                    "relato": relato,
                    "plano": plano,
                    "artigos": artigos,
                    "texto": resultado_texto,
                    "motor": motor_usado
                }
                st.session_state["historico"].insert(0, registro)
                status.update(label="✅ Minuta fundamentada com sucesso!", state="complete", expanded=False)
            except Exception as e:
                status.update(label="❌ Falha na geração", state="error")
                st.error(f"Erro durante a execução: {e}")

if st.session_state["historico"]:
    atual = st.session_state["historico"][0]
    st.divider()

    aba_minuta, aba_artigos, aba_historico = st.tabs([
        "📄 Documento Gerado",
        f"🔍 Base Legal ({len(atual['artigos'])} artigos)",
        f"🕒 Histórico ({len(st.session_state['historico'])})"
    ])

    with aba_minuta:
        c_tit, c_cp, c_dl = st.columns([3, 1.1, 1.2])
        with c_tit:
            st.subheader(atual["titulo"])
            st.caption(f"🤖 Gerado via: **{atual.get('motor', 'Multi-LLM')}**")
        with c_cp:
            botao_copiar_js(atual["texto"])
        with c_dl:
            if atual["artigos"]:
                st.download_button(
                    label="📥 Baixar Word (.docx)",
                    data=gerar_docx(atual["texto"]),
                    file_name="minuta_lexrag.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    type="primary",
                    use_container_width=True
                )

        st.markdown(f'<div class="folha-peticao">\n\n{atual["texto"]}\n\n</div>', unsafe_allow_html=True)

    with aba_artigos:
        st.markdown("**Triagem e Planejamento da IA:**")
        st.json(atual["plano"])
        st.markdown("### Artigos Citados e Recuperados")
        for art in atual["artigos"]:
            with st.container(border=True):
                c_a1, c_a2 = st.columns([4, 1])
                c_a1.markdown(f"**{art.get('diploma')} ({art.get('numero_lei')}) — Art. {art.get('artigo')}**")
                c_a2.caption(f"Score RRF: `{art.get('score_rrf', 0.0):.4f}`")
                st.caption(art.get("hierarquia", ""))
                st.write(art.get("texto_oficial", ""))

    with aba_historico:
        for idx, item in enumerate(st.session_state["historico"]):
            with st.expander(f"[{item['horario']}] {item['titulo']} — {item['relato'][:70]}..."):
                st.markdown(item["texto"])
                if item["artigos"]:
                    st.download_button(
                        label="📥 Baixar esta versão (.docx)",
                        data=gerar_docx(item["texto"]),
                        file_name=f"minuta_{idx+1}.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        key=f"dl_hist_{idx}"
                    )
