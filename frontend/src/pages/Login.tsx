import { useState } from "react";
import { Icon } from "../components/Icons";
import { Button } from "../components/ui";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";

export default function Login() {
  const { apply } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!username.trim() || !password) {
      setError("Enter your username and password.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const response = await api.login(username.trim(), password);
      apply(response);
      if (!response.user) {
        setError("This account could not be signed in.");
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Sign in failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-[var(--bg)] px-4 py-10 text-[var(--text)]">
      <div className="w-full max-w-[380px]">
        <div className="mb-6 flex flex-col items-center text-center">
          <span className="flex h-11 w-11 items-center justify-center rounded-lg border border-[var(--primary-border)] bg-[var(--primary-soft)] text-[var(--primary)]">
            <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" aria-hidden>
              <path d="M4 18 9 8l4 5 3-3 4 8" />
              <path d="M4 21h16" opacity="0.45" />
              <circle cx="18.5" cy="5" r="1.6" fill="currentColor" stroke="none" />
            </svg>
          </span>
          <h1 className="mt-3 text-[1.35rem] font-semibold tracking-[-0.015em]">ADAPT-X</h1>
          <p className="mt-1 text-[11px] uppercase tracking-[0.14em] text-[var(--text-3)]">
            Nepal adaptation lab
          </p>
        </div>

        <form onSubmit={submit} className="panel !p-5">
          <h2 className="text-[15px] font-semibold">Sign in</h2>
          <p className="mt-1 text-[11px] leading-relaxed text-[var(--text-3)]">
            This deployment requires an account. Roles control who can create, edit or delete
            assessments.
          </p>

          <div className="mt-4 space-y-3">
            <div>
              <label className="field-label" htmlFor="login-username">
                Username
              </label>
              <input
                id="login-username"
                className="input"
                autoComplete="username"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                disabled={busy}
              />
            </div>
            <div>
              <label className="field-label" htmlFor="login-password">
                Password
              </label>
              <input
                id="login-password"
                className="input"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                disabled={busy}
              />
            </div>
          </div>

          {error ? (
            <p className="mt-3 rounded-md border border-[color-mix(in_srgb,var(--danger)_30%,transparent)] bg-[var(--danger-soft)] px-3 py-2 text-[11.5px] text-[var(--danger)]">
              {error}
            </p>
          ) : null}

          <Button
            type="submit"
            variant="primary"
            className="mt-4 w-full justify-center"
            loading={busy}
            icon={<Icon name="check" size={14} />}
          >
            {busy ? "Signing in" : "Sign in"}
          </Button>
        </form>

        <p className="mt-4 text-center text-[10px] leading-relaxed text-[var(--text-3)]">
          Sessions use signed HttpOnly cookies. Accounts are provisioned by the deployment
          administrator through environment variables.
        </p>
      </div>
    </div>
  );
}
