import { useState, type FormEvent } from "react";

interface Props {
  onSubmit: (token: string) => void;
  errorMessage: string | null;
}

export function LoginPrompt({ onSubmit, errorMessage }: Props): JSX.Element {
  const [value, setValue] = useState("");
  const [validation, setValidation] = useState<string | null>(null);

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    const trimmed = value.trim();
    if (!trimmed) {
      setValidation("Please paste your admin token.");
      return;
    }
    setValidation(null);
    onSubmit(trimmed);
  }

  return (
    <div style={loginShellStyle}>
      <form onSubmit={handleSubmit} style={loginCardStyle}>
        <h1 style={titleStyle}>FastAPI Jobs · Admin</h1>
        <p style={subtitleStyle}>
          Enter the admin token from{" "}
          <code style={codeStyle}>FASTAPI_JOBS_ADMIN_TOKEN</code> to continue.
          The token is held in <code style={codeStyle}>sessionStorage</code> and
          cleared when this tab closes.
        </p>
        <label style={labelStyle} htmlFor="admin-token">
          Admin token
        </label>
        <input
          id="admin-token"
          type="password"
          autoComplete="off"
          autoFocus
          value={value}
          onChange={(event) => setValue(event.target.value)}
          style={inputStyle}
        />
        {validation && <div style={errorStyle}>{validation}</div>}
        {errorMessage && <div style={errorStyle}>{errorMessage}</div>}
        <button type="submit" style={buttonStyle}>
          Sign in
        </button>
      </form>
    </div>
  );
}

const loginShellStyle: React.CSSProperties = {
  minHeight: "100vh",
  display: "flex",
  alignItems: "center",
  justifyContent: "center",
  background: "#0f172a",
  color: "#e2e8f0",
  fontFamily:
    "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
};

const loginCardStyle: React.CSSProperties = {
  background: "#1e293b",
  padding: "32px",
  borderRadius: "12px",
  width: "min(420px, 90vw)",
  boxShadow: "0 12px 40px rgba(0,0,0,0.4)",
};

const titleStyle: React.CSSProperties = {
  margin: "0 0 8px 0",
  fontSize: "20px",
  fontWeight: 600,
};

const subtitleStyle: React.CSSProperties = {
  margin: "0 0 20px 0",
  fontSize: "13px",
  color: "#94a3b8",
  lineHeight: 1.5,
};

const labelStyle: React.CSSProperties = {
  display: "block",
  fontSize: "12px",
  fontWeight: 600,
  letterSpacing: "0.04em",
  textTransform: "uppercase",
  color: "#94a3b8",
  marginBottom: "6px",
};

const inputStyle: React.CSSProperties = {
  width: "100%",
  padding: "10px 12px",
  borderRadius: "6px",
  border: "1px solid #334155",
  background: "#0f172a",
  color: "#e2e8f0",
  fontSize: "14px",
  fontFamily:
    "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace",
  boxSizing: "border-box",
};

const buttonStyle: React.CSSProperties = {
  marginTop: "16px",
  padding: "10px 16px",
  background: "#38bdf8",
  color: "#0f172a",
  border: "none",
  borderRadius: "6px",
  fontWeight: 600,
  cursor: "pointer",
  width: "100%",
};

const errorStyle: React.CSSProperties = {
  marginTop: "12px",
  color: "#fca5a5",
  fontSize: "13px",
};

const codeStyle: React.CSSProperties = {
  fontFamily:
    "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace",
  background: "#0f172a",
  padding: "1px 4px",
  borderRadius: "3px",
};
