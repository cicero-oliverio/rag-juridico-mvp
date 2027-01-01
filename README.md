# ⚖️ LexRAG — Workspace Jurídico

Aplicação interna de apoio à pesquisa e produção de documentos jurídicos. Usa legislação indexada no Supabase e modelos de IA para recuperar artigos e auxiliar na redação e análise de documentos.

> **Importante:** o LexRAG é um MVP interno. Textos, análises e minutas gerados por IA devem ser conferidos por profissional habilitado antes de qualquer uso jurídico.

## 📌 Índice

- [O que o projeto faz](#-o-que-o-projeto-faz)
- [Como funciona](#-como-funciona)
- [Requisitos](#-requisitos)
- [Configuração](#-configuração)
- [Executar localmente](#-executar-localmente)
- [Ingestão da legislação](#-ingestão-da-legislação)
- [Testes](#-testes)
- [Estrutura do projeto](#-estrutura-do-projeto)
- [Limitações e solução de problemas](#-limitações-e-solução-de-problemas)

## ✨ O que o projeto faz

O menu lateral da aplicação oferece:

| Área | Descrição |
| --- | --- |
| **Visão Geral** | Métricas da base legislativa e histórico da sessão atual. |
| **Redação de Petições** | Gera minutas a partir dos fatos informados e da base legal; também analisa PDFs processuais, permite revisar a estratégia via chat e prepara respostas ou recursos. |
| **Análise de Contratos** | Extrai conteúdo de arquivos ou texto colado e auxilia na identificação de riscos e omissões. |
| **Pesquisa Jurídica** | Pesquisa artigos e produz um parecer de enquadramento com base no acervo. |
| **Acervo Legislativo** | Lista os diplomas indexados e permite busca direta por artigos, sem geração de texto por LLM. |
| **Análise de Sentenças TJSP** | Consulta sob demanda o Banco de Sentenças público e exibe contagens descritivas por tema, magistrado e vara. |
| **Consulta Processual DataJud** | Consulta metadados e movimentações públicas do CNJ e, para processos do TJSP, busca automaticamente as partes no e-SAJ oficial. |

Na análise de contratos, são aceitos arquivos **PDF, DOCX, PNG, JPG/JPEG e WEBP**. DOCX é extraído localmente; PDFs e imagens são enviados ao Gemini para transcrição. No fluxo de resposta a peças, aceita-se um PDF de até 20 MB e texto extraído de até 60.000 caracteres; a pessoa usuária precisa autorizar o envio antes da leitura. O conteúdo extraído pode ser enviado aos provedores de IA configurados durante análise, chat e redação. Termos de busca e embeddings derivados vão ao Supabase para recuperar legislação; o PDF e seu texto integral não são gravados lá. O fluxo mantém conteúdo e minutas no estado da sessão; o botão **Limpar documento e análise** remove o documento/análise, mas preserva minutas geradas no histórico da sessão.

O fluxo de resposta permite revisar o texto extraído, escolher área, tipo de peça e polo representado, gerar uma análise inicial com legislação recuperada, conversar para ajustar a estratégia e, por fim, criar uma minuta de resposta ou recurso. Cada mensagem do chat exibe uma resposta imediata e uma estratégia consolidada; a versão mais recente é incluída na minuta seguinte. Prazos, cabimento, fatos, provas e citações devem ser confirmados nos autos por profissional habilitado.

## 🧭 Como funciona

```text
Pessoa usuária
      │
      ▼
Streamlit (interface e estado da sessão)
      │
      ▼
agente.py (planejamento, recuperação e geração)
      ├── Gemini: embeddings e, quando configurado, geração de texto
      ├── Outros provedores LLM: fallback para geração
      └── Supabase: busca híbrida e lexical dos artigos

ingestao.py ── Planalto → extração de artigos → embeddings → Supabase
```

O fluxo de geração planeja a pesquisa, busca artigos no Supabase e passa o contexto recuperado ao modelo para gerar uma minuta ou análise. A interface mantém o histórico no estado da sessão do Streamlit; não é um histórico persistente de usuários.

## 🧰 Requisitos

- Python **3.12 recomendado** (o workflow de ingestão usa Python 3.12).
- Conta/projeto Supabase com a tabela e funções descritas em [Configuração do Supabase](#2-configuração-do-supabase).
- Chave Gemini para embeddings e leitura multimodal.
- Uma senha interna para acessar a aplicação.
- Chaves de outros provedores LLM são opcionais e habilitam o fallback correspondente.

## 🔐 Configuração

### 1. Criar o arquivo `.env`

Na raiz do projeto, crie `.env`:

```dotenv
# Acesso à interface
APP_PASSWORD=defina-uma-senha-interna

# Supabase
SUPABASE_URL=https://SEU-PROJETO.supabase.co
SUPABASE_KEY=sua-chave-do-supabase

# Gemini: obrigatório para embeddings e leitura de PDFs/imagens
GEMINI_API_KEY=sua-chave-gemini

# Opcional: segunda chave Gemini
GEMINI_API_KEY_2=

# Provedores alternativos de geração (opcionais)
GROQ_API_KEY=
NVIDIA_API_KEY=
OPENROUTER_API_KEY=

# Consulta processual pública CNJ / DataJud (opcional)
DATAJUD_API_KEY=

# Modelos alternativos (opcionais; sobrescrevem os padrões do código)
GEMINI_TEXT_MODEL=gemini-3.5-flash-lite
GROQ_MODEL_JSON=openai/gpt-oss-20b
GROQ_MODEL_TEXT=openai/gpt-oss-120b
NVIDIA_MODEL=nvidia/llama-3.3-nemotron-super-49b-v1.5
OPENROUTER_MODEL=google/gemma-4-31b-it:free
```

O `.env` está listado no `.gitignore`. **Não publique nem versione chaves ou senhas.** No GitHub Actions, configure os segredos necessários em **Settings → Secrets and variables → Actions**.

No fallback automático, Gemini e OpenRouter são tentados antes de NVIDIA NIM e Groq. Os modelos GPT-OSS da Groq têm cobrança por token; a Groq só será chamada automaticamente se os provedores anteriores falharem, ou primeiro se for escolhida explicitamente como motor.

### 2. Configuração do Supabase

O código espera uma tabela chamada `artigos_lei`, contendo os campos usados pela aplicação e pela ingestão, incluindo:

- `id`, `chunk_id`, `diploma`, `numero_lei`, `artigo`, `areas`;
- `hierarquia`, `texto_oficial`, `conteudo_embedding`, `vigente`;
- `status_ingestao` e `motivo_atualizacao`, para identificar a última inserção ou atualização;
- `embedding` vetorial com **768 dimensões**.

Também espera estas funções RPC:

- `buscar_artigos_hibrido`, chamada com `query_text`, `query_embedding`, `filtro_areas` e `match_count`;
- `buscar_artigos_lexical`, chamada com `query_text`, `filtro_areas` e `match_count`.

As migrações em [`supabase/migrations/`](./supabase/migrations/) definem a tabela, índices e RPCs. Aplique-as em ordem no projeto Supabase antes de usar pesquisa e ingestão. Se o banco já estiver configurado, aplique as migrações `003_indexar_numero_lei.sql` e `004_auditoria_ingestao_artigos.sql`; a primeira inclui números de leis no índice textual e reindexa os artigos existentes sem nova ingestão, e a segunda adiciona os campos de auditoria da ingestão. A aplicação tenta a busca lexical quando a busca híbrida falha.

## ▶️ Executar localmente

Na raiz do repositório:

### Linux / macOS

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

### Windows (PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

Abra o endereço exibido pelo Streamlit, normalmente <http://localhost:8501>, e entre com o valor de `APP_PASSWORD`.

## 📚 Ingestão da legislação

O script [ingestao.py](./ingestao.py):

1. Consulta os diplomas listados em `CATALOGO_LEIS` no portal do Planalto.
2. Extrai e separa o texto por artigos.
3. Gera embeddings Gemini de 768 dimensões.
4. Faz upsert no Supabase por `chunk_id`.
5. Compara artigos existentes e processa somente artigos novos ou alterados, registrando `status_ingestao` e os campos modificados em `motivo_atualizacao`. Esses campos refletem a última inserção/atualização, não um histórico de todas as execuções; registros anteriores à migração ficam sem motivo retroativo.

Se uma lei do catálogo não aparecer no acervo legislativo, execute a ingestão para sincronizar seus artigos.

Para executar manualmente:

```bash
source .venv/bin/activate
python ingestao.py
```

No Windows, ative o ambiente virtual pelo comando de PowerShell da seção anterior antes de executar o script.

O workflow [ingestao_leis.yml](./.github/workflows/ingestao_leis.yml) executa a ingestão diariamente às **09:00 UTC** e também pode ser iniciado manualmente pela aba **Actions** do GitHub. Ele precisa dos segredos `SUPABASE_URL`, `SUPABASE_KEY`, `GEMINI_API_KEY` e, opcionalmente, `GEMINI_API_KEY_2`.

### Limite diário do Gemini

O plano gratuito do Gemini pode limitar a quantidade diária de embeddings. Quando isso acontecer:

- a execução é interrompida e marcada como falha, para não indicar sincronização completa;
- lotes já confirmados continuam salvos no Supabase;
- execute `python ingestao.py` novamente após a renovação da cota: a comparação incremental ignora os artigos já sincronizados;
- duas chaves Gemini do mesmo projeto compartilham a cota desse projeto.

## 🧪 Testes

Com as dependências do projeto instaladas, execute a suíte:

```bash
python -m unittest discover -s tests -v
```

Para executar as verificações de qualidade localmente:

```bash
python -m pip install -r requirements-dev.txt
ruff check .
mypy
```

Os workflows `tests.yml` e `lint.yml` executam automaticamente testes, lint e type-check em pushes e pull requests para `main`. O mypy está em modo `strict` para os módulos tipados em `pyproject.toml`; a cobertura será ampliada gradualmente para os demais módulos.

Os testes usam `unittest` e o teste de interface usa o `AppTest` já incluído no Streamlit. Cobrem ingestão e atualização de artigos, parsing/classificação da pesquisa TJSP, fallback de busca e fluxo jurídico, leitura de DOCX/PDF e estados de validação das telas. Chamadas a Gemini, Supabase e TJSP são simuladas nos testes automatizados.

## 🗂️ Estrutura do projeto

```text
.
├── app.py                       # Aplicação Streamlit, autenticação e navegação
├── agente.py                    # Fluxo jurídico, LLM, Supabase e geração de DOCX
├── ingestao.py                  # Coleta, segmentação e indexação da legislação
├── jurisprudencia_tjsp.py       # Consulta limitada e parser do Banco de Sentenças TJSP
├── leitor_documentos.py         # Extração de DOCX e leitura multimodal
├── modulos/
│   ├── analise_decisoes_tjsp.py # Interface para análise descritiva das sentenças
│   ├── contratos.py             # Interface de análise de contratos
│   ├── peticoes.py              # Interface de redação de petições
│   └── pesquisa_acervo.py       # Pesquisa jurídica e consulta ao acervo
├── estilo.css                   # Estilos do tema claro
├── tema_escuro.css              # Ajustes do tema escuro
├── tests/
│   ├── test_agente.py           # Busca jurídica, fluxo e geração DOCX
│   ├── test_frontend.py         # Estados das telas Streamlit via AppTest
│   ├── test_ingestao.py         # Extração, segmentação e embeddings
│   ├── test_jurisprudencia_tjsp.py # Conector, parser e classificação descritiva
│   └── test_leitor_documentos.py # Extração e roteamento de documentos
└── .github/workflows/
    └── ingestao_leis.yml        # Ingestão agendada no GitHub Actions
```

## ⚠️ Limitações e solução de problemas

| Sintoma | Causa provável / ação |
| --- | --- |
| `APP_PASSWORD não configurada` | Defina `APP_PASSWORD` no `.env` e reinicie o Streamlit. |
| Erro de conexão ou função RPC ausente | Confira `SUPABASE_URL`, `SUPABASE_KEY`, tabela, permissões e RPCs no projeto Supabase. |
| Falha ao gerar embeddings ou ler PDF/imagem | Confira `GEMINI_API_KEY`, disponibilidade do modelo e limites da conta. |
| `429 RESOURCE_EXHAUSTED` durante a ingestão | É limite do provedor. Aguarde a renovação da cota e execute a ingestão novamente. |
| Nenhum artigo extraído de um diploma | Confira a disponibilidade/formato da página oficial e a extração antes de alterar a base. |
| Banco de Sentenças TJSP indisponível ou sem resultados | Confira os critérios na fonte oficial; a interface do portal pode mudar e a consulta não acessa decisões fora do período/páginas selecionados. |

### Pesquisa de sentenças e limites de interpretação

A opção **Análise de Sentenças TJSP** consulta a interface pública do Banco de Sentenças somente quando acionada pela pessoa usuária, com limite de cinco páginas (até 50 resultados) e intervalo de até um ano. A consulta depende de uma interface web do TJSP, não de uma API pública documentada, e pode deixar de funcionar se o portal mudar ou se o host bloquear conexões TLS de saída. Nesse caso, pesquise no portal oficial, salve até cinco páginas de resultados como HTML e importe os arquivos na tela; o conteúdo é processado em memória pelo servidor, sem gravar o HTML em armazenamento ou enviar decisões a provedores de IA. Os resultados extraídos ficam apenas no estado da sessão.

A classificação do dispositivo usa expressões do trecho final retornado pelo portal; resultados não identificados e possíveis erros de classificação devem ser conferidos na fonte oficial. Percentuais são ocultados em grupos com menos de 20 decisões classificáveis. Mesmo acima desse limite, os números são apenas descritivos da amostra recuperada: não representam previsão, recomendação jurídica, perfil definitivo de magistrado ou garantia sobre casos futuros. A busca depende da expressão e dos filtros selecionados, e os metadados/textos disponíveis no portal podem ser incompletos.

O catálogo legislativo está limitado aos diplomas definidos em `CATALOGO_LEIS`; a ingestão não sincroniza jurisprudência. As respostas dos modelos podem conter erros ou omissões e devem ser revisadas por uma pessoa responsável.

