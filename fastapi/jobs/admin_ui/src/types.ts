// Mirror of the Pydantic models in fastapi/jobs/models.py. The shapes are
// duplicated rather than generated so the admin UI has no build-time
// dependency on the Python project.

export type JobStatus =
  | "queued"
  | "running"
  | "succeeded"
  | "failed"
  | "cancelled";

export interface Job {
  id: number;
  name: string;
  status: JobStatus;
  payload: Record<string, unknown>;
  result: Record<string, unknown> | null;
  error: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface JobList {
  items: Job[];
  total: number;
  limit: number;
  offset: number;
}

export interface Health {
  worker_running: boolean;
  queued_count: number;
  migrations_applied: number;
}

export interface JobsFilters {
  status: JobStatus | "";
  name: string;
  limit: number;
  offset: number;
}
