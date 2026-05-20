import { useCallback, useState } from "react";
import { Dashboard } from "./Dashboard";
import { LoginPrompt } from "./LoginPrompt";
import {
  clearStoredToken,
  getStoredToken,
  setStoredToken,
} from "./useJobsApi";

export function App(): JSX.Element {
  const [token, setToken] = useState<string | null>(() => getStoredToken());
  const [loginError, setLoginError] = useState<string | null>(null);

  const handleLogin = useCallback((value: string): void => {
    setStoredToken(value);
    setLoginError(null);
    setToken(value);
  }, []);

  // Wiped on 401 from any admin call — the dashboard hook calls this when it
  // sees a 401, which transitions us back to the LoginPrompt with a hint.
  const handleUnauthorized = useCallback((): void => {
    clearStoredToken();
    setToken(null);
    setLoginError("Token rejected. Please re-enter your admin token.");
  }, []);

  const handleLogout = useCallback((): void => {
    clearStoredToken();
    setToken(null);
    setLoginError(null);
  }, []);

  if (!token) {
    return <LoginPrompt onSubmit={handleLogin} errorMessage={loginError} />;
  }
  return (
    <Dashboard
      token={token}
      onUnauthorized={handleUnauthorized}
      onLogout={handleLogout}
    />
  );
}
