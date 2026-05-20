import type { Job, JobStatus, JobsFilters } from "./types";

interface Props {
  jobs: Job[];
  total: number;
  filters: JobsFilters;
  onFilterChange: (next: Partial<JobsFilters>) => void;
  onRetry: (id: number) => void;
  onCancel: (id: number) => void;
}

const STATUSES: readonly JobStatus[] = [
  "queued",
  "running",
  "succeeded",
  "failed",
  "cancelled",
];

const STATUS_COLORS: Record<JobStatus, string> = {
  queued: "#fbbf24",
  running: "#38bdf8",
  succeeded: "#4ade80",
  failed: "#f87171",
  cancelled: "#94a3b8",
};

export function JobsTable({
  jobs,
  total,
  filters,
  onFilterChange,
  onRetry,
  onCancel,
}: Props): JSX.Element {
  const pageStart = filters.offset + 1;
  const pageEnd = Math.min(filters.offset + filters.limit, total);

  return (
    <section style={sectionStyle}>
      <div style={toolbarStyle}>
        <label style={controlLabelStyle}>
          Status
          <select
            value={filters.status}
            onChange={(event) =>
              onFilterChange({ status: event.target.value as JobStatus | "" })
            }
            style={selectStyle}
          >
            <option value="">All</option>
            {STATUSES.map((status) => (
              <option key={status} value={status}>
                {status}
              </option>
            ))}
          </select>
        </label>
        <label style={controlLabelStyle}>
          Name
          <input
            type="text"
            placeholder="e.g. send_welcome_email"
            value={filters.name}
            onChange={(event) => onFilterChange({ name: event.target.value })}
            style={inputStyle}
          />
        </label>
        <div style={paginationStyle}>
          <button
            type="button"
            style={pageButtonStyle}
            disabled={filters.offset === 0}
            onClick={() =>
              onFilterChange({
                offset: Math.max(0, filters.offset - filters.limit),
              })
            }
          >
            ← Prev
          </button>
          <span style={pageInfoStyle}>
            {total === 0 ? "0 of 0" : `${pageStart}–${pageEnd} of ${total}`}
          </span>
          <button
            type="button"
            style={pageButtonStyle}
            disabled={filters.offset + filters.limit >= total}
            onClick={() =>
              onFilterChange({ offset: filters.offset + filters.limit })
            }
          >
            Next →
          </button>
        </div>
      </div>

      <div style={tableScrollStyle}>
        <table style={tableStyle}>
          <thead>
            <tr>
              <th style={thStyle}>ID</th>
              <th style={thStyle}>Name</th>
              <th style={thStyle}>Status</th>
              <th style={thStyle}>Created</th>
              <th style={thStyle}>Finished</th>
              <th style={thStyle}>Error / Result</th>
              <th style={thStyle}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {jobs.length === 0 && (
              <tr>
                <td colSpan={7} style={emptyStyle}>
                  No jobs match the current filters.
                </td>
              </tr>
            )}
            {jobs.map((job) => (
              <tr key={job.id} style={trStyle}>
                <td style={tdStyle}>{job.id}</td>
                <td style={tdMonoStyle}>{job.name}</td>
                <td style={tdStyle}>
                  <span
                    style={{
                      ...badgeStyle,
                      background: STATUS_COLORS[job.status],
                      color: "#0f172a",
                    }}
                  >
                    {job.status}
                  </span>
                </td>
                <td style={tdMonoStyle}>{formatTime(job.created_at)}</td>
                <td style={tdMonoStyle}>{formatTime(job.finished_at)}</td>
                <td style={tdSmallStyle}>
                  {/* React escapes all interpolated text by default — the raw
                      job.error / job.result strings are safe to render here. */}
                  {job.error ?? (job.result ? JSON.stringify(job.result) : "—")}
                </td>
                <td style={tdStyle}>
                  {job.status === "failed" && (
                    <button
                      type="button"
                      style={actionButtonStyle}
                      onClick={() => onRetry(job.id)}
                    >
                      Retry
                    </button>
                  )}
                  {job.status === "queued" && (
                    <button
                      type="button"
                      style={{ ...actionButtonStyle, background: "#fca5a5" }}
                      onClick={() => onCancel(job.id)}
                    >
                      Cancel
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function formatTime(value: string | null): string {
  if (!value) {
    return "—";
  }
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

const sectionStyle: React.CSSProperties = {
  background: "#1e293b",
  borderRadius: "12px",
  padding: "16px",
  marginTop: "24px",
};

const toolbarStyle: React.CSSProperties = {
  display: "flex",
  gap: "16px",
  alignItems: "flex-end",
  flexWrap: "wrap",
  marginBottom: "12px",
};

const controlLabelStyle: React.CSSProperties = {
  display: "flex",
  flexDirection: "column",
  gap: "4px",
  fontSize: "12px",
  color: "#94a3b8",
  textTransform: "uppercase",
  letterSpacing: "0.04em",
};

const selectStyle: React.CSSProperties = {
  padding: "6px 8px",
  borderRadius: "6px",
  border: "1px solid #334155",
  background: "#0f172a",
  color: "#e2e8f0",
  fontSize: "13px",
};

const inputStyle: React.CSSProperties = {
  ...selectStyle,
  minWidth: "200px",
};

const paginationStyle: React.CSSProperties = {
  marginLeft: "auto",
  display: "flex",
  gap: "8px",
  alignItems: "center",
};

const pageButtonStyle: React.CSSProperties = {
  background: "#334155",
  color: "#e2e8f0",
  border: "none",
  borderRadius: "6px",
  padding: "6px 10px",
  cursor: "pointer",
  fontSize: "13px",
};

const pageInfoStyle: React.CSSProperties = {
  fontSize: "13px",
  color: "#94a3b8",
};

const tableScrollStyle: React.CSSProperties = {
  overflowX: "auto",
};

const tableStyle: React.CSSProperties = {
  width: "100%",
  borderCollapse: "collapse",
  fontSize: "13px",
};

const thStyle: React.CSSProperties = {
  textAlign: "left",
  padding: "10px 8px",
  borderBottom: "1px solid #334155",
  color: "#94a3b8",
  fontWeight: 600,
  textTransform: "uppercase",
  letterSpacing: "0.04em",
  fontSize: "11px",
};

const trStyle: React.CSSProperties = {
  borderBottom: "1px solid #1e293b",
};

const tdStyle: React.CSSProperties = {
  padding: "10px 8px",
  verticalAlign: "top",
};

const tdMonoStyle: React.CSSProperties = {
  ...tdStyle,
  fontFamily: "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace",
  fontSize: "12px",
};

const tdSmallStyle: React.CSSProperties = {
  ...tdMonoStyle,
  maxWidth: "320px",
  whiteSpace: "pre-wrap",
  wordBreak: "break-word",
};

const badgeStyle: React.CSSProperties = {
  padding: "2px 8px",
  borderRadius: "999px",
  fontSize: "11px",
  fontWeight: 600,
  textTransform: "uppercase",
  letterSpacing: "0.04em",
};

const actionButtonStyle: React.CSSProperties = {
  background: "#38bdf8",
  color: "#0f172a",
  border: "none",
  borderRadius: "6px",
  padding: "4px 10px",
  cursor: "pointer",
  fontSize: "12px",
  fontWeight: 600,
};

const emptyStyle: React.CSSProperties = {
  padding: "24px",
  textAlign: "center",
  color: "#64748b",
};
