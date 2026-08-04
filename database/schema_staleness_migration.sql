-- FDD §7.5 Staleness and Currency — additive migration
-- Run against an existing PostgreSQL database when upgrading from the base schema.

ALTER TABLE documents
    ADD COLUMN IF NOT EXISTS source_supports_change_notification BOOLEAN DEFAULT FALSE,
    ADD COLUMN IF NOT EXISTS source_stale_since TIMESTAMP NULL,
    ADD COLUMN IF NOT EXISTS last_reingested_at TIMESTAMP NULL;

CREATE TABLE IF NOT EXISTS source_change_events (
    event_id        SERIAL PRIMARY KEY,
    document_id     VARCHAR(20) NOT NULL,
    source_reference VARCHAR(255),
    detection_mode  VARCHAR(20) NOT NULL DEFAULT 'active',
    detected_at     TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    cleared_at      TIMESTAMP NULL,
    CONSTRAINT fk_source_change_events_document
        FOREIGN KEY (document_id) REFERENCES documents(document_id)
);

CREATE INDEX IF NOT EXISTS idx_source_change_events_document
    ON source_change_events(document_id);

CREATE INDEX IF NOT EXISTS idx_documents_source_stale_since
    ON documents(source_stale_since);
