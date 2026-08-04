-- PostgreSQL schema for KRS metadata storage
-- Database is created automatically by Docker Compose (POSTGRES_DB).

CREATE TABLE IF NOT EXISTS documents (
    document_id   VARCHAR(20) PRIMARY KEY,
    document_name VARCHAR(255) NOT NULL,
    tier          VARCHAR(50) NOT NULL,
    source        VARCHAR(255),
    source_supports_change_notification BOOLEAN DEFAULT FALSE,
    source_stale_since TIMESTAMP NULL,
    last_reingested_at TIMESTAMP NULL,
    created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS document_versions (
    version_id     VARCHAR(20) PRIMARY KEY,
    document_id    VARCHAR(20) NOT NULL,
    version_number INT NOT NULL,
    checksum       VARCHAR(64) NOT NULL,
    is_current     BOOLEAN DEFAULT TRUE,
    created_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_document_versions_document
        FOREIGN KEY (document_id) REFERENCES documents(document_id)
);

CREATE INDEX IF NOT EXISTS idx_documents_name ON documents(document_name);
CREATE INDEX IF NOT EXISTS idx_document_versions_document_id ON document_versions(document_id);
CREATE INDEX IF NOT EXISTS idx_document_versions_current ON document_versions(document_id, is_current);

CREATE TABLE IF NOT EXISTS source_change_events (
    event_id         SERIAL PRIMARY KEY,
    document_id      VARCHAR(20) NOT NULL,
    source_reference VARCHAR(255),
    detection_mode   VARCHAR(20) NOT NULL DEFAULT 'active',
    detected_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    cleared_at       TIMESTAMP NULL,
    CONSTRAINT fk_source_change_events_document
        FOREIGN KEY (document_id) REFERENCES documents(document_id)
);

CREATE INDEX IF NOT EXISTS idx_source_change_events_document
    ON source_change_events(document_id);

CREATE INDEX IF NOT EXISTS idx_documents_source_stale_since
    ON documents(source_stale_since);

-- Pinecone index setup (create in Pinecone console or SDK):
--   Text/table index (BGE):
--     name: value of PINECONE_INDEX_NAME in .env
--     dimension: 384  (BAAI/bge-small-en-v1.5)
--     metric: cosine
--   Image index (OpenCLIP) — must be a separate index:
--     name: value of PINECONE_IMAGE_INDEX_NAME in .env
--     dimension: 512  (OpenCLIP ViT-B-32)
--     metric: cosine
-- Namespaces used at runtime (both indexes):
--   tier1_universal, tier2_enterprise, tier3_team
