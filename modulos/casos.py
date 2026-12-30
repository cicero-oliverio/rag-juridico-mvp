from datetime import datetime
import uuid
import streamlit as st
from agente import gerar_docx, obter_supabase
from config import AREAS_JURIDICAS


def _listar_documentos_supabase() -> tuple[list[dict] | None, bool]:
    try:
        supabase = obter_supabase()
        res = (
            supabase.table("historico_documentos")
            .select("id, titulo, modo, tipo_peca, areas, motor, artigos_count, conteudo_markdown, criado_em")
            .order("criado_em", desc=True)
            .limit(50)
            .execute()
        )
        return (res.data or []), True
    except Exception:
        return None, False


def _salvar_documento_supabase(registro: dict) -> bool:
    try:
        supabase = obter_supabase()
        supabase.table("historico_documentos").insert({
            "titulo": registro["titulo"],
            "modo": registro.get("modo", "Nota / Caso"),
            "tipo_peca": registro.get("tipo_peca"),
            "areas": registro.get("areas") or [],
            "motor": registro.get("motor"),
            "artigos_count": int(registro.get("artigos_count") or 0),
            "conteudo_markdown": registro["conteudo_markdown"],
            "plano": registro.get("plano"),
        }).execute()
        return True
    except Exception:
        return False


def _excluir_documento_supabase(doc_id: str) -> bool:
    try:
        supabase = obter_supabase()
        supabase.table("historico_documentos").delete().eq("id", doc_id).execute()
        return True
    except Exception:
        return False


def renderizar_casos():
    st.markdown("""
    <div class="saas-hero">
        <span class="saas-badge">ORGANIZAÇÃO • SUPABASE / SESSÃO</span>
        <h1>🗂️ Meus Casos e Documentos</h1>
        <p>Organize anotações, minutas e pareceres gerados no workspace. Usa a tabela <code>historico_documentos</code> no Supabase quando disponível, ou armazenamento local na sessão.</p>
    </div>
    """, unsafe_allow_html=True)

    st.session_state.setdefault("casos_locais", [])

    dados_remotos, usando_supabase = _listar_documentos_supabase()
    if usando_supabase:
        st.caption("🟢 Persistência ativa no Supabase (`historico_documentos`).")
    else:
        st.caption(
            "🟡 Modo sessão local (para persistir entre acessos, execute "
            "`supabase/migrations/002_historico_observabilidade.sql` no SQL Editor do Supabase)."
        )

    aba_lista, aba_novo = st.tabs(["📂 Documentos Salvos", "➕ Novo Caso / Salvar da Sessão"])

    with aba_novo:
        with st.form("form_novo_caso"):
            titulo = st.text_input("Título do caso:", placeholder="Ex.: Indenização — atraso na entrega (João Silva)")
            c1, c2 = st.columns(2)
            with c1:
                area = st.selectbox("Área:", list(AREAS_JURIDICAS), key="caso_area")
            with c2:
                numero_cnj = st.text_input("Número CNJ (opcional):", placeholder="0000000-00.0000.8.26.0001")
            conteudo = st.text_area(
                "Resumo, fatos, estratégia ou minuta:",
                height=180,
                placeholder="Registre os pontos principais deste caso...",
            )
            salvar = st.form_submit_button("💾 Salvar caso", type="primary", use_container_width=True)

        if salvar:
            if not titulo.strip() or not conteudo.strip():
                st.warning("Informe um título e o conteúdo do caso antes de salvar.")
            else:
                titulo_final = f"{titulo.strip()} ({numero_cnj.strip()})" if numero_cnj.strip() else titulo.strip()
                registro = {
                    "id": str(uuid.uuid4()),
                    "titulo": titulo_final,
                    "modo": "Nota / Caso",
                    "tipo_peca": None,
                    "areas": [area],
                    "motor": "Manual",
                    "artigos_count": 0,
                    "conteudo_markdown": conteudo.strip(),
                    "plano": None,
                    "criado_em": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }
                if usando_supabase and _salvar_documento_supabase(registro):
                    st.success("Caso salvo no Supabase!")
                    st.rerun()
                else:
                    st.session_state["casos_locais"].insert(0, registro)
                    st.success("Caso salvo na sessão atual!")
                    st.rerun()

        historico_sessao = st.session_state.get("historico") or []
        if historico_sessao:
            st.divider()
            st.markdown("#### Importar documento gerado nesta sessão")
            opcoes = {
                f"[{item['horario']}] {item['titulo']}": idx
                for idx, item in enumerate(historico_sessao)
            }
            escolhido = st.selectbox("Selecione um documento da sessão:", list(opcoes.keys()), key="caso_import_sel")
            if st.button("📥 Salvar selecionado em Meus Casos", key="btn_import_caso"):
                item = historico_sessao[opcoes[escolhido]]
                registro = {
                    "id": str(uuid.uuid4()),
                    "titulo": item["titulo"],
                    "modo": "Gerado por IA",
                    "tipo_peca": item["titulo"],
                    "areas": (item.get("plano") or {}).get("areas") or [],
                    "motor": item.get("motor"),
                    "artigos_count": len(item.get("artigos") or []),
                    "conteudo_markdown": item["texto"],
                    "plano": item.get("plano"),
                    "criado_em": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                }
                if usando_supabase and _salvar_documento_supabase(registro):
                    st.success("Documento persistido no Supabase!")
                    st.rerun()
                else:
                    st.session_state["casos_locais"].insert(0, registro)
                    st.success("Documento salvo na sessão atual!")
                    st.rerun()

    with aba_lista:
        registros = dados_remotos if usando_supabase else st.session_state["casos_locais"]
        if not registros:
            st.info("Nenhum caso ou documento salvo ainda. Use a aba **Novo Caso / Salvar da Sessão**.")
            return

        for idx, doc in enumerate(registros):
            data_str = str(doc.get("criado_em") or "")[:19].replace("T", " ")
            areas_str = ", ".join(doc.get("areas") or []) or "Geral"
            with st.expander(f"{doc.get('titulo', 'Sem título')} · {areas_str} · {data_str}"):
                st.markdown(doc.get("conteudo_markdown", ""))
                c1, c2 = st.columns([1, 1])
                with c1:
                    st.download_button(
                        label="📥 Baixar .docx",
                        data=gerar_docx(doc.get("conteudo_markdown", "")),
                        file_name=f"lexrag_caso_{idx+1}.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        key=f"dl_caso_{doc.get('id', idx)}",
                        use_container_width=True,
                    )
                with c2:
                    if st.button("🗑️ Remover", key=f"del_caso_{doc.get('id', idx)}", use_container_width=True):
                        if usando_supabase:
                            _excluir_documento_supabase(str(doc["id"]))
                        else:
                            st.session_state["casos_locais"] = [
                                item for item in st.session_state["casos_locais"]
                                if item.get("id") != doc.get("id")
                            ]
                        st.rerun()
