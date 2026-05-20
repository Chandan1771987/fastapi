import type { Job, JobStatus } from "./types";

interface Props {
  jobs: Job[];
  onRetry: (id: number) => void;
  onCancel: (id: number) => void;
}

const STATUS_COLOR: Record<JobStatus, string> = {
  queued: "#0aa",
  running: "#06c",
  succeeded: "#0a0",
  failed: "#c00",
  cancelled: "#888",
};

function StatusBadge({ status }: { status: JobStatus }): JSX.Element {
  return (
    <span
      className="status-badge"
      style={{ background: STATUS_COLOR[status] }}
    >
      {status}
    </span>
  );
}

// JobsTable renders backend-provided strings (job name, error). React's
// default text rendering escapes them — never replace this with
// dangerouslySetInnerHTML, that would re-introduce XSS via job names.
export function JobsTable({ jobs, onRetry, onCancel }: Props): JSX.Element {
  if (jobs.length === 0) {
    return <p className="empty">No jobs match the current filter.</p>;
  }
  return (
    <table className="jobs-table">
      <thead>
        <tr>
          <th>ID</th>
          <th>Name</th>
          <th>Status</th>
          <th>Created</th>
          <th>Finished</th>
          <th>Error</th>
          <th>Actions</th>
        </tr>
      </thead>
      <tbody>
        {jobs.map((job) => (
          <tr key={job.id}>
            <td>{job.id}</td>
            <td>{job.name}</td>
            <td>
              <StatusBadge status={job.status} />
            </td>
            <td>{job.created_at}</td>
            <td>{job.finished_at ?? "-"}</td>
            <td className="error-cell">{job.error ?? ""}</td>
            <td>
              {job.status === "failed" ? (
                <button onClick={() => onRetry(job.id)}>Retry</button>
              ) : null}
              {job.status === "queued" ? (
                <button onClick={() => onCancel(job.id)}>Cancel</button>
              ) : null}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
