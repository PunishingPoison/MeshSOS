-- MeshSOS per-peer SQLite database schema
-- Each peer maintains its own independent SQLite database file.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS peers (
    peer_id TEXT PRIMARY KEY,
    ip_address TEXT NOT NULL,
    tcp_port INTEGER NOT NULL,
    udp_port INTEGER NOT NULL,
    last_seen TEXT,
    status TEXT NOT NULL DEFAULT 'UNKNOWN',
    certificate_identity TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    message_id TEXT PRIMARY KEY,
    sender_id TEXT NOT NULL,
    destination_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL,
    expires_at TEXT,
    priority TEXT NOT NULL DEFAULT 'NORMAL',
    checksum TEXT NOT NULL,
    hop_count INTEGER NOT NULL DEFAULT 0,
    max_hops INTEGER NOT NULL DEFAULT 5,
    status TEXT NOT NULL,
    last_error TEXT
);

CREATE TABLE IF NOT EXISTS pending_messages (
    message_id TEXT PRIMARY KEY,
    destination_id TEXT NOT NULL,
    next_hop TEXT,
    retry_count INTEGER NOT NULL DEFAULT 0,
    next_retry_at TEXT NOT NULL,
    stored_at TEXT NOT NULL,
    FOREIGN KEY (message_id) REFERENCES messages (message_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS processed_messages (
    message_id TEXT PRIMARY KEY,
    processed_at TEXT NOT NULL,
    processing_result TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS delivery_events (
    event_id TEXT PRIMARY KEY,
    message_id TEXT,
    peer_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    event_timestamp TEXT NOT NULL,
    details TEXT
);

CREATE INDEX IF NOT EXISTS idx_peers_status ON peers (status);
CREATE INDEX IF NOT EXISTS idx_messages_status ON messages (status);
CREATE INDEX IF NOT EXISTS idx_messages_destination ON messages (destination_id);
CREATE INDEX IF NOT EXISTS idx_pending_next_retry ON pending_messages (next_retry_at);
CREATE INDEX IF NOT EXISTS idx_events_message_id ON delivery_events (message_id);
CREATE INDEX IF NOT EXISTS idx_events_timestamp ON delivery_events (event_timestamp);
