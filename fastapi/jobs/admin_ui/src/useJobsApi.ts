import { useCallback, useEffect, useRef, useState } from "react";
import type { Health, JobList, JobStatus } from "./types";

const TOKEN_KEY = "fastapi-jobs-admin-token";
const API_BASE = "/admin/jobs";

export function getStoredToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string): void {
  sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearStoredToken(): void {
  sessionStorage.removeItem(TOKEN_KEY);
}

export class UnauthorizedError extends Error {
  constructor() {
    super("Unauthorized");
    this.name = "UnauthorizedError";
  }
}

async function authFetch(
  token: string,
  path: string,
  init?: RequestInit,
): Promise<Response> {
  const headers = new Headers(init?.headers);
  headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (res.status === 401) {
    throw new UnauthorizedError();
  }
  return res;
}

export interface ListParams {
  status?: JobStatus | "";
  name?: string;
  limit: number;
  offset: number;
}

export async function fetchJobs(
  token: string,
  params: ListParams,
): Promise<JobList> {
  const search = new URLSearchParams();
  if (params.status) search.set("status", params.status);
  if (params.name) search.set("name", params.name);
  search.set("limit", String(params.limit));
  search.set("offset", String(params.offset));
  const res = await authFetch(token, `?${search.toString()}`);
  if (!res.ok) throw new Error(`list failed: ${res.status}`);
  return (await res.json()) as JobList;
}

export async function fetchHealth(token: string): Promise<Health> {
  const res = await authFetch(token, "/health");
  if (!res.ok) throw new Error(`health failed: ${res.status}`);
  return (await res.json()) as Health;
}

export async function retryJob(token: string, jobId: number): Promise<void> {
  const res = await authFetch(token, `/${jobId}/retry`, { method: "POST" });
  if (!res.ok) throw new Error(`retry failed: ${res.status}`);
}

export async function cancelJob(token: string, jobId: number): Promise<void> {
  const res = await authFetch(token, `/${jobId}/cancel`, { method: "POST" });
  if (!res.ok) throw new Error(`cancel failed: ${res.status}`);
}

export interface DashboardState {
  jobs: JobList | null;
  health: Health | null;
  error: string | null;
  loading: boolean;
}

// Polls /admin/jobs and /admin/jobs/health every 5 s. On 401, calls
// onUnauthorized so the parent can clear the token and re-prompt.
export function useJobsDashboard(
  token: string,
  params: ListParams,
  onUnauthorized: () => void,
): { state: DashboardState; refresh: () => void } {
  const [state, setState] = useState<DashboardState>({
    jobs: null,
    health: null,
    error: null,
    loading: true,
  });
  // Latest params/handlers in a ref so the interval callback never stales.
  const paramsRef = useRef(params);
  paramsRef.current = params;
  const onUnauthRef = useRef(onUnauthorized);
  onUnauthRef.current = onUnauthorized;

  const load = useCallback(async (): Promise<void> => {
    try {
      const [jobs, health] = await Promise.all([
        fetchJobs(token, paramsRef.current),
        fetchHealth(token),
      ]);
      setState({ jobs, health, error: null, loading: false });
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        onUnauthRef.current();
        return;
      }
      setState((prev) => ({
        ...prev,
        error: err instanceof Error ? err.message : String(err),
        loading: false,
      }));
    }
  }, [token]);

  useEffect(() => {
    void load();
    const handle = window.setInterval(() => {
      void load();
    }, 5000);
    return () => window.clearInterval(handle);
  }, [load]);

  return { state, refresh: load };
}
