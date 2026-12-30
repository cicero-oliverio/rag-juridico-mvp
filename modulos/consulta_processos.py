import os
import requests
import streamlit as st
from datajud import (
    TRIBUNAIS_ESTADUAIS,
    TRIBUNAIS_SUPERIORES,
    consultar_processo_datajud,
)


def _obter_datajud_api_key() -> str:
    chave = (os.getenv("DATAJUD_API_KEY") or "").strip()
    if chave:
        return chave
    try:
        return str(st.secrets.get("DATAJUD_API_KEY", "") or "").strip()
    except Exception:
        return ""


def renderizar_consulta_datajud():
    st.markdown("""
    <div class="saas-hero">
        <span class="saas-badge">API PÚBLICA • CNJ DATAJUD</span>
        <h1>🏛️ Consulta Processual DataJud</h1>
        <p>Consulte metadados públicos e movimentações de processos usando a API aberta e gratuita do Conselho Nacional de Justiça.</p>
    </div>
    """, unsafe_allow_html=True)

    chave_datajud = _obter_datajud_api_key()
    if not chave_datajud:
        st.info(
            "Para consultar processos, configure a variável `DATAJUD_API_KEY` no arquivo `.env` "
            "ou nos Secrets do Streamlit com a chave pública gratuita do DataJud/CNJ."
        )

    aliases_tribunais = {
        "Automático (pelo número CNJ)": None,
        **{f"TJ{alias.split('_tj')[1].upper()}": alias for alias in sorted(TRIBUNAIS_ESTADUAIS.values())},
        **{f"TRF{i}": f"api_publica_trf{i}" for i in range(1, 7)},
        **{f"TRT{i}": f"api_publica_trt{i}" for i in range(1, 25)},
        **TRIBUNAIS_SUPERIORES,
    }

    c1, c2 = st.columns([2.2, 1])
    with c1:
        numero = st.text_input(
            "Número do processo (padrão CNJ):",
            placeholder="0000000-00.0000.8.26.0001",
            key="datajud_numero",
        )
    with c2:
        tribunal_escolha = st.selectbox(
            "Tribunal:",
            options=list(aliases_tribunais.keys()),
            key="datajud_tribunal",
        )

    if st.button("🔎 Consultar no DataJud", type="primary", use_container_width=True, key="btn_datajud"):
        try:
            with st.spinner("Consultando base pública do CNJ (DataJud)..."):
                resultado = consultar_processo_datajud(
                    numero,
                    api_key=chave_datajud,
                    alias_tribunal=aliases_tribunais[tribunal_escolha],
                )
            st.session_state["ultimo_datajud"] = resultado
        except requests.exceptions.Timeout:
            st.session_state.pop("ultimo_datajud", None)
            st.error(
                "A API do DataJud (CNJ) demorou demais para responder (timeout). "
                "Isso é comum quando o portal está instável ou quando o servidor do "
                "Streamlit Cloud sofre restrição/lentidão para acessar domínios `.jus.br`. "
                "Tente novamente em instantes ou execute a consulta localmente."
            )
        except (ValueError, RuntimeError, requests.RequestException) as erro:
            st.session_state.pop("ultimo_datajud", None)
            st.error(f"Não foi possível consultar o processo: {erro}")

    resultado = st.session_state.get("ultimo_datajud")
    if not resultado:
        return

    if not resultado["encontrado"]:
        st.warning(
            f"Processo `{resultado['numero_cnj']}` não localizado no índice público "
            f"`{resultado['tribunal_alias']}` (processos sigilosos não constam na API aberta)."
        )
        return

    st.success(f"Processo localizado: **{resultado['numero_cnj']}** ({resultado['tribunal']})")
    m1, m2, m3 = st.columns(3)
    m1.metric("Grau", resultado["grau"])
    m2.metric("Ajuizamento", resultado["data_ajuizamento"])
    m3.metric("Movimentos (exibidos)", len(resultado["movimentos"]))

    with st.container(border=True):
        st.markdown(f"**Classe:** {resultado['classe']}")
        st.markdown(f"**Órgão julgador:** {resultado['orgao_julgador']}")
        st.markdown(f"**Assuntos:** {', '.join(resultado['assuntos']) or 'Não informados'}")
        if resultado["ultima_atualizacao"]:
            st.caption(f"Última atualização no DataJud: {resultado['ultima_atualizacao']}")

    if resultado["movimentos"]:
        st.subheader("Últimas movimentações")
        st.dataframe(resultado["movimentos"], use_container_width=True, hide_index=True)
