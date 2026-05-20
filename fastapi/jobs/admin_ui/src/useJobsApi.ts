import { useCallback, useEffect, useRef, useState } from "react";
import type { Health, Job, JobList, JobsFilters } from "./types";

const TOKEN_KEY = "fastapi-jobs-admin-token";

export function readToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function writeToken(token: string): void {
  sessionStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  sessionStorage.removeItem(TOKEN_KEY);
}

export class UnauthorizedError extends Error {
  constructor() {
    super("Unauthorized");
    this.name = "UnauthorizedError";
  }
}

async function request<T>(
  path: string,
  token: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      ...(init?.headers ?? {}),
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
    },
  });
  if (response.status === 401) {
    throw new UnauthorizedError();
  }
  if (!response.ok) {
    const body = await response.text();
    throw new Error(
      `${response.status} ${response.statusText}: ${body || "(no body)"}`,
    );
  }
  return (await response.json()) as T;
}

interface UseJobsApi {
  token: string | null;
  health: Health | null;
  jobs: JobList | null;
  filters: JobsFilters;
  loading: boolean;
  errorMessage: string | null;
  setFilters: (next: Partial<JobsFilters>) => void;
  setToken: (token: string) => void;
  logout: () => void;
  retry: (jobId: number) => Promise<void>;
  cancel: (jobId: number) => Promise<void>;
  refresh: () => Promise<void>;
}

const DEFAULT_FILTERS: JobsFilters = {
  status: "",
  name: "",
  limit: 25,
  offset: 0,
};

export function useJobsApi(pollIntervalMs = 5000): UseJobsApi {
  const [token, setTokenState] = useState<string | null>(() => readToken());
  const [health, setHealth] = useState<Health | null>(null);
  const [jobs, setJobs] = useState<JobList | null>(null);
  const [filters, setFiltersState] = useState<JobsFilters>(DEFAULT_FILTERS);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const filtersRef = useRef(filters);
  filtersRef.current = filters;

  const setToken = useCallback((next: string) => {
    writeToken(next);
    setTokenState(next);
    setErrorMessage(null);
  }, []);

  const logout = useCallback(() => {
    clearToken();
    setTokenState(null);
    setHealth(null);
    setJobs(null);
  }, []);

  const refresh = useCallback(async () => {
    if (!token) {
      return;
    }
    setLoading(true);
    setErrorMessage(null);
    try {
      const params = new URLSearchParams();
      const f = filtersRef.current;
      if (f.status) params.set("status", f.status);
      if (f.name) params.set("name", f.name);
      params.set("limit", String(f.limit));
      params.set("offset", String(f.offset));
      const [h, j] = await Promise.all([
        request<Health>("/admin/jobs/health", token),
        request<JobList>(`/admin/jobs?${params.toString()}`, token),
      ]);
      setHealth(h);
      setJobs(j);
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        clearToken();
        setTokenState(null);
        setErrorMessage("Session expired or token rejected. Please sign in again.");
      } else if (err instanceof Error) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage("Unknown error");
      }
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    if (!token) {
      return;
    }
    void refresh();
    const handle = window.setInterval(() => {
      void refresh();
    }, pollIntervalMs);
    return () => window.clearInterval(handle);
  }, [token, refresh, pollIntervalMs]);

  const setFilters = useCallback((next: Partial<JobsFilters>) => {
    setFiltersState((prev) => {
      const merged: JobsFilters = { ...prev, ...next };
      // Resetting offset when filter dimensions change keeps pagination sane.
      if (next.status !== undefined || next.name !== undefined) {
        merged.offset = 0;
      }
      return merged;
    });
  }, []);

  useEffect(() => {
    void refresh();
  }, [filters, refresh]);

  const retry = useCallback(
    async (jobId: number) => {
      if (!token) return;
      try {
        await request<Job>(`/admin/jobs/${jobId}/retry`, token, {
          method: "POST",
        });
        await refresh();
      } catch (err) {
        if (err instanceof UnauthorizedError) {
          clearToken();
          setTokenState(null);
        } else if (err instanceof Error) {
          setErrorMessage(err.message);
        }
      }
    },
    [token, refresh],
  );

  const cancel = useCallback(
    async (jobId: number) => {
      if (!token) return;
      try {
        await request<Job>(`/admin/jobs/${jobId}/cancel`, token, {
          method: "POST",
        });
        await refresh();
      } catch (err) {
        if (err instanceof UnauthorizedError) {
          clearToken();
          setTokenState(null);
        } else if (err instanceof Error) {
          setErrorMessage(err.message);
        }
      }
    },
    [token, refresh],
  );

  return {
    token,
    health,
    jobs,
    filters,
    loading,
    errorMessage,
    setFilters,
    setToken,
    logout,
    retry,
    cancel,
    refresh,
  };
}
