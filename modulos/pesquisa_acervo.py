from datetime import datetime
import streamlit as st
from agente import executar_fluxo_juridico, obter_detalhes_acervo, pesquisar_acervo_direto

def renderizar_pesquisa(provedor_ia: str, renderizar_resultado_fn):
    st.markdown("""
    <div class="saas-hero">
        <span class="saas-badge">CONSULTA RÁPIDA • SUBSUNÇÃO</span>
        <h1>🔍 Pesquisa e Enquadramento Legal</h1>
        <p>Descreva uma situação ou dúvida jurídica para mapear rapidamente os artigos aplicáveis e riscos envolvidos.</p>
    </div>
    """, unsafe_allow_html=True)

    area_pesq = st.selectbox("Filtrar por Área:", ["Automática (IA detecta)", "Civel", "Criminal", "Familia", "Previdenciario", "Trabalhista"])
    duvida = st.text_area(
        "Descreva a situação fática ou dúvida jurídica:",
        value=st.session_state["texto_pesquisa"],
        height=150,
        placeholder="Ex: Cliente comprou imóvel na planta com atraso de 11 meses na entrega das chaves. Quais direitos se aplicam?"
    )
    st.session_state["texto_pesquisa"] = duvida

    if st.button("⚖️ Mapear Artigos e Gerar Parecer", type="primary", use_container_width=True):
        if not duvida.strip():
            st.warning("Digite a situação para pesquisar.")
        else:
            with st.status("Consultando legislação...", expanded=True) as status:
                try:
                    plano, artigos, txt_out, motor = executar_fluxo_juridico(
                        duvida, area_pesq, "Parecer de Enquadramento", "Parecer Jurídico", "Consulente", provedor_ia
                    )
                    if not artigos:
                        st.session_state.pop("ultimo_pesq", None)
                        st.warning(txt_out)
                        status.update(label="⚠️ Nenhum artigo encontrado", state="complete", expanded=False)
                    else:
                        reg = {
                            "horario": datetime.now().strftime("%H:%M:%S"),
                            "titulo": f"Parecer de Enquadramento ({', '.join(plano.get('areas', []))})",
                            "relato": duvida,
                            "plano": plano,
                            "artigos": artigos,
                            "texto": txt_out,
                            "motor": motor
                        }
                        st.session_state["historico"].insert(0, reg)
                        st.session_state["ultimo_pesq"] = reg
                        status.update(label="✅ Pesquisa concluída!", state="complete", expanded=False)
                except Exception as e:
                    status.update(label="❌ Erro na pesquisa", state="error")
                    st.error(f"Erro: {e}")

    if "ultimo_pesq" in st.session_state:
        renderizar_resultado_fn(st.session_state["ultimo_pesq"], "pesquisa")

@st.cache_data(ttl=600)
def carregar_tabela_acervo():
    return obter_detalhes_acervo()

def renderizar_acervo():
    st.markdown("""
    <div class="saas-hero">
        <span class="saas-badge">TRANSPARÊNCIA DE DADOS • SUPABASE</span>
        <h1>📚 Acervo Legislativo Indexado</h1>
        <p>Inspecione os códigos e leis carregados no banco vetorial e faça buscas diretas por artigos.</p>
    </div>
    """, unsafe_allow_html=True)

    try:
        detalhes = carregar_tabela_acervo()
    except Exception as erro:
        st.error(f"Não foi possível carregar o acervo legislativo: {erro}")
        detalhes = []
    if detalhes:
        st.subheader("🏛️ Diplomas Legislativos na Base")
        st.dataframe(detalhes, use_container_width=True, hide_index=True)

    st.divider()
    st.subheader("🔎 Busca Direta de Artigos (Sem uso de LLM)")
    cb1, cb2 = st.columns([3, 1])
    with cb1:
        termo = st.text_input("Palavra-chave ou instituto (ex: 'arrependimento', 'carência', 'hora extra'):")
    with cb2:
        area = st.selectbox("Área:", ["Todas", "Civel", "Criminal", "Familia", "Previdenciario", "Trabalhista"])

    if st.button("Buscar na Legislação", type="primary"):
        if termo.strip():
            with st.spinner("Buscando artigos..."):
                try:
                    achados = pesquisar_acervo_direto(termo, area, limite=12)
                    if not achados:
                        st.info("Nenhum artigo encontrado com esse termo.")
                    for art in achados:
                        with st.container(border=True):
                            st.markdown(f"**{art.get('diploma')} ({art.get('numero_lei')}) — Art. {art.get('artigo')}**")
                            st.caption(art.get("hierarquia", ""))
                            st.write(art.get("texto_oficial", ""))
                except Exception as erro:
                    st.error(f"Falha ao pesquisar a legislação: {erro}")
