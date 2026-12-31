-- Inclui o número do diploma no índice textual para permitir consultas por número de lei.
drop index if exists public.idx_artigos_lei_fts;

alter table public.artigos_lei
    drop column if exists fts;

alter table public.artigos_lei
    add column fts tsvector generated always as (
        to_tsvector(
            'portuguese',
            coalesce(diploma, '') || ' ' ||
            coalesce(numero_lei, '') || ' ' ||
            coalesce(artigo, '') || ' ' ||
            coalesce(hierarquia, '') || ' ' ||
            coalesce(texto_oficial, '')
        )
    ) stored;

create index idx_artigos_lei_fts
    on public.artigos_lei using gin (fts);
