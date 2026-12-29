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
| **Redação de Petições** | Gera minutas a partir dos fatos informados e de artigos recuperados da base. |
| **Análise de Contratos** | Extrai conteúdo de arquivos ou texto colado e auxilia na identificação de riscos e omissões. |
| **Pesquisa Jurídica** | Pesquisa artigos e produz um parecer de enquadramento com base no acervo. |
| **Acervo Legislativo** | Lista os diplomas indexados e permite busca direta por artigos, sem geração de texto por LLM. |

Na análise de contratos, são aceitos arquivos **PDF, DOCX, PNG, JPG/JPEG e WEBP**. DOCX é extraído localmente; PDFs e imagens são enviados ao Gemini para transcrição.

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
```

O `.env` está listado no `.gitignore`. **Não publique nem versione chaves ou senhas.** No GitHub Actions, configure os segredos necessários em **Settings → Secrets and variables → Actions**.

### 2. Configuração do Supabase

O código espera uma tabela chamada `artigos_lei`, contendo os campos usados pela aplicação e pela ingestão, incluindo:

- `id`, `chunk_id`, `diploma`, `numero_lei`, `artigo`, `areas`;
- `hierarquia`, `texto_oficial`, `conteudo_embedding`, `vigente`;
- `embedding` vetorial com **768 dimensões**.

Também espera estas funções RPC:

- `buscar_artigos_hibrido`, chamada com `query_text`, `query_embedding`, `filtro_areas` e `match_count`;
- `buscar_artigos_lexical`, chamada com `query_text`, `filtro_areas` e `match_count`.

**As migrações SQL e definições dessas RPCs não estão versionadas neste repositório.** Configure a tabela, índices, permissões e funções no Supabase antes de usar pesquisa e ingestão. A aplicação tenta a busca lexical quando a busca híbrida falha.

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
5. Compara artigos existentes e processa somente artigos novos ou alterados.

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

Execute os testes disponíveis com a biblioteca padrão do Python:

```bash
python -m unittest discover -s tests -v
```

Atualmente, há testes focados na decodificação de HTML UTF-16 do Planalto e na interrupção controlada quando a cota diária de embeddings se esgota.

## 🗂️ Estrutura do projeto

```text
.
├── app.py                       # Aplicação Streamlit, autenticação e navegação
├── agente.py                    # Fluxo jurídico, LLM, Supabase e geração de DOCX
├── ingestao.py                  # Coleta, segmentação e indexação da legislação
├── leitor_documentos.py         # Extração de DOCX e leitura multimodal
├── modulos/
│   ├── contratos.py             # Interface de análise de contratos
│   ├── peticoes.py              # Interface de redação de petições
│   └── pesquisa_acervo.py       # Pesquisa jurídica e consulta ao acervo
├── estilo.css                   # Estilos do tema claro
├── tema_escuro.css              # Ajustes do tema escuro
├── tests/
│   └── test_ingestao.py         # Testes focados de ingestão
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

O catálogo legislativo está limitado aos diplomas definidos em `CATALOGO_LEIS`; a ingestão não sincroniza jurisprudência. As respostas dos modelos podem conter erros ou omissões e devem ser revisadas por uma pessoa responsável.

