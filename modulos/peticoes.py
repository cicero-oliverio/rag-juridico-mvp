import hashlib
from datetime import datetime
import streamlit as st
from agente import executar_fluxo_juridico, responder_chat_peca
from leitor_documentos import (
    MAX_EXTRACTED_TEXT_CHARS,
    MAX_PDF_SIZE_BYTES,
    extrair_texto_pdf,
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
        area_pet = st.selectbox("Vara / Área:", ["Automática (IA detecta)", "Civel", "Criminal", "Familia", "Previdenciario", "Trabalhista"])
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
                    st.error(f"Erro: {e}")

    if "ultimo_pet" in st.session_state:
        renderizar_resultado_fn(st.session_state["ultimo_pet"], "peticao")


def renderizar_analise_resposta_peca(provedor_ia: str, renderizar_resultado_fn):
    st.markdown("""
    <div class="saas-hero">
        <span class="saas-badge">ANÁLISE DE DOCUMENTOS PROCESSUAIS</span>
        <h1>📄 Analisar e responder a uma peça recebida</h1>
    </div>
    """, unsafe_allow_html=True)
    _renderizar_resposta_pdf(provedor_ia, renderizar_resultado_fn, exibir_titulo=False)


def renderizar_peticoes(provedor_ia: str, renderizar_resultado_fn):
    renderizar_redacao_pecas(provedor_ia, renderizar_resultado_fn)
    _renderizar_resposta_pdf(provedor_ia, renderizar_resultado_fn)


def _renderizar_resposta_pdf(
    provedor_ia: str,
    renderizar_resultado_fn,
    exibir_titulo: bool = True,
):
    upload_id = st.session_state.setdefault("resposta_pdf_upload_id", 0)
    if exibir_titulo:
        st.divider()
        st.markdown("### 📄 Analisar e responder a uma peça recebida")
    st.write(
        "Envie uma petição ou decisão em PDF para extrair o conteúdo, mapear questões "
        "e lacunas, discutir a estratégia e preparar uma minuta de resposta ou recurso."
    )
    st.markdown(
        '<div class="privacy-notice"><strong>Antes de enviar:</strong> o PDF vai ao '
        'Gemini para extração. O texto extraído pode ser enviado a outros provedores '
        "de IA para análise e elaboração da minuta.</div>",
        unsafe_allow_html=True,
    )
    with st.expander("Detalhes sobre privacidade, provedores e armazenamento"):
        st.markdown(
            "O PDF é enviado ao Gemini para leitura. O texto extraído poderá ser enviado "
            "aos provedores configurados (Gemini, Groq, NVIDIA NIM e/ou OpenRouter) durante "
            "a análise, o chat e a redação, conforme o fallback. No modo automático, Groq "
            "é tentado por último; seus modelos GPT-OSS são cobrados por token. Selecionar "
            "Groq como motor faz a chamada primeiro.\n\n"
            "Termos de busca e embeddings derivados são enviados ao Supabase para consultar "
            "a base legal. O PDF e o texto integral não são gravados no Supabase. O conteúdo "
            "fica na sessão do Streamlit, e as minutas geradas permanecem no histórico da "
            "sessão. Não envie documentos sem autorização."
        )

    with st.container(border=True):
        st.markdown("#### 1. Envie o documento")
        arquivo = st.file_uploader(
            "Petição, decisão ou outro documento processual em PDF",
            type=["pdf"],
            max_upload_size=MAX_PDF_SIZE_BYTES // (1024 * 1024),
            key=f"resposta_pdf_upload_{upload_id}",
        )
        if arquivo is not None or st.session_state.get("resposta_pdf_texto"):
            if st.button("🧹 Limpar documento e análise", key="resposta_pdf_limpar"):
                for chave in list(st.session_state):
                    if chave.startswith("resposta_pdf_") and chave != "resposta_pdf_upload_id":
                        st.session_state.pop(chave, None)
                st.session_state["resposta_pdf_upload_id"] = upload_id + 1
                st.rerun()

    hash_arquivo = (
        hashlib.sha256(arquivo.getvalue()).hexdigest()
        if arquivo is not None
        else None
    )
    hash_para_consentimento = hash_arquivo or st.session_state.get(
        "resposta_pdf_hash_fonte"
    )
    with st.container(border=True):
        st.markdown("#### 2. Autorize o processamento")
        consentimento = st.checkbox(
            "Autorizo o envio do PDF ao Gemini e do texto extraído aos provedores de IA para análise e redação.",
            key=f"resposta_pdf_consentimento_{hash_para_consentimento or 'sem_arquivo'}",
        )
        extrair_documento = st.button(
            "📥 Extrair texto do PDF",
            key="resposta_pdf_extrair",
            type="primary",
            use_container_width=True,
        )

    if extrair_documento:
        if arquivo is None:
            st.warning("Anexe um PDF antes de iniciar a leitura.")
        elif not consentimento:
            st.warning("Confirme a autorização de envio aos serviços de IA para continuar.")
        else:
            try:
                texto_extraido = extrair_texto_pdf(arquivo.getvalue())
                if not texto_extraido.strip():
                    raise RuntimeError("Não foi possível extrair texto do PDF.")
                if len(texto_extraido) > MAX_EXTRACTED_TEXT_CHARS:
                    raise ValueError(
                        "O texto extraído excede 60.000 caracteres. "
                        "Use uma versão menor ou selecione as páginas relevantes."
                    )
                st.session_state["resposta_pdf_texto"] = texto_extraido
                st.session_state["resposta_pdf_nome"] = arquivo.name
                st.session_state["resposta_pdf_hash_fonte"] = hash_arquivo
                st.session_state["resposta_pdf_hash_consentido"] = hash_arquivo
                for chave in (
                    "resposta_pdf_contexto_analise",
                    "resposta_pdf_analise",
                    "resposta_pdf_plano",
                    "resposta_pdf_artigos",
                    "resposta_pdf_motor",
                    "resposta_pdf_conversa",
                    "resposta_pdf_estrategia_atualizada",
                    "resposta_pdf_minuta",
                    "resposta_pdf_orientacoes",
                ):
                    st.session_state.pop(chave, None)
                st.success(f"Texto extraído de {arquivo.name}. Revise antes de analisar.")
                st.rerun()
            except (RuntimeError, ValueError) as erro:
                st.error(f"Não foi possível ler o PDF: {erro}")

    hash_fonte = st.session_state.get("resposta_pdf_hash_fonte")
    if arquivo is not None and hash_fonte and hash_arquivo != hash_fonte:
        st.info("Novo PDF selecionado. Extraia o texto desse arquivo antes de continuar.")
        return

    if not st.session_state.get("resposta_pdf_texto"):
        return

    st.caption(
        f"Arquivo: {st.session_state.get('resposta_pdf_nome', 'PDF')} · "
        "O texto abaixo pode ser corrigido antes da análise."
    )
    texto_documento = st.text_area(
        "Texto extraído do documento",
        height=260,
        key="resposta_pdf_texto",
    )
    coluna_area, coluna_peca, coluna_polo = st.columns(3)
    with coluna_area:
        area = st.selectbox(
            "Área jurídica",
            ["Automática (IA detecta)", "Civel", "Criminal", "Familia", "Previdenciario", "Trabalhista"],
            key="resposta_pdf_area",
        )
    with coluna_peca:
        tipo_peca = st.selectbox(
            "Resposta ou recurso pretendido",
            [
                "Contestação",
                "Réplica",
                "Recurso de Apelação",
                "Agravo de Instrumento",
                "Embargos de Declaração",
                "Contrarrazões de Apelação",
                "Manifestação / resposta",
                "Outro (definir nas orientações)",
            ],
            key="resposta_pdf_tipo",
        )
    with coluna_polo:
        polo = st.selectbox(
            "Polo representado",
            [
                "Selecione o polo representado",
                "Autor / Requerente",
                "Réu / Requerido",
                "Recorrente",
                "Recorrido",
            ],
            key="resposta_pdf_polo",
        )

    contexto_atual = (texto_documento, area, tipo_peca, polo)
    contexto_anterior = st.session_state.get("resposta_pdf_contexto_analise")
    if contexto_anterior is not None and contexto_anterior != contexto_atual:
        for chave in (
            "resposta_pdf_contexto_analise",
            "resposta_pdf_analise",
            "resposta_pdf_plano",
            "resposta_pdf_artigos",
            "resposta_pdf_motor",
            "resposta_pdf_conversa",
            "resposta_pdf_estrategia_atualizada",
            "resposta_pdf_minuta",
        ):
            st.session_state.pop(chave, None)
        st.info("O documento ou os critérios mudaram. Execute novamente a análise.")

    if st.button("⚖️ Analisar documento e estratégia", key="resposta_pdf_analisar"):
        if not consentimento:
            st.warning("Confirme a autorização de envio aos serviços de IA para continuar.")
        elif polo == "Selecione o polo representado":
            st.warning("Selecione o polo que você representa.")
        elif not texto_documento.strip():
            st.warning("O texto do documento está vazio.")
        else:
            for chave in (
                "resposta_pdf_analise",
                "resposta_pdf_plano",
                "resposta_pdf_artigos",
                "resposta_pdf_motor",
                "resposta_pdf_conversa",
                "resposta_pdf_estrategia_atualizada",
                "resposta_pdf_minuta",
            ):
                st.session_state.pop(chave, None)
            with st.status("Analisando o documento e recuperando legislação...", expanded=True) as status:
                try:
                    plano, artigos, analise, motor = executar_fluxo_juridico(
                        texto_documento,
                        area,
                        "Parecer de Enquadramento",
                        tipo_peca,
                        polo,
                        provedor_ia,
                    )
                    if not artigos:
                        st.warning(analise)
                        status.update(
                            label="⚠️ Não foi possível recuperar legislação para a análise",
                            state="complete",
                            expanded=False,
                        )
                    else:
                        st.session_state["resposta_pdf_contexto_analise"] = contexto_atual
                        st.session_state["resposta_pdf_analise"] = analise
                        st.session_state["resposta_pdf_plano"] = plano
                        st.session_state["resposta_pdf_artigos"] = artigos
                        st.session_state["resposta_pdf_motor"] = motor
                        st.session_state["resposta_pdf_conversa"] = []
                        status.update(
                            label="✅ Análise inicial concluída",
                            state="complete",
                            expanded=False,
                        )
                except (RuntimeError, ValueError) as erro:
                    status.update(label="❌ Erro na análise", state="error")
                    st.error(f"Não foi possível analisar o documento: {erro}")

    analise = st.session_state.get("resposta_pdf_analise")
    if not analise or st.session_state.get("resposta_pdf_contexto_analise") != contexto_atual:
        return

    st.markdown("#### Análise inicial e estratégia")
    st.caption(f"Modelo: {st.session_state['resposta_pdf_motor']}")
    st.markdown(analise)
    with st.expander("Base legal recuperada e triagem"):
        st.json(st.session_state["resposta_pdf_plano"])
        for artigo in st.session_state["resposta_pdf_artigos"]:
            st.markdown(
                f"**{artigo.get('diploma')} ({artigo.get('numero_lei')}) — "
                f"Art. {artigo.get('artigo')}**"
            )
            st.write(artigo.get("texto_oficial", ""))

    st.markdown("#### Ajustar a estratégia pelo chat")
    st.caption(
        "A resposta aparecerá nesta conversa. A estratégia consolidada mais recente "
        "será incluída na minuta quando você a gerar."
    )
    for mensagem in st.session_state["resposta_pdf_conversa"]:
        with st.chat_message(mensagem["role"]):
            st.markdown(mensagem["content"])

    conversa = st.session_state["resposta_pdf_conversa"]
    if len(conversa) >= 20:
        st.info("Limite de 10 interações atingido. Use as orientações abaixo para novos ajustes.")
        mensagem_usuario = None
    else:
        mensagem_usuario = st.chat_input(
            "Pergunte ou peça ajustes na análise e estratégia",
            key="resposta_pdf_chat",
        )
    if mensagem_usuario:
        conversa_enviada = [*conversa, {"role": "user", "content": mensagem_usuario}]
        if not consentimento:
            st.warning("Confirme a autorização de envio aos serviços de IA para continuar.")
        else:
            st.session_state["resposta_pdf_conversa"] = conversa_enviada
            with st.chat_message("user"):
                st.markdown(mensagem_usuario)
            with st.chat_message("assistant"):
                try:
                    with st.spinner("Preparando resposta e estratégia consolidada..."):
                        resposta, motor_chat = responder_chat_peca(
                            texto_documento,
                            analise,
                            conversa_enviada,
                            tipo_peca,
                            polo,
                            provedor_ia,
                        )
                    st.markdown(resposta)
                    st.caption(f"Modelo: {motor_chat}")
                    st.session_state["resposta_pdf_conversa"] = [
                        *conversa_enviada,
                        {"role": "assistant", "content": resposta},
                    ]
                    st.session_state["resposta_pdf_estrategia_atualizada"] = resposta
                except (RuntimeError, ValueError) as erro:
                    st.error(f"Não foi possível atualizar a estratégia: {erro}")

    estrategia_atualizada = st.session_state.get("resposta_pdf_estrategia_atualizada")
    if estrategia_atualizada:
        with st.container(border=True):
            st.markdown("#### Estratégia consolidada que será usada na minuta")
            st.markdown(estrategia_atualizada)

    orientacoes = st.text_area(
        "Fatos adicionais e orientações para a minuta",
        key="resposta_pdf_orientacoes",
        placeholder="Inclua a versão do cliente, provas disponíveis, pontos a impugnar e ajustes combinados no chat.",
        height=120,
    )
    if st.button("📝 Gerar minuta de resposta ou recurso", key="resposta_pdf_gerar"):
        documento_autorizado = consentimento and (
            st.session_state.get("resposta_pdf_hash_consentido") == hash_fonte
            and hash_fonte is not None
        )
        if not documento_autorizado:
            st.warning("A autorização de envio aos serviços de IA é necessária para gerar a minuta.")
        else:
            conversa_formatada = "\n\n".join(
                f"{'USUÁRIO' if mensagem['role'] == 'user' else 'ASSISTENTE'}: "
                f"{mensagem['content']}"
                for mensagem in st.session_state["resposta_pdf_conversa"]
            )
            contexto_minuta = (
                f"DOCUMENTO PROCESSUAL RECEBIDO:\n{texto_documento}\n\n"
                f"ANÁLISE E ESTRATÉGIA INICIAL:\n{analise}\n\n"
                f"ESTRATÉGIA CONSOLIDADA MAIS RECENTE DO CHAT:\n"
                f"{estrategia_atualizada or '(nenhuma revisão pelo chat)'}\n\n"
                f"AJUSTES DISCUTIDOS NO CHAT:\n{conversa_formatada or '(nenhum)'}\n\n"
                f"FATOS ADICIONAIS E ORIENTAÇÕES DO USUÁRIO:\n{orientacoes or '(nenhum)'}"
            )
            with st.status("Pesquisando legislação e redigindo a minuta...", expanded=True) as status:
                try:
                    plano, artigos, texto, motor = executar_fluxo_juridico(
                        contexto_minuta,
                        area,
                        "Minuta de Petição Completa",
                        tipo_peca,
                        polo,
                        provedor_ia,
                    )
                    if not artigos:
                        st.warning(texto)
                        status.update(
                            label="⚠️ Nenhum artigo foi recuperado; minuta não gerada",
                            state="complete",
                            expanded=False,
                        )
                    else:
                        registro = {
                            "horario": datetime.now().strftime("%H:%M:%S"),
                            "titulo": f"{tipo_peca} ({', '.join(plano.get('areas', []))})",
                            "relato": (
                                f"Minuta de {tipo_peca} gerada a partir de "
                                f"{st.session_state.get('resposta_pdf_nome', 'PDF')}"
                            ),
                            "plano": plano,
                            "artigos": artigos,
                            "texto": texto,
                            "motor": motor,
                        }
                        st.session_state["historico"].insert(0, registro)
                        st.session_state["resposta_pdf_minuta"] = registro
                        status.update(
                            label="✅ Minuta concluída para revisão",
                            state="complete",
                            expanded=False,
                        )
                except (RuntimeError, ValueError) as erro:
                    status.update(label="❌ Erro ao gerar a minuta", state="error")
                    st.error(f"Não foi possível gerar a minuta: {erro}")

    if st.session_state.get("resposta_pdf_minuta"):
        st.warning(
            "Minuta preliminar: confira fatos, documentos, cabimento, competência, "
            "prazos e referências legais nos autos com profissional habilitado antes de usar."
        )
        renderizar_resultado_fn(st.session_state["resposta_pdf_minuta"], "resposta_pdf")
