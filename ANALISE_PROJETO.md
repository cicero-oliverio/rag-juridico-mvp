# Análise do Projeto LexRAG — Sugestões de Melhorias e Testes

## Visão Geral

O **LexRAG** é um workspace jurídico interno (MVP) construído com **Streamlit** que integra:
- **RAG (Retrieval-Augmented Generation)** com base legislativa no Supabase (vetores 768-d Gemini)
- **Múltiplos provedores LLM** com fallback inteligente (Gemini → OpenRouter → NVIDIA NIM → Groq)
- **Ingestão automatizada** de legislação do Planalto + Súmulas (STF/STJ) via GitHub Actions
- **Ferramentas auxiliares**: análise de contratos, consulta processual (DataJud/TJSP), calculadoras jurídicas, pesquisa de sentenças TJSP

---

## Arquitetura Atual

```
app.py (Streamlit + navegação + autenticação)
├── agente.py (núcleo: planejamento, busca híbrida/lexical, geração DOCX, fallback LLM)
├── ingestao.py (coleta Planalto, parsing, embeddings, upsert Supabase)
├── leitor_documentos.py (DOCX local, PDF pypdf/Gemini OCR, imagens Gemini)
├── verificador_citacoes.py (extração/normalização/validação de citações de artigos)
├── comparador_contratos.py (difflib unificado)
├── calculadoras.py (prazos CPC, correção monetária BCB/SGS)
├── datajud.py (API pública CNJ DataJud)
├── jurisprudencia_tjsp.py (scraper Banco de Sentenças TJSP)
├── consulta_tjsp_esaj.py (scraper e-SAJ para partes)
└── modulos/ (UI por funcionalidade)
    ├── peticoes.py, resposta_peca.py
    ├── contratos.py
    ├── pesquisa_acervo.py
    ├── analise_decisoes_tjsp.py
    ├── calculadoras.py
    ├── consulta_processos.py
    └── casos.py
```

---

## ✅ Pontos Fortes

1. **Fallback robusto de LLMs** com ordem configurável e chaves Gemini redundantes
2. **Busca híbrida (RRF) + fallback lexical** no Supabase
3. **Anti-alucinação**: verificador de citações compara artigos citados vs. recuperados
4. **Ingestão incremental** com detecção de mudanças por `chunk_id` e comparação de campos
5. **Tratamento de cota diária Gemini** com troca de chave e erro explícito para retry posterior
6. **Privacidade por design**: consentimento explícito, DOCX local, PDF/imagens só no Gemini, nada no Supabase
7. **Testes abrangentes** (11 arquivos, ~150 testes) com mocks, cobrindo parsing, fallback, UI (AppTest)
8. **Estrutura modular** separando lógica (`agente.py`, `ingestao.py`) da UI (`modulos/`)

---

## 🔧 Sugestões de Melhorias

### 1. Arquitetura e Código

| Área | Sugestão | Prioridade |
|------|----------|------------|
| **Configuração** | Migrar `config.py` para **Pydantic Settings** (`pydantic-settings`) com validação de tipos, valores padrão e `.env` automático. Elimina `os.getenv` espalhado. | Alta |
| **Cache de clientes** | Substituir dicionários globais (`_clientes_supabase`, `_clientes_gemini`) por `@lru_cache` ou classe `ClientManager` com ciclo de vida controlado. Facilita testes e evita vazamento de estado. | Média |
| **Agente** | Dividir `agente.py` (~630 linhas) em: `planning.py`, `retrieval.py`, `generation.py`, `docx.py`, `stats.py`. Reduz acoplamento e melhora testabilidade. | Média |
| **Ingestão** | Extrair `PlanaltoScraper`, `ArticleChunker`, `EmbeddingGenerator`, `SupabaseUpserter` como classes com interfaces claras. Permite testar parsing isoladamente. | Média |
| **Tipagem** | Adicionar `TypedDict`/`Pydantic models` para payloads Supabase (`buscar_artigos_hibrido`, `obter_resumo_acervo`). Evita `dict` solto e erros de chave. | Média |
| **Logging** | Configurar `logging` estruturado (JSON) com níveis por módulo; adicionar `correlation_id` por request para rastreamento. | Baixa |

### 2. Funcionalidades

| Funcionalidade | Melhoria | Prioridade |
|----------------|----------|------------|
| **Histórico persistente** | A tabela `historico_documentos` (migration 002) existe mas não é obrigatória. Tornar persistência padrão e adicionar migração automática (Alembic) ou script `init_db.py`. | Alta |
| **Busca semântica pura** | Adicionar opção de busca **apenas por embedding** (sem RRF) para comparação de qualidade. | Média |
| **Re-ranking** | Integrar *cross-encoder* (ex: `bge-reranker-base` via ONNX local ou API) para reordenar top-k antes do LLM. | Média |
| **Citações automáticas no DOCX** | No `gerar_docx`, converter citações detectadas (`Art. 18`) em hyperlinks internos para a aba de artigos. | Baixa |
| **Versionamento de minutas** | Salvar snapshots da minuta a cada iteração do chat (já existe `estrategia_atualizada`, mas não versionado). | Baixa |
| **Exportação em lote** | Botão "Exportar todos os documentos da sessão como ZIP (DOCX/MD)". | Baixa |
| **Filtros avançados no Acervo** | Busca por hierarquia (livro/título/capítulo), vigência, data de atualização. | Baixa |

### 3. Segurança e Privacidade

| Item | Ação | Prioridade |
|------|------|------------|
| **Sanitização de entrada** | Validar/sanitizar `relato` e textos colados contra *prompt injection* (já há aviso no system prompt, mas adicionar camada de heurística: detectar "ignore instruções", "system:", etc.). | Alta |
| **Rate limiting por sessão** | Limitar chamadas LLM/minuto por usuário (ex: 30 req/min) para evitar cota estouro acidental. | Média |
| **Auditoria de acesso** | Log estruturado de: login, geração de minuta, leitura de PDF, consulta DataJud (sem gravar conteúdo sensível). | Média |
| **Expiração de sessão** | Timeout configurável (ex: 30 min inatividade) + limpeza automática de `st.session_state` sensível. | Baixa |

### 4. Performance e Escalabilidade

| Item | Ação | Prioridade |
|------|------|------------|
| **Connection pooling** | Supabase client já usa pool HTTP; verificar `max_connections` no Supabase e ajustar `pool_size` se necessário. | Baixa |
| **Batch embeddings otimizado** | `batch_size=20` + `sleep(13s)` = ~92 req/min. No Free Tier (1.500 req/dia), permite ~16 min/dia. Considerar `batch_size=50` + `sleep(30s)` se cota aumentar. | Baixa |
| **Cache de buscas frequentes** | `@st.cache_data(ttl=3600)` em `pesquisar_acervo_direto` e `buscar_artigos` para consultas repetidas. | Média |
| **Streaming de resposta LLM** | Usar `stream=True` nos provedores OpenAI-compatíveis e `st.write_stream` para UX responsiva. | Média |

### 5. UX/UI

| Item | Ação | Prioridade |
|------|------|------------|
| **Feedback de progresso granular** | No `st.status`, mostrar: "Gerando embedding...", "Buscando no Supabase...", "Chamando LLM (Groq)...", etc. | Média |
| **Modo "Rascunho rápido"** | Toggle para pular busca híbrida e usar apenas lexical (mais rápido, menos preciso). | Baixa |
| **Shortcuts de teclado** | `Ctrl+Enter` para gerar, `Escape` para limpar, setas para navegar histórico. | Baixa |
| **Tema escuro completo** | Verificar `tema_escuro.css` cobre todos componentes (dataframe, status, chat, expanders). | Baixa |

### 6. DevOps e CI/CD

| Item | Ação | Prioridade |
|------|------|------------|
| **GitHub Actions: testes** | Workflow `tests.yml` rodando `python -m unittest discover -s tests -v` em PRs + push main. | Alta |
| **GitHub Actions: lint/type-check** | Adicionar `ruff check .`, `mypy --strict` (ou `--disallow-untyped-defs`). | Alta |
| **Dependabot** | Ativar para `requirements.txt` + GitHub Actions. | Média |
| **Dockerfile** | Imagem multi-stage (builder + runtime) com `python:3.12-slim`, non-root user, healthcheck. | Média |
| **Deploy automático** | Streamlit Cloud / Fly.io / Cloud Run com secrets do GitHub. | Baixa |

---

## 🧪 Sugestões de Testes Adicionais

### Cobertura Atual (Resumo)
| Módulo | Testes | Foco |
|--------|--------|------|
| `ingestao` | 8 | Parsing HTML, chunking, embeddings, cota, retry |
| `agente` | 11 | JSON parsing, DOCX, busca híbrida/lexical, fallback LLM, chat, fluxo |
| `verificador_citacoes` | 4 | Normalização, extração, verificação |
| `jurisprudencia_tjsp` | 9 | Parser, classificação, importação, período, percentuais |
| `datajud` | 5 | Normalização CNJ, alias tribunal, API key, parsing resposta |
| `calculadoras` | 5 | Feriados, prazos (úteis/corridos), correção BCB |
| `leitor_documentos` | 12 | DOCX, PDF (local/multimodal), imagens, fallback Gemini |
| `comparador_contratos` | 3 | Diff, formatação |
| `consulta_tjsp_esaj` | 7 | TLS retry, extração partes, validação CNJ |
| `frontend` | 14 | AppTest: validações, navegação, chat, consentimento, abas |

**Total: ~88 testes** — boa base, mas há lacunas.

---

### Testes Unitários Faltantes (Prioridade Alta)

#### `agente.py` — Núcleo Crítico
```python
# tests/test_agente_adicional.py

class TestPlanejamentoJuridico(unittest.TestCase):
    """Validação do schema Pydantic e fallbacks."""
    def test_planejamento_valido_todas_areas(self): ...
    def test_planejamento_area_invalida_cai_para_todas(self): ...
    def test_planejamento_json_malformado_usa_fallback(self): ...

class TestBuscarArtigos(unittest.TestCase):
    """Edge cases da busca."""
    def test_buscar_artigos_limite_zero_retorna_vazio(self): ...
    def test_buscar_artigos_sem_areas_filtro_none(self): ...
    def test_buscar_artigos_rpc_retorna_string_json(self): ...
    def test_buscar_artigos_embedding_falha_todas_chaves(self): ...

class TestGerarDocx(unittest.TestCase):
    """Cobertura completa do gerador DOCX."""
    def test_heading_niveis_1_2_3(self): ...
    def test_blockquote_com_negrito_italico(self): ...
    def test_lista_numerada_mantem_formatacao(self): ...
    def test_tabela_nao_quebra_layout(self): ...
    def test_rodape_contem_aviso_lexrag(self): ...
    def test_texto_muito_longo_nao_estoura_memoria(self): ...

class TestExecutarFluxoJuridico(unittest.TestCase):
    """Fluxos completos por modo."""
    def test_modo_auditoria_contrato_estrutura_topicos(self): ...
    def test_modo_parecer_enquadramento_subsunção_fato_norma(self): ...
    def test_modo_minuta_peticao_silogismo_explicito(self): ...
    def test_deduplicacao_chunk_id_entre_material_e_processual(self): ...
    def test_artigos_vazios_retorna_mensagem_amigavel(self): ...
```

#### `ingestao.py` — Pipeline de Dados
```python
# tests/test_ingestao_adicional.py

class TestFatiarPorArtigos(unittest.TestCase):
    """Edge cases de parsing legislativo."""
    def test_artigo_com_paragrafo_unico_sem_incisos(self): ...
    def test_artigo_com_incisos_e_alineas(self): ...
    def test_artigo_revogado_com_parenteses_variados(self): ...
    def test_hierarquia_parcial_apenas_titulo_capitulo(self): ...
    def test_lei_sem_artigos_levanta_erro(self): ...

class TestFatiarSumulas(unittest.TestCase):
    def test_sumula_vinculante_vs_comum(self): ...
    def test_sumula_cancelada_superada_revogada(self): ...
    def test_sumula_multilinha_continuidade(self): ...

class TestGerarEmbeddingsESalvar(unittest.TestCase):
    def test_batch_size_maior_que_total(self): ...
    def test_upsert_falha_parcial_rollback_logado(self): ...
    def test_troca_chave_gemini_no_meio_do_lote(self): ...
```

#### `verificador_citacoes.py` — Anti-Alucinação
```python
# tests/test_verificador_citacoes_adicional.py

class TestExtrairCitacoes(unittest.TestCase):
    def test_citacao_artigo_com_ponto_final(self): ...
    def test_citacao_artigo_com_virgula_e_e(self): ...
    def test_citacao_artigo_romano_nao_suportado(self): ...  # atual só numérico
    def test_citacao_leide_artigo_ex_lei_8078_art_18(self): ...
    def test_citacao_em_parenteses_ou_colchetes(self): ...

class TestVerificarCitacoes(unittest.TestCase):
    def test_artigo_recuperado_sem_diploma(self): ...
    def test_artigo_recuperado_numero_diferente_formato(self): ...  # "18" vs "18º"
    def test_multiplos_artigos_mesmo_numero_diplomas_diferentes(self): ...
```

#### `calculadoras.py` — Utilitários Jurídicos
```python
# tests/test_calculadoras_adicional.py

class TestCalcularPrazoProcessual(unittest.TestCase):
    def test_prazo_1_dia_util(self): ...
    def test_prazo_atravessa_ano_novo(self): ...
    def test_prazo_carnaval_2025_2026(self): ...
    def test_feriado_local_em_sabado_nao_afeta(self): ...
    def test_modo_invalido_levanta_valueerror(self): ...

class TestCalcularCorrecaoMonetaria(unittest.TestCase):
    def test_indices_vazios_retorna_valor_original(self): ...
    def test_valor_zero(self): ...
    def test_juros_zero_apenas_correcao(self): ...
    def test_indice_com_virgula_decimal_brasileira(self): ...
```

#### `datajud.py` / `consulta_tjsp_esaj.py` — Integrações Externas
```python
# tests/test_integracoes_externas.py

class TestDataJud(unittest.TestCase):
    def test_resposta_sem_hits_processo_nao_encontrado(self): ...
    def test_resposta_com_movimentos_vazios(self): ...
    def test_assuntos_detalhados_com_codigo_none(self): ...
    def test_complementos_tabelados_varios_tipos(self): ...

class TestConsultaTjspEsaj(unittest.TestCase):
    def test_pagina_resultado_sem_tabela_partes(self): ...
    def test_parte_sem_advogado(self): ...
    def test_espólio_com_inventariante_e_advogado(self): ...
    def test_numero_cnj_com_zeros_esquerda(self): ...
```

---

### Testes de Integração (Prioridade Média)

```python
# tests/test_integration.py

class TestFluxoCompletoPeticaoInicial(unittest.TestCase):
    """Teste end-to-end mockado: relato -> planejamento -> busca -> minuta."""
    @patch("agente.chamar_llm_com_fallback")
    @patch("agente.buscar_artigos")
    @patch("agente.obter_supabase")
    def test_peticao_inicial_civel_com_citacoes_validas(self, mock_supabase, mock_buscar, mock_llm):
        # Configura mocks sequenciais
        # Verifica: plano areas=["Civel"], artigos > 0, minuta contém silogismo

class TestFluxoCompletoAuditoriaContrato(unittest.TestCase):
    @patch("agente.chamar_llm_com_fallback")
    @patch("agente.buscar_artigos")
    @patch("agente.obter_supabase")
    def test_auditoria_identifica_clausula_abusiva_cdc_art_51(self, ...):
        # Verifica se output menciona CDC Art. 51 e cláusula específica

class TestIngestaoCompletaUmaLei(unittest.TestCase):
    """Testa pipeline ingestão de uma lei do catálogo."""
    @patch("ingestao.criar_sessao_http")
    @patch("ingestao.gerar_embeddings_e_salvar")
    @patch("ingestao.buscar_artigos_existentes")
    def test_ingestao_cdc_incremental_so_novos(self, ...):
        # Simula HTML com 2 artigos, 1 já no banco -> só 1 embedding gerado
```

---

### Testes de Contrato / Schema (Prioridade Média)

```python
# tests/test_schemas.py

class TestSupabaseRpcSchemas(unittest.TestCase):
    """Valida que payloads RPC matcham funções no Supabase."""
    def test_buscar_artigos_hibrido_payload_keys(self):
        payload = {"query_text": "", "query_embedding": [], "filtro_areas": [], "match_count": 8}
        # Assert keys esperadas

    def test_buscar_artigos_lexical_payload_keys(self): ...

    def test_obter_resumo_acervo_response_shape(self):
        # Espera: list[dict] com diploma, numero_lei, areas, artigos_indexados, atualizado_em
```

---

### Testes de Frontend (AppTest) — Expansão (Prioridade Baixa)

```python
# tests/test_frontend_adicional.py

class TestTelaContratos(unittest.TestCase):
    def test_aba_comparacao_renderiza_diff_e_metricas(self): ...
    def test_botao_enviar_alteracoes_para_auditoria_copia_texto(self): ...

class TestTelaPesquisaAcervo(unittest.TestCase):
    def test_busca_direta_sem_llm_exibe_artigos_com_score(self): ...
    def test_tabela_acervo_ordenavel_por_colunas(self): ...

class TestTelaCalculadoras(unittest.TestCase):
    def test_prazo_uteis_calcula_e_exibe_metricas(self): ...
    def test_correcao_monetaria_consulta_bcb_e_exibe_detalhes(self): ...

class TestTelaAnaliseDecisoes(unittest.TestCase):
    def test_filtro_comarca_atualiza_tabelas(self): ...
    def test_percentuais_ocultos_abaixo_min_group_sample(self): ...

class TestTelaCasos(unittest.TestCase):
    def test_salvar_caso_local_e_persistir_supabase(self): ...
    def test_importar_do_historico_da_sessao(self): ...
    def test_excluir_caso_remove_da_lista(self): ...
```

---

### Testes de Performance / Carga (Opcional)

```python
# tests/test_performance.py (usar pytest-benchmark ou locust)

def test_buscar_artigos_latencia_p95_abaixo_2s(benchmark):
    # Mock Supabase com latência simulada
    result = benchmark(buscar_artigos, supabase, "termo", ["Civel"], 8)
    assert result.stats.mean < 2.0

def test_gerar_embeddings_lote_100_artigos_tempo_razoavel(benchmark):
    # Com API real ou mock com delay
```

---

### Testes de Mutação (Mutmut) — Qualidade dos Testes

```bash
pip install mutmut
mutmut run --paths-to-mutate agente.py,ingestao.py,verificador_citacoes.py,calculadoras.py
# Meta: > 80% mutation score
```

---

## 📋 Plano de Ação Sugerido (Próximos 30 Dias)

| Semana | Foco | Entregáveis |
|--------|------|-------------|
| **1** | **Fundação** | `pyproject.toml` + `pydantic-settings`, `ruff`, `mypy`, GitHub Actions `tests.yml` + `lint.yml`, Dockerfile |
| **2** | **Testes Críticos** | `test_agente_adicional.py`, `test_ingestao_adicional.py`, `test_verificador_citacoes_adicional.py` (meta: +30 testes) |
| **3** | **Integração + Schemas** | `test_integration.py`, `test_schemas.py`, `test_integracoes_externas.py` |
| **4** | **Frontend + Mutação** | Expandir `test_frontend.py` (+10 testes), rodar `mutmut`, corrigir gaps |
| **Contínuo** | **Observabilidade** | Logging estruturado, healthcheck endpoint, métricas de latência LLM/Supabase |

---

## 📦 Dependências Recomendadas para Adicionar

```txt
# requirements-dev.txt
ruff==0.5.0
mypy==1.10.0
pydantic-settings==2.3.0
pytest==8.2.0
pytest-cov==5.0.0
mutmut==3.2.0
pytest-benchmark==4.0.0
alembic==1.13.0  # para migrações Supabase (se mover para SQL direto)
```

---

## 🎯 Métricas de Sucesso

| Métrica | Atual | Alvo (30 dias) |
|---------|-------|----------------|
| Cobertura de testes (linhas) | ~65% | > 85% |
| Testes unitários | 88 | > 130 |
| Mutation score | N/A | > 80% |
| Lint (ruff) | N/A | 0 erros |
| Type check (mypy) | N/A | 0 erros (strict) |
| CI/CD passing | Manual | 100% automático em PR |

---

## 📝 Notas Finais

O projeto está **bem estruturado para um MVP** com boas práticas de:
- Separação lógica/UI
- Fallbacks resilientes
- Privacidade por design
- Testes com mocks realistas

Os principais investimentos de alto retorno agora são:
1. **Tipagem forte + validação de config** (elimina classe de bugs em produção)
2. **CI/CD obrigatório** (garante qualidade contínua)
3. **Testes de integração do fluxo jurídico completo** (valida o "caminho feliz" crítico)
4. **Observabilidade** (debug rápido quando usuários reportam "não funcionou")

---

*Documento gerado em 2026-12-31. Atualize conforme o projeto evolui.*