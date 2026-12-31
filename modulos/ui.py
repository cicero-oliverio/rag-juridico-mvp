import pandas as pd
import streamlit as st


def renderizar_dataframe(dados, **opcoes):
    if not st.session_state.get("modo_escuro", False):
        st.dataframe(dados, **opcoes)
        return

    dados_escuros = (
        pd.DataFrame(dados)
        .style.set_properties(**{"background-color": "#111c2b", "color": "#e5edf7"})
    )
    st.dataframe(dados_escuros, **opcoes)
