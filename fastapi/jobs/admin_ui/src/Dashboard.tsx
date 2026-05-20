import { useMemo, useState } from "react";
import { JobsTable } from "./JobsTable";
import {
  cancelJob,
  retryJob,
  useJobsDashboard,
  type ListParams,
} from "./useJobsApi";
import type { Job, JobStatus } from "./types";

interface Props {
  token: string;
  onUnauthorized: () => void;
  onLogout: () => void;
}

const STATUS_OPTIONS: ReadonlyArray<JobStatus | ""> = [
  "",
  "queued",
  "running",
  "succeeded",
  "failed",
  "cancelled",
];

const PAGE_SIZE = 25;

export function Dashboard({
  token,
  onUnauthorized,
  onLogout,
}: Props): JSX.Element {
  const [statusFilter, setStatusFilter] = useState<JobStatus | "">("");
  const [nameFilter, setNameFilter] = useState("");
  const [offset, setOffset] = useState(0);

  const params: ListParams = useMemo(
    () => ({
      status: statusFilter,
      name: nameFilter,
      limit: PAGE_SIZE,
      offset,
    }),
    [statusFilter, nameFilter, offset],
  );

  const { state, refresh } = useJobsDashboard(token, params, onUnauthorized);
  const jobs: Job[] = state.jobs?.items ?? [];
  const total = state.jobs?.total ?? 0;

  const counts = useMemo(() => {
    const acc: Record<JobStatus, number> = {
      queued: 0,
      running: 0,
      succeeded: 0,
      failed: 0,
      cancelled: 0,
    };
    for (const j of jobs) acc[j.status] += 1;
    return acc;
  }, [jobs]);

  async function handleRetry(id: number): Promise<void> {
    try {
      await retryJob(token, id);
      await refresh();
    } catch {
      // Error surfaces via the polling effect.
    }
  }

  async function handleCancel(id: number): Promise<void> {
    try {
      await cancelJob(token, id);
      await refresh();
    } catch {
      // Same — surfaced via polling.
    }
  }

  return (
    <div className="dashboard">
      <header className="dashboard-header">
        <h1>Jobs</h1>
        <div className="dashboard-meta">
          <span
            className="worker-dot"
            style={{
              background: state.health?.worker_running ? "#0a0" : "#c00",
            }}
            aria-label={
              state.health?.worker_running
                ? "worker running"
                : "worker stopped"
            }
          />
          <span>
            worker {state.health?.worker_running ? "online" : "offline"}
          </span>
          <button onClick={onLogout} className="logout-btn">
            Log out
          </button>
        </div>
      </header>

      <section className="status-cards">
        <div className="card">
          Queued <strong>{counts.queued}</strong>
        </div>
        <div className="card">
          Running <strong>{counts.running}</strong>
        </div>
        <div className="card">
          Succeeded <strong>{counts.succeeded}</strong>
        </div>
        <div className="card">
          Failed <strong>{counts.failed}</strong>
        </div>
        <div className="card">
          Total <strong>{total}</strong>
        </div>
      </section>

      <section className="filters">
        <label>
          Status:&nbsp;
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as JobStatus | "");
              setOffset(0);
            }}
          >
            {STATUS_OPTIONS.map((s) => (
              <option key={s || "any"} value={s}>
                {s || "any"}
              </option>
            ))}
          </select>
        </label>
        <label>
          Name:&nbsp;
          <input
            type="text"
            value={nameFilter}
            onChange={(e) => {
              setNameFilter(e.target.value);
              setOffset(0);
            }}
            placeholder="task name"
          />
        </label>
        <button onClick={() => void refresh()}>Refresh now</button>
      </section>

      {state.error ? (
        <div className="error-banner" role="alert">
          {state.error}
        </div>
      ) : null}

      <JobsTable jobs={jobs} onRetry={handleRetry} onCancel={handleCancel} />

      <nav className="pagination">
        <button
          disabled={offset === 0}
          onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
        >
          Previous
        </button>
        <span>
          {offset + 1} – {Math.min(offset + PAGE_SIZE, total)} of {total}
        </span>
        <button
          disabled={offset + PAGE_SIZE >= total}
          onClick={() => setOffset(offset + PAGE_SIZE)}
        >
          Next
        </button>
      </nav>
    </div>
  );
}
