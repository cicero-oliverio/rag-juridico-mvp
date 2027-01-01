-- Guarda o tipo e a causa da última inserção/atualização de cada artigo.
alter table public.artigos_lei
    add column if not exists status_ingestao text,
    add column if not exists motivo_atualizacao text;
