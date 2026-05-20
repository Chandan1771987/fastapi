-- Speed up the worker's poll for the next queued job and the admin list
-- filter by status.
CREATE INDEX IF NOT EXISTS ix_jobs_status_created_at
    ON jobs (status, created_at);

CREATE INDEX IF NOT EXISTS ix_jobs_name
    ON jobs (name);
