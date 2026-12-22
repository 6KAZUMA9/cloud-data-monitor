-- Target PostgreSQL schema. The local laboratory demo stores results in CSV.
CREATE TABLE users (
 id BIGSERIAL PRIMARY KEY, username VARCHAR(50) UNIQUE NOT NULL, email VARCHAR(100) UNIQUE NOT NULL,
 password_hash VARCHAR(255) NOT NULL, role VARCHAR(20) NOT NULL CHECK (role IN ('ADMIN','USER'))
);
CREATE TABLE cloud_services (
 id BIGSERIAL PRIMARY KEY, name VARCHAR(100) UNIQUE NOT NULL, api_url TEXT NOT NULL,
 credential_ref VARCHAR(255), is_active BOOLEAN NOT NULL DEFAULT TRUE
);
CREATE TABLE monitored_files (
 id BIGSERIAL PRIMARY KEY, service_id BIGINT NOT NULL REFERENCES cloud_services(id),
 name VARCHAR(255) NOT NULL, remote_path TEXT NOT NULL,
 expected_sha256 CHAR(64) NOT NULL CHECK (expected_sha256 ~ '^[0-9a-f]{64}$'),
 check_interval_sec INTEGER NOT NULL CHECK (check_interval_sec>0),
 timeout_sec INTEGER NOT NULL CHECK (timeout_sec>0 AND timeout_sec<check_interval_sec),
 is_active BOOLEAN NOT NULL DEFAULT TRUE, UNIQUE(service_id,remote_path)
);
CREATE TABLE check_results (
 id BIGSERIAL PRIMARY KEY, file_id BIGINT NOT NULL REFERENCES monitored_files(id),
 checked_at TIMESTAMPTZ NOT NULL, status VARCHAR(30) NOT NULL CHECK (status IN
 ('OK','TIMEOUT','ACCESS_DENIED','NOT_FOUND','INTEGRITY_ERROR','ERROR')),
 http_status INTEGER CHECK (http_status BETWEEN 100 AND 599), duration_ms BIGINT NOT NULL CHECK (duration_ms>=0),
 downloaded_bytes BIGINT NOT NULL CHECK (downloaded_bytes>=0), error_message TEXT,
 UNIQUE(file_id,checked_at)
);
CREATE INDEX idx_check_results_file_at ON check_results(file_id, checked_at DESC);
CREATE TABLE notifications (
 id BIGSERIAL PRIMARY KEY, user_id BIGINT NOT NULL REFERENCES users(id),
 check_id BIGINT NOT NULL REFERENCES check_results(id), message TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), is_read BOOLEAN NOT NULL DEFAULT FALSE,
 UNIQUE(user_id,check_id)
);
