-- Migração opcional: histórico persistente e observabilidade de execuções LLM/RAG
-- Execute no SQL Editor do Supabase quando desejar ativar persistência entre sessões.

create table if not exists public.historico_documentos (
    id uuid primary key default gen_random_uuid(),
    usuario_id text,
    titulo text not null,
    modo text not null,
    tipo_peca text,
    areas text[] not null default '{}',
    motor text,
    artigos_count integer not null default 0,
    conteudo_markdown text not null,
    plano jsonb,
    criado_em timestamptz not null default now()
);

create index if not exists idx_historico_documentos_usuario_criado
    on public.historico_documentos (usuario_id, criado_em desc);

create table if not exists public.metricas_execucao (
    id bigserial primary key,
    operacao text not null,
    provedor text,
    duracao_ms integer,
    artigos_recuperados integer,
    sucesso boolean not null default true,
    erro_tipo text,
    criado_em timestamptz not null default now()
);

create index if not exists idx_metricas_execucao_criado
    on public.metricas_execucao (criado_em desc);
