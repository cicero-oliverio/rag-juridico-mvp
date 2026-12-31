from datetime import date, timedelta
import requests
import streamlit as st
from calculadoras import (
    SERIES_BCB,
    calcular_correcao_monetaria,
    calcular_prazo_processual,
    consultar_serie_bcb,
)
from modulos.ui import renderizar_dataframe


def _parsear_feriados_extras(texto: str) -> set[date]:
    extras: set[date] = set()
    for parte in texto.replace(",", "\n").splitlines():
        item = parte.strip()
        if not item:
            continue
        try:
            dia, mes, ano = item.split("/")
            extras.add(date(int(ano), int(mes), int(dia)))
        except ValueError:
            raise ValueError(f"Data inválida em feriados locais: '{item}'. Use o formato DD/MM/AAAA.")
    return extras


def renderizar_calculadoras():
    st.markdown("""
    <div class="saas-hero">
        <span class="saas-badge">UTILITÁRIOS • 100% GRATUITO</span>
        <h1>🧮 Calculadoras Jurídicas</h1>
        <p>Contagem de prazos processuais (CPC) e atualização monetária com índices oficiais públicos do Banco Central (SGS).</p>
    </div>
    """, unsafe_allow_html=True)
    st.warning(
        "Ferramentas de apoio estimativo: confira sempre feriados locais, suspensões de "
        "expediente, termos iniciais e critérios judiciais nos autos."
    )

    aba_prazo, aba_correcao = st.tabs(["📅 Prazo Processual", "💰 Correção Monetária (BCB)"])

    with aba_prazo:
        c1, c2, c3 = st.columns(3)
        with c1:
            data_base = st.date_input(
                "Data da intimação/publicação:",
                value=date.today(),
                format="DD/MM/YYYY",
                key="calc_prazo_data",
            )
        with c2:
            dias = st.number_input("Prazo (dias):", min_value=1, max_value=3650, value=15, key="calc_prazo_dias")
        with c3:
            modo_label = st.selectbox("Contagem:", ["Dias úteis (CPC)", "Dias corridos"], key="calc_prazo_modo")

        feriados_txt = st.text_area(
            "Feriados locais / suspensões extras (opcional, um por linha — DD/MM/AAAA):",
            height=80,
            placeholder="Ex: 25/01/2026\n09/07/2026",
            key="calc_prazo_extras",
        )
        if st.button("Calcular vencimento", type="primary", use_container_width=True, key="btn_calc_prazo"):
            try:
                extras = _parsear_feriados_extras(feriados_txt)
                modo = "uteis" if "úteis" in modo_label else "corridos"
                res = calcular_prazo_processual(data_base, int(dias), modo=modo, feriados_extras=extras)
                m1, m2, m3 = st.columns(3)
                m1.metric("1º dia do prazo", res["primeiro_dia"].strftime("%d/%m/%Y"))
                m2.metric("Data final (vencimento)", res["data_final"].strftime("%d/%m/%Y"))
                m3.metric("Dias não úteis pulados", res["dias_nao_uteis_pulados"])
                st.caption(
                    "Regra aplicada: exclui o dia do começo, inicia no 1º dia útil seguinte "
                    "e prorroga o vencimento para o próximo dia útil (CPC, art. 224)."
                )
            except ValueError as erro:
                st.error(str(erro))

    with aba_correcao:
        c1, c2 = st.columns(2)
        with c1:
            valor = st.number_input("Valor original (R$):", min_value=0.0, value=1000.0, step=100.0, key="calc_corr_valor")
            indice_nome = st.selectbox("Índice oficial (Banco Central):", list(SERIES_BCB.keys()), key="calc_corr_indice")
            juros_pct = st.number_input("Juros de mora simples (% ao mês):", min_value=0.0, value=1.0, step=0.1, key="calc_corr_juros")
        with c2:
            hoje = date.today()
            dt_ini = st.date_input("Data inicial:", value=hoje - timedelta(days=365), format="DD/MM/YYYY", key="calc_corr_ini")
            dt_fim = st.date_input("Data final:", value=hoje, format="DD/MM/YYYY", key="calc_corr_fim")

        if st.button("Consultar BCB e calcular", type="primary", use_container_width=True, key="btn_calc_corr"):
            try:
                with st.spinner("Consultando série histórica do Banco Central (SGS)..."):
                    indices = consultar_serie_bcb(SERIES_BCB[indice_nome], dt_ini, dt_fim)
                    if not indices:
                        st.info("A API do Banco Central não retornou registros para o período selecionado.")
                    else:
                        res = calcular_correcao_monetaria(valor, indices, juros_mensal_pct=juros_pct)
                        m1, m2, m3, m4 = st.columns(4)
                        m1.metric("Valor corrigido", f"R$ {res['valor_corrigido']:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
                        m2.metric("Correção", f"R$ {res['correcao']:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
                        m3.metric("Juros simples", f"R$ {res['juros']:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
                        m4.metric("Total estimado", f"R$ {res['valor_total']:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
                        st.caption(
                            f"{res['meses']} competência(s) • Variação acumulada: {res['variacao_pct']:.2f}% "
                            f"• Fator: {res['fator_acumulado']:.6f}"
                        )
                        with st.expander("Ver memória de cálculo mensal"):
                            renderizar_dataframe(
                                res["detalhes"],
                                use_container_width=True,
                                hide_index=True,
                            )
            except (ValueError, RuntimeError, requests.RequestException) as erro:
                st.error(f"Não foi possível calcular a atualização monetária: {erro}")
