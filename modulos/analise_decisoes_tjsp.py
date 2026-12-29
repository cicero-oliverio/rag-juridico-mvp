from datetime import date, timedelta

import requests
import streamlit as st

from jurisprudencia_tjsp import (
    MAX_PAGES_PER_SEARCH,
    MIN_GROUP_SAMPLE,
    pesquisar_sentencas_tjsp,
    resumir_por,
    resumir_resultados,
)


def renderizar_analise_decisoes():
    st.markdown("""
    <div class="saas-hero">
        <span class="saas-badge">PESQUISA PÚBLICA • TJSP</span>
        <h1>⚖️ Análise descritiva de sentenças</h1>
        <p>Consulte decisões públicas do Banco de Sentenças do TJSP e compare resultados observados por magistrado e vara.</p>
    </div>
    """, unsafe_allow_html=True)
    st.warning(
        "Esta ferramenta descreve somente os resultados localizados pela consulta; "
        "não prevê nem recomenda o resultado de um caso. A classificação é automática, "
        "pode falhar e deve ser conferida na fonte oficial. O texto integral não é "
        "armazenado nem enviado a modelos de IA."
    )
    st.caption(
        "Consulta sob demanda, limitada a 5 páginas e a um intervalo máximo de um ano. "
        "Percentuais só aparecem com pelo menos "
        f"{MIN_GROUP_SAMPLE} decisões classificáveis no grupo."
    )

    with st.form("form_analise_decisoes_tjsp"):
        tema = st.text_input(
            "Tema ou expressão de pesquisa",
            placeholder="Ex.: atraso na entrega de imóvel, cobrança indevida",
            max_chars=180,
        )
        coluna_inicio, coluna_fim = st.columns(2)
        hoje = date.today()
        with coluna_inicio:
            data_inicio = st.date_input(
                "Data inicial",
                value=hoje - timedelta(days=364),
                max_value=hoje,
                format="DD/MM/YYYY",
            )
        with coluna_fim:
            data_fim = st.date_input(
                "Data final",
                value=hoje,
                max_value=hoje,
                format="DD/MM/YYYY",
            )
        paginas = st.slider(
            "Máximo de páginas (até 10 resultados por página)",
            min_value=1,
            max_value=MAX_PAGES_PER_SEARCH,
            value=3,
        )
        consultar = st.form_submit_button(
            "Pesquisar sentenças públicas",
            type="primary",
            use_container_width=True,
        )

    if consultar:
        st.session_state.pop("decisoes_tjsp", None)
        try:
            with st.spinner("Consultando o Banco de Sentenças do TJSP..."):
                decisoes = pesquisar_sentencas_tjsp(
                    tema,
                    data_inicio,
                    data_fim,
                    paginas=paginas,
                )
            st.session_state["decisoes_tjsp"] = {
                "tema": tema.strip(),
                "data_inicio": data_inicio.strftime("%d/%m/%Y"),
                "data_fim": data_fim.strftime("%d/%m/%Y"),
                "decisoes": decisoes,
            }
        except (ValueError, RuntimeError, requests.RequestException) as erro:
            st.error(f"Não foi possível concluir a consulta: {erro}")

    pesquisa = st.session_state.get("decisoes_tjsp")
    if not pesquisa:
        st.markdown(
            "[Abrir o Banco de Sentenças do TJSP](https://esaj.tjsp.jus.br/cjpg/)"
        )
        return

    decisoes = pesquisa["decisoes"]
    st.caption(
        f"Consulta: **{pesquisa['tema']}** · "
        f"{pesquisa['data_inicio']} a {pesquisa['data_fim']} · "
        f"{len(decisoes)} resultado(s) carregado(s)"
    )
    if not decisoes:
        st.info("A consulta não retornou sentenças para os critérios informados.")
        return

    classificaveis = sum(
        decisao.resultado != "Não identificado" for decisao in decisoes
    )
    metricas = st.columns(3)
    metricas[0].metric("Sentenças localizadas", len(decisoes))
    metricas[1].metric("Classificadas", classificaveis)
    metricas[2].metric("Sem classificação", len(decisoes) - classificaveis)

    st.subheader("Distribuição geral do tema consultado")
    st.table(resumir_resultados(decisoes))

    aba_magistrados, aba_varas = st.tabs(["Por magistrado", "Por vara"])
    with aba_magistrados:
        st.table(resumir_por(decisoes, "magistrado"))
    with aba_varas:
        st.table(resumir_por(decisoes, "vara"))

    with st.expander("Ver metadados e classificação de cada resultado"):
        for indice, decisao in enumerate(decisoes, start=1):
            st.markdown(f"**Resultado {indice} — {decisao.resultado}**")
            st.caption(
                f"Magistrado: {decisao.magistrado or 'Não informado'} · "
                f"Vara: {decisao.vara or 'Não informada'} · "
                f"Comarca: {decisao.comarca or 'Não informada'} · "
                f"Disponibilização: "
                f"{decisao.data_disponibilizacao or 'Não informada'}"
            )
            st.caption(
                f"Classe: {decisao.classe or 'Não informada'} · "
                f"Assunto: {decisao.assunto or 'Não informado'} · "
                f"Regra: {decisao.regra_classificacao or 'Nenhuma regra identificada'}"
            )
            if indice < len(decisoes):
                st.divider()
