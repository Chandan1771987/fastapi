import { useState, type FormEvent } from "react";

interface Props {
  onSubmit: (token: string) => void;
  errorMessage: string | null;
}

// Trivial bearer-token entry form. The token goes into sessionStorage in the
// parent component so we deliberately do not persist it here.
export function LoginPrompt({ onSubmit, errorMessage }: Props): JSX.Element {
  const [value, setValue] = useState("");

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    const trimmed = value.trim();
    if (!trimmed) return;
    onSubmit(trimmed);
  }

  return (
    <div className="login-wrap">
      <form onSubmit={handleSubmit} className="login-card">
        <h1>FastAPI Jobs Admin</h1>
        <p>Enter your admin bearer token to continue.</p>
        <input
          type="password"
          aria-label="Admin token"
          autoFocus
          value={value}
          onChange={(e) => setValue(e.target.value)}
          placeholder="paste token here"
        />
        <button type="submit">Sign in</button>
        {errorMessage ? (
          <div className="login-error" role="alert">
            {errorMessage}
          </div>
        ) : null}
      </form>
    </div>
  );
}
