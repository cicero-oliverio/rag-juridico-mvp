from datetime import date, timedelta

import requests
import streamlit as st

from jurisprudencia_tjsp import (
    MAX_IMPORTED_HTML_SIZE_BYTES,
    MAX_PAGES_PER_SEARCH,
    MIN_GROUP_SAMPLE,
    importar_paginas_salvas,
    pesquisar_sentencas_tjsp,
    resumir_por,
    resumir_resultados,
)
from modulos.ui import renderizar_dataframe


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
        "persistido nem enviado a modelos de IA."
    )
    st.caption(
        "Consulta sob demanda, limitada a 5 páginas e a um intervalo máximo de um ano. "
        "Percentuais só aparecem com pelo menos "
        f"{MIN_GROUP_SAMPLE} decisões classificáveis no grupo."
    )

    hoje = date.today()
    valores_iniciais = {
        "tjsp_tema": "",
        "tjsp_data_inicio": hoje - timedelta(days=364),
        "tjsp_data_fim": hoje,
        "tjsp_paginas": 3,
    }
    for chave, valor in valores_iniciais.items():
        if chave not in st.session_state:
            st.session_state[chave] = valor

    with st.form("form_analise_decisoes_tjsp"):
        tema = st.text_input(
            "Tema ou expressão de pesquisa",
            placeholder="Ex.: atraso na entrega de imóvel, cobrança indevida",
            max_chars=180,
            key="tjsp_tema",
        )
        coluna_inicio, coluna_fim = st.columns(2)
        with coluna_inicio:
            data_inicio = st.date_input(
                "Data inicial",
                max_value=hoje,
                format="DD/MM/YYYY",
                key="tjsp_data_inicio",
            )
        with coluna_fim:
            data_fim = st.date_input(
                "Data final",
                max_value=hoje,
                format="DD/MM/YYYY",
                key="tjsp_data_fim",
            )
        paginas = st.slider(
            "Máximo de páginas (até 10 resultados por página)",
            min_value=1,
            max_value=MAX_PAGES_PER_SEARCH,
            key="tjsp_paginas",
        )
        consultar = st.form_submit_button(
            "Pesquisar sentenças públicas",
            type="primary",
            use_container_width=True,
        )

    if consultar:
        st.session_state.pop("decisoes_tjsp", None)
        st.session_state["tjsp_import_html_expandido"] = False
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
                "fonte": "Consulta direta ao TJSP",
                "decisoes": decisoes,
            }
        except (ValueError, RuntimeError, requests.RequestException) as erro:
            st.error(f"Não foi possível concluir a consulta: {erro}")
            if isinstance(erro, requests.RequestException):
                st.session_state["tjsp_import_html_expandido"] = True

    with st.expander(
        "Importar páginas HTML do TJSP (alternativa no Streamlit Cloud)",
        expanded=st.session_state.get("tjsp_import_html_expandido", False),
    ):
        st.markdown(
            "No [Banco de Sentenças do TJSP](https://esaj.tjsp.jus.br/cjpg/), "
            "faça a pesquisa com os mesmos critérios, salve cada página de resultados "
            "em formato HTML e envie os arquivos abaixo. É possível importar até "
            f"{MAX_PAGES_PER_SEARCH} páginas."
        )
        st.caption(
            "Os arquivos são processados pelo servidor do Streamlit Cloud em memória. "
            f"Cada arquivo pode ter até {MAX_IMPORTED_HTML_SIZE_BYTES // (1024 * 1024)} MB. "
            "O app mantém apenas os metadados e a classificação na sessão; não grava "
            "o HTML em armazenamento nem envia decisões a modelos de IA."
        )
        arquivos_html = st.file_uploader(
            "Páginas de resultados salvas do TJSP",
            type=["html", "htm"],
            accept_multiple_files=True,
            key="tjsp_arquivos_html",
            max_upload_size=MAX_IMPORTED_HTML_SIZE_BYTES // (1024 * 1024),
        )
        if st.button("Analisar páginas HTML importadas", key="tjsp_importar_html"):
            st.session_state.pop("decisoes_tjsp", None)
            if not arquivos_html:
                st.warning("Selecione ao menos um arquivo HTML do TJSP.")
            else:
                try:
                    decisoes_importadas = importar_paginas_salvas(
                        [arquivo.getvalue() for arquivo in arquivos_html]
                    )
                    st.session_state["decisoes_tjsp"] = {
                        "tema": st.session_state["tjsp_tema"].strip()
                        or "Consulta importada do TJSP",
                        "data_inicio": st.session_state["tjsp_data_inicio"].strftime(
                            "%d/%m/%Y"
                        ),
                        "data_fim": st.session_state["tjsp_data_fim"].strftime(
                            "%d/%m/%Y"
                        ),
                        "fonte": f"HTML importado ({len(arquivos_html)} página(s))",
                        "decisoes": decisoes_importadas,
                    }
                    st.session_state["tjsp_import_html_expandido"] = False
                    st.success(
                        f"{len(decisoes_importadas)} resultado(s) extraído(s) "
                        f"de {len(arquivos_html)} página(s) HTML."
                    )
                except (ValueError, RuntimeError) as erro:
                    st.error(f"Não foi possível ler os arquivos HTML: {erro}")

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
        f"{len(decisoes)} resultado(s) carregado(s) · {pesquisa['fonte']}"
    )
    if not decisoes:
        st.info("A consulta não retornou sentenças para os critérios informados.")
        return

    comarcas_disp = sorted({d.comarca.strip() or "Não informada" for d in decisoes})
    resultados_disp = sorted({d.resultado for d in decisoes})
    fc1, fc2 = st.columns(2)
    with fc1:
        filtro_comarcas = st.multiselect(
            "Filtrar por comarca:",
            options=comarcas_disp,
            default=[],
            placeholder="Todas as comarcas",
            key="tjsp_filtro_comarca",
        )
    with fc2:
        filtro_resultados = st.multiselect(
            "Filtrar por resultado:",
            options=resultados_disp,
            default=[],
            placeholder="Todos os resultados",
            key="tjsp_filtro_resultado",
        )

    decisoes_filtradas = [
        d for d in decisoes
        if (not filtro_comarcas or (d.comarca.strip() or "Não informada") in filtro_comarcas)
        and (not filtro_resultados or d.resultado in filtro_resultados)
    ]
    if not decisoes_filtradas:
        st.info("Nenhuma decisão corresponde aos filtros selecionados.")
        return

    classificaveis = sum(
        decisao.resultado != "Não identificado" for decisao in decisoes_filtradas
    )
    metricas = st.columns(3)
    metricas[0].metric("Sentenças exibidas", len(decisoes_filtradas))
    metricas[1].metric("Classificadas", classificaveis)
    metricas[2].metric("Sem classificação", len(decisoes_filtradas) - classificaveis)

    resumo_geral = resumir_resultados(decisoes_filtradas)
    st.subheader("Distribuição geral do tema consultado")
    st.bar_chart(
        {item["Resultado"]: item["Quantidade"] for item in resumo_geral},
        horizontal=True,
    )
    renderizar_dataframe(resumo_geral, use_container_width=True, hide_index=True)

    aba_magistrados, aba_varas = st.tabs(["Por magistrado", "Por vara"])
    with aba_magistrados:
        renderizar_dataframe(
            resumir_por(decisoes_filtradas, "magistrado"),
            use_container_width=True,
            hide_index=True,
        )
    with aba_varas:
        renderizar_dataframe(
            resumir_por(decisoes_filtradas, "vara"),
            use_container_width=True,
            hide_index=True,
        )

    with st.expander("Ver metadados e classificação de cada resultado"):
        for indice, decisao in enumerate(decisoes_filtradas, start=1):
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
            if indice < len(decisoes_filtradas):
                st.divider()
