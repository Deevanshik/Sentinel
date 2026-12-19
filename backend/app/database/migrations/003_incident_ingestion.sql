
-- Migration 003: Incident ingestion and deduplication

ALTER TABLE incidents
ADD COLUMN event_count INTEGER NOT NULL DEFAULT 1
CHECK (event_count >= 0);

ALTER TABLE incidents
ADD COLUMN last_investigated_at TEXT;

ALTER TABLE events
ADD COLUMN source_event_id TEXT;

-- Prevent the same external event from being recorded twice.
CREATE UNIQUE INDEX IF NOT EXISTS idx_events_source_event
ON events(source, source_event_id)
WHERE source_event_id IS NOT NULL;

-- Only one pending/running investigation per incident.
CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_investigation
ON investigations(incident_id)
WHERE incident_id IS NOT NULL
AND status IN ('pending', 'running');

INSERT INTO schema_migrations(version)
VALUES (3);
