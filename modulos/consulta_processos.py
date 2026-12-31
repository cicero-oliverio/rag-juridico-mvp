import csv
import io
import json
import os
import requests
import streamlit as st
from datajud import (
    TRIBUNAIS_ESTADUAIS,
    TRIBUNAIS_SUPERIORES,
    consultar_processo_datajud,
    normalizar_numero_cnj,
)
from consulta_tjsp_esaj import URL_CONSULTA_TJSP, consultar_partes_tjsp_esaj
from modulos.ui import renderizar_dataframe


def _obter_datajud_api_key() -> str:
    chave = (os.getenv("DATAJUD_API_KEY") or "").strip()
    if chave:
        return chave
    try:
        return str(st.secrets.get("DATAJUD_API_KEY", "") or "").strip()
    except Exception:
        return ""


def _movimentos_para_csv(movimentos: list[dict]) -> bytes:
    if not movimentos:
        return b""
    buffer = io.StringIO()
    campos = list(movimentos[0].keys())
    writer = csv.DictWriter(buffer, fieldnames=campos, delimiter=";")
    writer.writeheader()
    writer.writerows(movimentos)
    return buffer.getvalue().encode("utf-8-sig")


def _formatar_valor_codigo(nome: str, codigo) -> str:
    if codigo is not None and str(codigo) != "":
        return f"{nome} (`{codigo}`)"
    return nome


def _consultar_e_guardar_partes_tjsp(numero_cnj: str) -> None:
    digitos = normalizar_numero_cnj(numero_cnj)
    st.session_state.pop("ultimo_esaj_tjsp", None)
    st.session_state.pop("erro_esaj_tjsp", None)
    try:
        with st.spinner("Consultando as partes no e-SAJ/TJSP..."):
            consulta = consultar_partes_tjsp_esaj(numero_cnj)
        st.session_state["ultimo_esaj_tjsp"] = consulta
    except (ValueError, RuntimeError, requests.RequestException) as erro:
        st.session_state["erro_esaj_tjsp"] = {
            "numero_digitos": digitos,
            "mensagem": str(erro),
        }


def renderizar_consulta_datajud():
    st.markdown("""
    <div class="saas-hero">
        <span class="saas-badge">API PÚBLICA • CNJ DATAJUD</span>
        <h1>🏛️ Consulta Processual DataJud</h1>
        <p>Consulte metadados públicos e movimentações do CNJ; para processos encontrados do TJSP, o e-SAJ também é consultado para exibir as partes.</p>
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
        st.session_state.pop("ultimo_datajud", None)
        st.session_state.pop("ultimo_esaj_tjsp", None)
        st.session_state.pop("erro_esaj_tjsp", None)
        try:
            with st.spinner("Consultando base pública do CNJ (DataJud)..."):
                resultado = consultar_processo_datajud(
                    numero,
                    api_key=chave_datajud,
                    alias_tribunal=aliases_tribunais[tribunal_escolha],
                )
            st.session_state["ultimo_datajud"] = resultado
            if resultado.get("encontrado"):
                numero_resultado = resultado["numero_cnj"]
                digitos_resultado = normalizar_numero_cnj(numero_resultado)
                if digitos_resultado[13:16] == "826":
                    _consultar_e_guardar_partes_tjsp(numero_resultado)
        except requests.exceptions.Timeout:
            st.session_state.pop("ultimo_datajud", None)
            st.session_state.pop("ultimo_esaj_tjsp", None)
            st.session_state.pop("erro_esaj_tjsp", None)
            st.error(
                "A API do DataJud (CNJ) demorou demais para responder (timeout). "
                "Isso é comum quando o portal está instável ou quando o servidor do "
                "Streamlit Cloud sofre restrição/lentidão para acessar domínios `.jus.br`. "
                "Tente novamente em instantes ou execute a consulta localmente."
            )
        except (ValueError, RuntimeError, requests.RequestException) as erro:
            st.session_state.pop("ultimo_datajud", None)
            st.session_state.pop("ultimo_esaj_tjsp", None)
            st.session_state.pop("erro_esaj_tjsp", None)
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

    numero_resultado_digitos = normalizar_numero_cnj(resultado["numero_cnj"])
    erro_esaj = st.session_state.get("erro_esaj_tjsp")
    if (
        numero_resultado_digitos[13:16] == "826"
        and erro_esaj
        and erro_esaj.get("numero_digitos") == numero_resultado_digitos
    ):
        if st.button("Tentar novamente buscar as partes", key="btn_retry_esaj_partes"):
            _consultar_e_guardar_partes_tjsp(resultado["numero_cnj"])
        erro_esaj = st.session_state.get("erro_esaj_tjsp")
        if erro_esaj and erro_esaj.get("numero_digitos") == numero_resultado_digitos:
            st.warning(
                "Os dados do DataJud foram carregados, mas não foi possível consultar "
                f"as partes no e-SAJ: {erro_esaj['mensagem']}"
            )
            st.link_button(
                "Abrir portal oficial do e-SAJ",
                URL_CONSULTA_TJSP,
                key="link_esaj_fallback",
            )

    instancias = resultado.get("instancias") or [resultado]
    if len(instancias) > 1:
        rotulos = [
            f"{inst['grau']} — {inst['orgao_julgador']} ({inst['tribunal']})"
            for inst in instancias
        ]
        indice_sel = st.selectbox(
            f"Este processo possui {len(instancias)} registros/instâncias no DataJud:",
            options=range(len(instancias)),
            format_func=lambda idx: rotulos[idx],
            key="datajud_instancia_sel",
        )
        proc = instancias[indice_sel]
    else:
        proc = instancias[0]

    st.success(f"Processo localizado: **{proc['numero_cnj']}** ({proc['tribunal']})")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Grau", proc["grau"])
    m2.metric("Ajuizamento", proc["data_ajuizamento"])
    m3.metric("Sistema / Formato", f"{proc['sistema']} · {proc['formato']}")
    m4.metric("Movimentações", len(proc["movimentos"]))

    aba_dados, aba_movs, aba_json = st.tabs([
        "📋 Dados do Processo",
        f"🕒 Movimentações ({len(proc['movimentos'])})",
        "🧩 JSON Bruto",
    ])

    with aba_dados:
        col_esq, col_dir = st.columns(2)
        with col_esq:
            with st.container(border=True):
                st.markdown("#### Identificação e Tramitação")
                st.markdown(f"**Número CNJ:** `{proc['numero_cnj']}`")
                st.markdown(f"**ID no índice:** `{proc.get('id', '—')}`")
                st.markdown(f"**Tribunal:** {proc['tribunal']} (`{proc['tribunal_alias']}`)")
                st.markdown(f"**Grau / Instância:** {proc['grau']}")
                st.markdown(f"**Sistema:** {_formatar_valor_codigo(proc['sistema'], proc.get('sistema_codigo'))}")
                st.markdown(f"**Formato:** {_formatar_valor_codigo(proc['formato'], proc.get('formato_codigo'))}")
                sigilo = proc.get("nivel_sigilo")
                st.markdown(f"**Nível de sigilo:** `{sigilo if sigilo is not None else '—'}`")
                st.markdown(f"**Data de ajuizamento:** {proc['data_ajuizamento']}")
                st.markdown(f"**Última atualização:** {proc['ultima_atualizacao']}")

        with col_dir:
            with st.container(border=True):
                st.markdown("#### Classe, Órgão Julgador e Assuntos")
                st.markdown(f"**Classe:** {_formatar_valor_codigo(proc['classe'], proc.get('classe_codigo'))}")
                st.markdown(f"**Órgão julgador:** {_formatar_valor_codigo(proc['orgao_julgador'], proc.get('orgao_codigo'))}")
                st.markdown(f"**Código IBGE do município:** `{proc.get('orgao_ibge') or '—'}`")
                st.divider()
                st.markdown("**Assuntos (TPU / CNJ):**")
                assuntos_det = proc.get("assuntos_detalhados") or []
                if assuntos_det:
                    for assunto in assuntos_det:
                        st.markdown(f"- {_formatar_valor_codigo(assunto['nome'], assunto.get('codigo'))}")
                else:
                    st.caption("Nenhum assunto informado.")

        numero_proc_digitos = normalizar_numero_cnj(proc["numero_cnj"])
        consulta_esaj = st.session_state.get("ultimo_esaj_tjsp")
        if (
            consulta_esaj
            and consulta_esaj.get("numero_digitos") == numero_proc_digitos
        ):
            st.divider()
            st.markdown("#### Partes (cadastro público do e-SAJ/TJSP)")
            st.caption(
                "Papéis e nomes conforme o cadastro do tribunal. "
                "Confirme os dados na fonte oficial."
            )
            linhas_partes = [
                {
                    "Papel no processo": parte["papel"],
                    "Parte": parte["nome"],
                    "Representação / informação relacionada": "; ".join(
                        f"{detalhe['tipo']}: {detalhe['nome']}"
                        for detalhe in parte["detalhes"]
                    ) or "—",
                }
                for parte in consulta_esaj["partes"]
            ]
            renderizar_dataframe(linhas_partes, use_container_width=True, hide_index=True)
            st.link_button("Abrir processo no e-SAJ", consulta_esaj["url_fonte"])
        elif numero_proc_digitos[13:16] != "826":
            st.caption(
                "A consulta automática de partes está disponível apenas para processos do TJSP."
            )

    with aba_movs:
        movimentos = proc["movimentos"]
        if not movimentos:
            st.info("Nenhuma movimentação registrada para esta instância.")
        else:
            cm1, cm2 = st.columns([3, 1])
            with cm1:
                filtro_mov = st.text_input(
                    "Filtrar movimentações (palavra-chave ou código):",
                    placeholder="Ex.: sentença, despacho, conclusão, 193",
                    key="datajud_filtro_mov",
                )
            with cm2:
                st.write("")
                st.download_button(
                    label="📥 Exportar CSV",
                    data=_movimentos_para_csv(movimentos),
                    file_name=f"datajud_{proc['numero_cnj'].replace('.', '_').replace('-', '_')}.csv",
                    mime="text/csv",
                    use_container_width=True,
                    key="dl_datajud_csv",
                )

            termo = filtro_mov.strip().casefold()
            filtrados = [
                m for m in movimentos
                if not termo or termo in " ".join(str(v) for v in m.values()).casefold()
            ]
            st.caption(f"Exibindo {len(filtrados)} de {len(movimentos)} movimentação(ões), da mais recente para a mais antiga.")
            renderizar_dataframe(filtrados, use_container_width=True, hide_index=True)

    with aba_json:
        st.caption("Retorno integral (`_source`) fornecido pela API pública do DataJud/CNJ para esta instância.")
        raw_data = proc.get("raw") or proc
        st.download_button(
            label="📥 Baixar JSON completo",
            data=json.dumps(raw_data, ensure_ascii=False, indent=2).encode("utf-8"),
            file_name=f"datajud_{proc['numero_cnj'].replace('.', '_').replace('-', '_')}.json",
            mime="application/json",
            key="dl_datajud_json",
        )
        st.json(raw_data)
