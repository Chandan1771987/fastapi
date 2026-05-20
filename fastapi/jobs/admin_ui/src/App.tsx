import { Dashboard } from "./Dashboard";
import { LoginPrompt } from "./LoginPrompt";
import { useJobsApi } from "./useJobsApi";

export function App(): JSX.Element {
  const api = useJobsApi();

  if (!api.token) {
    return (
      <LoginPrompt onSubmit={api.setToken} errorMessage={api.errorMessage} />
    );
  }

  return (
    <Dashboard
      health={api.health}
      jobs={api.jobs?.items ?? []}
      total={api.jobs?.total ?? 0}
      filters={api.filters}
      loading={api.loading}
      errorMessage={api.errorMessage}
      onFilterChange={api.setFilters}
      onRetry={api.retry}
      onCancel={api.cancel}
      onRefresh={api.refresh}
      onLogout={api.logout}
    />
  );
}
