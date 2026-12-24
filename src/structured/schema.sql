-- Non-destructive initial migration. The active pointer guards every read.
CREATE TABLE IF NOT EXISTS papers (
 paper_id text PRIMARY KEY, arxiv_id text UNIQUE, arxiv_version text, doi text,
 title text NOT NULL, abstract text NOT NULL DEFAULT '', authors jsonb NOT NULL DEFAULT '[]',
 year int, categories text[] NOT NULL DEFAULT '{}', primary_topic text,
 source_path text NOT NULL, source_url text, source_hash text NOT NULL,
 active_revision text, status text NOT NULL DEFAULT 'DISCOVERED',
 graph_status text NOT NULL DEFAULT 'NOT_STARTED', graph_version text,
 updated_at timestamptz NOT NULL DEFAULT now(),
 search_tsv tsvector GENERATED ALWAYS AS (
   setweight(to_tsvector('simple',title),'A') ||
   setweight(to_tsvector('simple',abstract),'B') ||
   to_tsvector('simple',authors::text || ' ' || coalesce(arxiv_id,'') || ' ' || coalesce(doi,''))
 ) STORED,
 CHECK(status != 'READY' OR active_revision IS NOT NULL)
);
CREATE TABLE IF NOT EXISTS sections (
 section_id uuid PRIMARY KEY, paper_id text NOT NULL REFERENCES papers,
 revision text NOT NULL, parent_section_id uuid, heading text NOT NULL,
 heading_path text NOT NULL, section_type text NOT NULL, section_order int NOT NULL,
 content text NOT NULL, page_start int, page_end int,
 search_tsv tsvector GENERATED ALWAYS AS (
   setweight(to_tsvector('simple',heading_path),'A') || to_tsvector('simple',content)
 ) STORED,
 UNIQUE(paper_id, revision, section_order), UNIQUE(section_id,paper_id,revision),
 FOREIGN KEY (parent_section_id,paper_id,revision) REFERENCES sections(section_id,paper_id,revision)
);
CREATE TABLE IF NOT EXISTS chunks (
 chunk_id uuid PRIMARY KEY, section_id uuid NOT NULL REFERENCES sections,
 chunk_order int NOT NULL, content text NOT NULL CHECK(content <> ''), content_type text NOT NULL,
 token_count int NOT NULL CHECK(token_count > 0), page_start int, page_end int,
 source_locator jsonb, content_hash text NOT NULL,
 search_tsv tsvector GENERATED ALWAYS AS (to_tsvector('simple',content)) STORED,
 UNIQUE(section_id,chunk_order)
);
CREATE TABLE IF NOT EXISTS citations (
 citation_id uuid PRIMARY KEY, source_paper_id text NOT NULL REFERENCES papers,
 revision text NOT NULL, source_section_id uuid, reference_text text NOT NULL,
 target_arxiv_id text, target_doi text, target_paper_id text REFERENCES papers,
 resolution_status text NOT NULL, source_locator jsonb,
 FOREIGN KEY (source_section_id,source_paper_id,revision) REFERENCES sections(section_id,paper_id,revision)
);
CREATE TABLE IF NOT EXISTS ingest_jobs (
 job_id uuid PRIMARY KEY DEFAULT gen_random_uuid(), paper_id text NOT NULL REFERENCES papers,
 revision text NOT NULL, stage text NOT NULL, status text NOT NULL,
 attempts int NOT NULL DEFAULT 0, error_summary text,
 started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
 UNIQUE(paper_id,revision,stage)
);
CREATE INDEX IF NOT EXISTS ix_year ON papers(year);
CREATE INDEX IF NOT EXISTS ix_categories ON papers USING gin(categories);
CREATE INDEX IF NOT EXISTS ix_sections_type ON sections(paper_id,revision,section_type);
CREATE INDEX IF NOT EXISTS ix_references ON citations(target_paper_id);
CREATE INDEX IF NOT EXISTS ix_citations_source ON citations(source_paper_id,revision);
CREATE INDEX IF NOT EXISTS ix_paper_ft ON papers USING gin(search_tsv);
CREATE INDEX IF NOT EXISTS ix_section_ft ON sections USING gin(search_tsv);
CREATE INDEX IF NOT EXISTS ix_chunk_ft ON chunks USING gin(search_tsv);
