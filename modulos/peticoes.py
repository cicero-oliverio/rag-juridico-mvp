from datetime import datetime
import streamlit as st
from agente import executar_fluxo_juridico, responder_chat_peca
from config import OPCOES_AREA_FILTRO
from modulos.resposta_peca import (
    renderizar_analise_resposta_peca as _renderizar_analise_resposta_peca,
    renderizar_resposta_pdf,
)


def renderizar_redacao_pecas(provedor_ia: str, renderizar_resultado_fn):
    st.markdown("""
    <div class="saas-hero">
        <span class="saas-badge">SILOGISMO JURÍDICO • BUSCA DUPLA</span>
        <h1>✍️ Redação de Peças Processuais</h1>
        <p>Estruture petições fundamentadas cruzando Direito Material e Processual diretamente da base oficial.</p>
    </div>
    """, unsafe_allow_html=True)

    c_p1, c_p2, c_p3 = st.columns(3)
    with c_p1:
        area_pet = st.selectbox("Vara / Área:", OPCOES_AREA_FILTRO)
    with c_p2:
        tipo_peca = st.selectbox("Tipo de Peça:", ["Petição Inicial", "Contestação / Defesa", "Requerimento Administrativo (INSS)", "Pedido de Medida Protetiva / Urgência"])
    with c_p3:
        polo_cliente = st.selectbox("Polo Representado:", ["Autor / Requerente", "Réu / Requerido"])

    st.markdown("**⚡ Preencher com caso-modelo:**")
    b1, b2, b3, b4 = st.columns(4)
    EXEMPLOS = {
        "civel": "Em 15/12/2026, o autor adquiriu pelo site da loja TechStore um notebook profissional por R$ 6.200,00 via PIX. Recebeu em 20/12/2026 com defeito na tela e teclado. Em 22/12/2026 (2 dias após a entrega), solicitou o cancelamento por arrependimento e reembolso integral, mas a empresa recusou alegando que a caixa foi aberta.",
        "prev": "Trabalhador rural segurado especial sofreu acidente típico com máquina agrícola em 10/12/2026, sofrendo fratura no fêmur e incapacidade temporária por 90 dias conforme laudo médico. O INSS indeferiu o auxílio por incapacidade temporária alegando apenas 5 meses de contribuição, ignorando a isenção de carência.",
        "trab": "O reclamante trabalhou de 10/03/2024 a 15/11/2026 como mestre de obras (salário R$ 4.200,00), das 07h às 18h de segunda a sábado com 30 min de almoço, sem horas extras. Dispensado sem justa causa, não recebeu verbas rescisórias no prazo de 10 dias nem guias do FGTS.",
        "fam": "Os menores Lucas (8 anos) e Sofia (5 anos), representados pela genitora, pleiteiam alimentos contra o genitor, que deixou o lar em outubro/2026 e não auxilia nas despesas. O réu possui emprego formal com renda de R$ 4.800,00. Pede-se alimentos provisórios de 30%."
    }
    if b1.button("🛒 Consumidor", use_container_width=True):
        st.session_state["texto_peticao"] = EXEMPLOS["civel"]
        st.rerun()
    if b2.button("🏥 Previdenciário", use_container_width=True):
        st.session_state["texto_peticao"] = EXEMPLOS["prev"]
        st.rerun()
    if b3.button("👷 Trabalhista", use_container_width=True):
        st.session_state["texto_peticao"] = EXEMPLOS["trab"]
        st.rerun()
    if b4.button("👨‍👧 Família", use_container_width=True):
        st.session_state["texto_peticao"] = EXEMPLOS["fam"]
        st.rerun()

    relato_pet = st.text_area(
        "Narrativa fática completa (datas, valores, partes e pedidos específicos):",
        value=st.session_state["texto_peticao"],
        height=180,
        placeholder="Descreva detalhadamente os fatos do caso..."
    )
    st.session_state["texto_peticao"] = relato_pet

    col_g, col_l = st.columns([4, 1])
    with col_g:
        gerar_pet = st.button("🚀 Gerar Minuta Fundamentada", type="primary", use_container_width=True)
    with col_l:
        if st.button("🧹 Limpar", key="clr_pet", use_container_width=True):
            st.session_state["texto_peticao"] = ""
            st.rerun()

    if gerar_pet:
        if not relato_pet.strip():
            st.warning("Descreva os fatos do caso antes de gerar.")
        else:
            with st.status("Redigindo peça processual...", expanded=True) as status:
                st.write("1️⃣ Extraindo teses materiais e pedidos processuais...")
                try:
                    plano, artigos, txt_out, motor = executar_fluxo_juridico(
                        relato_pet, area_pet, "Minuta de Petição Completa", tipo_peca, polo_cliente, provedor_ia
                    )
                    st.write(f"2️⃣ Recuperados {len(artigos)} artigos aplicáveis...")
                    if not artigos:
                        st.session_state.pop("ultimo_pet", None)
                        st.warning(txt_out)
                        status.update(label="⚠️ Nenhum artigo encontrado", state="complete", expanded=False)
                    else:
                        reg = {
                            "horario": datetime.now().strftime("%H:%M:%S"),
                            "titulo": f"{tipo_peca} ({', '.join(plano.get('areas', []))})",
                            "relato": relato_pet,
                            "plano": plano,
                            "artigos": artigos,
                            "texto": txt_out,
                            "motor": motor
                        }
                        st.session_state["historico"].insert(0, reg)
                        st.session_state["ultimo_pet"] = reg
                        status.update(label="✅ Minuta concluída!", state="complete", expanded=False)
                except Exception as e:
                    status.update(label="❌ Erro na geração", state="error")
                    st.error(f"Não foi possível gerar a minuta: {e}")

    if "ultimo_pet" in st.session_state:
        st.warning(
            "Minuta preliminar: confira fatos, documentos, cabimento, competência, "
            "prazos e referências legais com profissional habilitado antes de usar."
        )
        renderizar_resultado_fn(st.session_state["ultimo_pet"], "peticao")


def renderizar_analise_resposta_peca(provedor_ia: str, renderizar_resultado_fn):
    _renderizar_analise_resposta_peca(
        provedor_ia,
        renderizar_resultado_fn,
        executar_fluxo_fn=executar_fluxo_juridico,
        responder_chat_fn=responder_chat_peca,
    )


def renderizar_peticoes(provedor_ia: str, renderizar_resultado_fn):
    renderizar_redacao_pecas(provedor_ia, renderizar_resultado_fn)
    renderizar_resposta_pdf(
        provedor_ia,
        renderizar_resultado_fn,
        executar_fluxo_fn=executar_fluxo_juridico,
        responder_chat_fn=responder_chat_peca,
    )
