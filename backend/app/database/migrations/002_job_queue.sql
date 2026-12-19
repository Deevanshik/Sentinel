
-- Migration 002: Background Job Queue

ALTER TABLE jobs
ADD COLUMN lease_token TEXT;

ALTER TABLE jobs
ADD COLUMN last_heartbeat_at TEXT;

ALTER TABLE jobs
ADD COLUMN progress INTEGER NOT NULL DEFAULT 0
CHECK (progress >= 0 AND progress <= 100);

ALTER TABLE jobs
ADD COLUMN progress_message TEXT;

ALTER TABLE jobs
ADD COLUMN completed_at TEXT;

-- Optimize finding jobs available for execution.
CREATE INDEX IF NOT EXISTS idx_jobs_claim
ON jobs(status, available_at, priority DESC, created_at);

-- Optimize finding jobs with expired leases.
CREATE INDEX IF NOT EXISTS idx_jobs_expired_lease
ON jobs(status, lease_expires_at);

INSERT INTO schema_migrations(version)
VALUES (2);
