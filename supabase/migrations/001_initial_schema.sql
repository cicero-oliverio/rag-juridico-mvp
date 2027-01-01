-- Schema inicial do LexRAG no Supabase (PostgreSQL + pgvector)
-- Execute este script no SQL Editor do projeto Supabase ou via Supabase CLI.

create extension if not exists vector;

create table if not exists public.artigos_lei (
    id bigserial primary key,
    chunk_id text not null unique,
    diploma text not null,
    numero_lei text not null,
    artigo text not null,
    areas text[] not null default '{}',
    hierarquia text not null default '',
    texto_oficial text not null,
    conteudo_embedding text not null,
    vigente boolean not null default true,
    status_ingestao text,
    motivo_atualizacao text,
    embedding vector(768),
    fts tsvector generated always as (
        to_tsvector(
            'portuguese',
            coalesce(diploma, '') || ' ' ||
            coalesce(numero_lei, '') || ' ' ||
            coalesce(artigo, '') || ' ' ||
            coalesce(hierarquia, '') || ' ' ||
            coalesce(texto_oficial, '')
        )
    ) stored,
    atualizado_em timestamptz not null default now()
);

-- Índices de consulta
create index if not exists idx_artigos_lei_numero_lei
    on public.artigos_lei (numero_lei);

create index if not exists idx_artigos_lei_diploma
    on public.artigos_lei (diploma);

create index if not exists idx_artigos_lei_areas
    on public.artigos_lei using gin (areas);

create index if not exists idx_artigos_lei_fts
    on public.artigos_lei using gin (fts);

create index if not exists idx_artigos_lei_embedding_hnsw
    on public.artigos_lei using hnsw (embedding vector_cosine_ops);

-- Atualiza atualizado_em automaticamente em updates
create or replace function public.set_atualizado_em()
returns trigger
language plpgsql
as $$
begin
    new.atualizado_em = now();
    return new;
end;
$$;

drop trigger if exists trg_artigos_lei_atualizado_em on public.artigos_lei;
create trigger trg_artigos_lei_atualizado_em
    before update on public.artigos_lei
    for each row
    execute function public.set_atualizado_em();

-- Busca lexical (fallback quando embeddings não estão disponíveis)
create or replace function public.buscar_artigos_lexical(
    query_text text,
    filtro_areas text[] default null,
    match_count integer default 8
)
returns table (
    chunk_id text,
    diploma text,
    numero_lei text,
    artigo text,
    areas text[],
    hierarquia text,
    texto_oficial text,
    score_rrf double precision
)
language sql
stable
as $$
    with consulta as (
        select websearch_to_tsquery('portuguese', coalesce(query_text, '')) as q
    )
    select
        a.chunk_id,
        a.diploma,
        a.numero_lei,
        a.artigo,
        a.areas,
        a.hierarquia,
        a.texto_oficial,
        ts_rank_cd(a.fts, c.q)::double precision as score_rrf
    from public.artigos_lei a
    cross join consulta c
    where a.vigente = true
      and (filtro_areas is null or a.areas && filtro_areas)
      and a.fts @@ c.q
    order by score_rrf desc
    limit greatest(match_count, 1);
$$;

-- Busca híbrida (vetorial + lexical combinadas via Reciprocal Rank Fusion)
create or replace function public.buscar_artigos_hibrido(
    query_text text,
    query_embedding vector(768),
    filtro_areas text[] default null,
    match_count integer default 8
)
returns table (
    chunk_id text,
    diploma text,
    numero_lei text,
    artigo text,
    areas text[],
    hierarquia text,
    texto_oficial text,
    score_rrf double precision
)
language sql
stable
as $$
    with consulta as (
        select websearch_to_tsquery('portuguese', coalesce(query_text, '')) as q
    ),
    vetorial as (
        select
            a.chunk_id,
            row_number() over (order by a.embedding <=> query_embedding) as rank_ix
        from public.artigos_lei a
        where a.vigente = true
          and a.embedding is not null
          and (filtro_areas is null or a.areas && filtro_areas)
        order by a.embedding <=> query_embedding
        limit greatest(match_count * 4, 20)
    ),
    lexical as (
        select
            a.chunk_id,
            row_number() over (order by ts_rank_cd(a.fts, c.q) desc) as rank_ix
        from public.artigos_lei a
        cross join consulta c
        where a.vigente = true
          and (filtro_areas is null or a.areas && filtro_areas)
          and a.fts @@ c.q
        order by ts_rank_cd(a.fts, c.q) desc
        limit greatest(match_count * 4, 20)
    ),
    rrf as (
        select
            coalesce(v.chunk_id, l.chunk_id) as chunk_id,
            (coalesce(1.0 / (60.0 + v.rank_ix), 0.0) +
             coalesce(1.0 / (60.0 + l.rank_ix), 0.0))::double precision as score_rrf
        from vetorial v
        full outer join lexical l on v.chunk_id = l.chunk_id
    )
    select
        a.chunk_id,
        a.diploma,
        a.numero_lei,
        a.artigo,
        a.areas,
        a.hierarquia,
        a.texto_oficial,
        r.score_rrf
    from rrf r
    join public.artigos_lei a on a.chunk_id = r.chunk_id
    order by r.score_rrf desc
    limit greatest(match_count, 1);
$$;

-- Resumo agregado do acervo (evita paginação/truncamento no cliente)
create or replace function public.obter_resumo_acervo()
returns table (
    diploma text,
    numero_lei text,
    areas text[],
    artigos_indexados bigint,
    atualizado_em timestamptz
)
language sql
stable
as $$
    select
        a.diploma,
        a.numero_lei,
        a.areas,
        count(*)::bigint as artigos_indexados,
        max(a.atualizado_em) as atualizado_em
    from public.artigos_lei a
    where a.vigente = true
    group by a.diploma, a.numero_lei, a.areas
    order by artigos_indexados desc, a.diploma asc;
$$;
