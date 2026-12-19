
-- ==========================================
-- SENTINEL DATABASE SCHEMA
-- Version: 1
-- ==========================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ==========================================
-- 1. CONNECTIONS
-- ==========================================

CREATE TABLE IF NOT EXISTS connections (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    connection_type TEXT NOT NULL
        CHECK (connection_type IN ('docker', 'prometheus')),
    endpoint TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'unknown',
    config_json TEXT NOT NULL DEFAULT '{}',
    last_checked_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ==========================================
-- 2. RESOURCES
-- ==========================================

CREATE TABLE IF NOT EXISTS resources (
    id TEXT PRIMARY KEY,
    connection_id TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    external_id TEXT NOT NULL,
    name TEXT,
    status TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    discovered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (connection_id)
        REFERENCES connections(id)
        ON DELETE CASCADE,

    UNIQUE(connection_id, external_id)
);

-- ==========================================
-- 3. TELEMETRY CATALOG
-- ==========================================

CREATE TABLE IF NOT EXISTS telemetry_catalog (
    id TEXT PRIMARY KEY,
    connection_id TEXT NOT NULL,
    resource_id TEXT,
    metric_name TEXT NOT NULL,
    metric_type TEXT,
    help_text TEXT,
    labels_json TEXT NOT NULL DEFAULT '[]',
    discovered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TEXT,

    FOREIGN KEY (connection_id)
        REFERENCES connections(id)
        ON DELETE CASCADE,

    FOREIGN KEY (resource_id)
        REFERENCES resources(id)
        ON DELETE SET NULL,

    UNIQUE(connection_id, metric_name)
);

-- ==========================================
-- 4. INCIDENTS
-- ==========================================

CREATE TABLE IF NOT EXISTS incidents (
    id TEXT PRIMARY KEY,
    resource_id TEXT,
    source TEXT NOT NULL,
    fingerprint TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT,
    severity TEXT NOT NULL DEFAULT 'warning',
    status TEXT NOT NULL DEFAULT 'open',
    first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    resolved_at TEXT,
    metadata_json TEXT NOT NULL DEFAULT '{}',

    FOREIGN KEY (resource_id)
        REFERENCES resources(id)
        ON DELETE SET NULL
);

-- ==========================================
-- 5. INVESTIGATIONS
-- ==========================================

CREATE TABLE IF NOT EXISTS investigations (
    id TEXT PRIMARY KEY,
    incident_id TEXT,
    resource_id TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    trigger_type TEXT NOT NULL DEFAULT 'manual',
    started_at TEXT,
    completed_at TEXT,
    report_json TEXT,
    checkpoint_json TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (incident_id)
        REFERENCES incidents(id)
        ON DELETE SET NULL,

    FOREIGN KEY (resource_id)
        REFERENCES resources(id)
        ON DELETE SET NULL
);

-- ==========================================
-- 6. JOBS
-- ==========================================

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    investigation_id TEXT,
    incident_id TEXT,
    job_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    priority INTEGER NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    available_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    claimed_by TEXT,
    lease_expires_at TEXT,
    idempotency_key TEXT UNIQUE,
    payload_json TEXT NOT NULL DEFAULT '{}',
    last_error TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (investigation_id)
        REFERENCES investigations(id)
        ON DELETE SET NULL,

    FOREIGN KEY (incident_id)
        REFERENCES incidents(id)
        ON DELETE SET NULL
);

-- ==========================================
-- 7. EVENTS
-- ==========================================

CREATE TABLE IF NOT EXISTS events (
    id TEXT PRIMARY KEY,
    incident_id TEXT,
    investigation_id TEXT,
    event_type TEXT NOT NULL,
    source TEXT NOT NULL,
    message TEXT,
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (incident_id)
        REFERENCES incidents(id)
        ON DELETE SET NULL,

    FOREIGN KEY (investigation_id)
        REFERENCES investigations(id)
        ON DELETE SET NULL
);

-- ==========================================
-- 8. SECURITY SCANS
-- ==========================================

CREATE TABLE IF NOT EXISTS security_scans (
    id TEXT PRIMARY KEY,
    connection_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    started_at TEXT,
    completed_at TEXT,
    total_findings INTEGER NOT NULL DEFAULT 0,
    summary_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (connection_id)
        REFERENCES connections(id)
        ON DELETE CASCADE
);

-- ==========================================
-- 9. SECURITY FINDINGS
-- ==========================================

CREATE TABLE IF NOT EXISTS security_findings (
    id TEXT PRIMARY KEY,
    scan_id TEXT NOT NULL,
    resource_id TEXT,
    rule_id TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    severity TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    evidence_json TEXT NOT NULL DEFAULT '{}',
    detected_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (scan_id)
        REFERENCES security_scans(id)
        ON DELETE CASCADE,

    FOREIGN KEY (resource_id)
        REFERENCES resources(id)
        ON DELETE SET NULL
);

-- ==========================================
-- 10. AUDIT LOGS
-- ==========================================

CREATE TABLE IF NOT EXISTS audit_logs (
    id TEXT PRIMARY KEY,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    resource_type TEXT,
    resource_id TEXT,
    outcome TEXT NOT NULL DEFAULT 'success',
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ==========================================
-- INDEXES
-- ==========================================

CREATE INDEX IF NOT EXISTS idx_resources_connection
ON resources(connection_id);

CREATE INDEX IF NOT EXISTS idx_incidents_status
ON incidents(status);

CREATE INDEX IF NOT EXISTS idx_incidents_resource
ON incidents(resource_id);

CREATE INDEX IF NOT EXISTS idx_investigations_incident
ON investigations(incident_id);

CREATE INDEX IF NOT EXISTS idx_jobs_status_available
ON jobs(status, available_at);

CREATE INDEX IF NOT EXISTS idx_jobs_lease
ON jobs(lease_expires_at);

CREATE INDEX IF NOT EXISTS idx_events_investigation
ON events(investigation_id, created_at);

CREATE INDEX IF NOT EXISTS idx_security_findings_scan
ON security_findings(scan_id);

CREATE INDEX IF NOT EXISTS idx_security_findings_resource
ON security_findings(resource_id);

CREATE INDEX IF NOT EXISTS idx_audit_logs_created
ON audit_logs(created_at);

-- Record initial schema version.
INSERT OR IGNORE INTO schema_migrations(version)
VALUES (1);
