import { useMemo } from "react";
import type { Health, Job, JobStatus, JobsFilters } from "./types";
import { JobsTable } from "./JobsTable";

interface Props {
  health: Health | null;
  jobs: Job[];
  total: number;
  filters: JobsFilters;
  loading: boolean;
  errorMessage: string | null;
  onFilterChange: (next: Partial<JobsFilters>) => void;
  onRetry: (id: number) => void;
  onCancel: (id: number) => void;
  onRefresh: () => void;
  onLogout: () => void;
}

const STATUSES: readonly JobStatus[] = [
  "queued",
  "running",
  "succeeded",
  "failed",
  "cancelled",
];

export function Dashboard(props: Props): JSX.Element {
  const {
    health,
    jobs,
    total,
    filters,
    loading,
    errorMessage,
    onFilterChange,
    onRetry,
    onCancel,
    onRefresh,
    onLogout,
  } = props;

  const statusCounts = useMemo(() => {
    const counts: Record<JobStatus, number> = {
      queued: 0,
      running: 0,
      succeeded: 0,
      failed: 0,
      cancelled: 0,
    };
    for (const job of jobs) {
      counts[job.status] += 1;
    }
    return counts;
  }, [jobs]);

  return (
    <div style={shellStyle}>
      <header style={headerStyle}>
        <div>
          <h1 style={pageTitleStyle}>FastAPI Jobs</h1>
          <p style={subtitleStyle}>
            Background worker monitor — polling every 5s.
          </p>
        </div>
        <div style={headerActionsStyle}>
          <button type="button" style={buttonStyle} onClick={onRefresh}>
            {loading ? "Refreshing…" : "Refresh now"}
          </button>
          <button
            type="button"
            style={{ ...buttonStyle, background: "#475569" }}
            onClick={onLogout}
          >
            Sign out
          </button>
        </div>
      </header>

      <div style={cardsRowStyle}>
        <WorkerCard health={health} />
        {STATUSES.map((status) => (
          <StatusCard
            key={status}
            status={status}
            count={statusCounts[status]}
          />
        ))}
      </div>

      {errorMessage && <div style={alertStyle}>{errorMessage}</div>}

      <JobsTable
        jobs={jobs}
        total={total}
        filters={filters}
        onFilterChange={onFilterChange}
        onRetry={onRetry}
        onCancel={onCancel}
      />
    </div>
  );
}

interface StatusCardProps {
  status: JobStatus;
  count: number;
}

const STATUS_COLORS: Record<JobStatus, string> = {
  queued: "#fbbf24",
  running: "#38bdf8",
  succeeded: "#4ade80",
  failed: "#f87171",
  cancelled: "#94a3b8",
};

function StatusCard({ status, count }: StatusCardProps): JSX.Element {
  return (
    <div style={cardStyle}>
      <div
        style={{
          ...dotStyle,
          background: STATUS_COLORS[status],
        }}
        aria-hidden
      />
      <div>
        <div style={cardLabelStyle}>{status}</div>
        <div style={cardValueStyle}>{count}</div>
      </div>
    </div>
  );
}

function WorkerCard({ health }: { health: Health | null }): JSX.Element {
  const running = health?.worker_running ?? false;
  return (
    <div style={cardStyle}>
      <div
        style={{
          ...dotStyle,
          background: running ? "#4ade80" : "#f87171",
          boxShadow: running ? "0 0 0 4px rgba(74,222,128,0.2)" : undefined,
        }}
        aria-hidden
      />
      <div>
        <div style={cardLabelStyle}>Worker</div>
        <div style={cardValueStyle}>{running ? "Online" : "Offline"}</div>
        <div style={cardMetaStyle}>
          queued: {health?.queued_count ?? "—"} · migrations:{" "}
          {health?.migrations_applied ?? "—"}
        </div>
      </div>
    </div>
  );
}

const shellStyle: React.CSSProperties = {
  minHeight: "100vh",
  background: "#0f172a",
  color: "#e2e8f0",
  padding: "32px",
  fontFamily:
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
};

const headerStyle: React.CSSProperties = {
  display: "flex",
  justifyContent: "space-between",
  alignItems: "flex-start",
  flexWrap: "wrap",
  gap: "12px",
};

const pageTitleStyle: React.CSSProperties = {
  margin: 0,
  fontSize: "22px",
  fontWeight: 700,
};

const subtitleStyle: React.CSSProperties = {
  margin: "4px 0 0 0",
  color: "#94a3b8",
  fontSize: "13px",
};

const headerActionsStyle: React.CSSProperties = {
  display: "flex",
  gap: "8px",
};

const buttonStyle: React.CSSProperties = {
  background: "#38bdf8",
  color: "#0f172a",
  border: "none",
  borderRadius: "6px",
  padding: "8px 14px",
  fontWeight: 600,
  cursor: "pointer",
};

const cardsRowStyle: React.CSSProperties = {
  display: "grid",
  gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))",
  gap: "12px",
  marginTop: "24px",
};

const cardStyle: React.CSSProperties = {
  background: "#1e293b",
  borderRadius: "12px",
  padding: "16px",
  display: "flex",
  alignItems: "center",
  gap: "12px",
};

const dotStyle: React.CSSProperties = {
  width: "12px",
  height: "12px",
  borderRadius: "50%",
  flexShrink: 0,
};

const cardLabelStyle: React.CSSProperties = {
  fontSize: "11px",
  textTransform: "uppercase",
  letterSpacing: "0.06em",
  color: "#94a3b8",
};

const cardValueStyle: React.CSSProperties = {
  fontSize: "22px",
  fontWeight: 700,
  marginTop: "2px",
};

const cardMetaStyle: React.CSSProperties = {
  fontSize: "11px",
  color: "#64748b",
  marginTop: "2px",
};

const alertStyle: React.CSSProperties = {
  background: "#7f1d1d",
  color: "#fee2e2",
  padding: "10px 14px",
  borderRadius: "8px",
  marginTop: "16px",
  fontSize: "13px",
};
