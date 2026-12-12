import { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { api } from "../lib/api";
import type { SystemStatus } from "../lib/types";

const navigation = [
  { to: "/dashboard", label: "Overview", end: true, hint: "Workspace" },
  { to: "/analyses", label: "Analyses", hint: "Pathway discovery" },
  { to: "/graph", label: "Evidence graph", hint: "Temporal-spatial" },
  { to: "/evidence", label: "Library", hint: "Sources & ingestion" },
  { to: "/assistant", label: "Evidence assistant", hint: "Grounded retrieval" },
  { to: "/methods", label: "Methods", hint: "Limits & integrity" },
];

function readStoredTheme(): boolean {
  try {
    return localStorage.getItem("paradox-theme") === "lab";
  } catch {
    return false;
  }
}

function ThemeToggle({
  labMode,
  onChange,
  className = "",
}: {
  labMode: boolean;
  onChange: (value: boolean) => void;
  className?: string;
}) {
  return (
    <div
      className={`inline-flex items-center gap-0.5 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-subtle)] p-0.5 ${className}`}
      role="group"
      aria-label="Display mode"
    >
      {(
        [
          [false, "Field"],
          [true, "Lab"],
        ] as const
      ).map(([value, label]) => {
        const active = labMode === value;
        return (
          <button
            key={label}
            type="button"
            onClick={() => onChange(value)}
            aria-pressed={active}
            aria-label={`${label} mode`}
            className={`flex items-center gap-1.5 rounded-full px-2.5 py-1 font-mono text-[10px] uppercase tracking-[0.12em] transition ${
              active
                ? "bg-[var(--bg-surface)] text-[var(--text-primary)] shadow-sm"
                : "text-[var(--text-muted)] hover:text-[var(--text-primary)]"
            }`}
          >
            <span
              className="h-1.5 w-1.5 rounded-full"
              style={{ backgroundColor: value ? "var(--tone-blue)" : "var(--tone-amber)" }}
            />
            <span className="hidden sm:inline">{label}</span>
          </button>
        );
      })}
    </div>
  );
}

function BrandMark({ small = false }: { small?: boolean }) {
  const size = small ? "h-7 w-7" : "h-9 w-9";
  return (
    <div
      className={`relative flex ${size} items-center justify-center rounded-lg border`}
      style={{
        borderColor: "color-mix(in srgb, var(--tone-moss) 32%, transparent)",
        backgroundColor: "color-mix(in srgb, var(--tone-moss) 10%, transparent)",
      }}
    >
      <svg
        className={small ? "h-4 w-4" : "h-5 w-5"}
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.7"
        style={{ color: "var(--tone-moss)" }}
        aria-hidden
      >
        <circle cx="6" cy="6" r="2" fill="currentColor" />
        <circle cx="18" cy="8" r="2" />
        <circle cx="15" cy="18" r="2" style={{ stroke: "var(--tone-amber)" }} />
        <path d="M8 6.6L16 7.6" />
        <path d="M17 10L15.6 16" strokeDasharray="2.5 2.5" style={{ stroke: "var(--tone-amber)" }} />
      </svg>
    </div>
  );
}

export default function Layout() {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [labMode, setLabMode] = useState<boolean>(readStoredTheme);

  useEffect(() => {
    api
      .systemStatus()
      .then(setStatus)
      .catch(() => setStatus(null));
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", labMode);
    try {
      localStorage.setItem("paradox-theme", labMode ? "lab" : "field");
    } catch {
      /* storage may be unavailable */
    }
  }, [labMode]);

  const providerAttached = status?.llm_mode === "provider";

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] text-[var(--text-primary)]">
      <div className="mx-auto flex min-h-screen w-full max-w-[1560px]">
        <aside className="hidden w-[264px] shrink-0 flex-col border-r border-[var(--border-hairline)] bg-[var(--bg-surface)] px-5 py-6 lg:flex">
          <NavLink to="/dashboard" className="group block">
            <div className="flex items-center gap-3">
              <BrandMark />
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-sm font-semibold tracking-[0.18em]">
                    PARADOX
                  </span>
                  <span className="rounded bg-moss/10 px-1.5 py-0.5 font-mono text-[10px] text-[var(--tone-moss)]">
                    v0.1
                  </span>
                </div>
                <div className="mt-0.5 font-mono text-[9px] uppercase tracking-[0.22em] text-[var(--text-muted)]">
                  consequence workbench
                </div>
              </div>
            </div>
          </NavLink>

          <nav className="mt-9 flex flex-col gap-1">
            {navigation.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `group flex items-center justify-between gap-2 rounded-lg border px-3 py-2.5 text-sm transition ${
                    isActive
                      ? "border-moss/25 bg-moss/10 text-[var(--tone-moss)]"
                      : "border-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-subtle)] hover:text-[var(--text-primary)]"
                  }`
                }
              >
                <span className="font-medium">{item.label}</span>
                <span className="font-mono text-[9px] uppercase tracking-[0.1em] text-[var(--text-muted)]">
                  {item.hint}
                </span>
              </NavLink>
            ))}
          </nav>

          <div className="mt-auto space-y-3 pt-8">
            <div className="panel-flat p-3">
              <div className="eyebrow mb-1.5">Research mode</div>
              <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
                Hypotheses only. No pathway is a measured discovery or a probability.
              </p>
            </div>
            <div className="flex items-center justify-between gap-2 px-1">
              <span className="font-mono text-[9px] uppercase tracking-[0.16em] text-[var(--text-muted)]">
                Display
              </span>
              <ThemeToggle labMode={labMode} onChange={setLabMode} />
            </div>
            <div className="px-1 font-mono text-[9px] uppercase tracking-[0.18em] text-[var(--text-muted)]">
              Nepal demo workspace · v0.1
            </div>
          </div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header
            className="sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-[var(--border-hairline)] px-4 py-3 backdrop-blur-md sm:px-5 lg:px-10"
            style={{ backgroundColor: "color-mix(in srgb, var(--bg-canvas) 86%, transparent)" }}
          >
            <div className="flex min-w-0 items-center gap-3">
              <NavLink to="/dashboard" className="flex items-center gap-2 lg:hidden">
                <BrandMark small />
                <span className="font-mono text-sm font-semibold tracking-[0.16em]">PARADOX</span>
              </NavLink>
              <div className="hidden items-center gap-4 lg:flex">
                <NavLink
                  to="/"
                  className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-[0.14em] text-[var(--text-muted)] transition hover:text-[var(--text-primary)]"
                >
                  ← Public site
                </NavLink>
                <span className="h-3.5 w-px bg-[var(--border-hairline)]" />
                <span className="text-xs text-[var(--text-secondary)]">
                  Climate evidence workbench
                </span>
              </div>
            </div>

            <div className="flex items-center gap-2 sm:gap-3">
              <ThemeToggle labMode={labMode} onChange={setLabMode} className="lg:hidden" />
              <NavLink
                to="/assistant"
                className="hidden items-center gap-2 rounded-full border border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-1 font-mono text-[10px] uppercase tracking-[0.1em] text-[var(--text-secondary)] transition hover:border-[var(--border-strong)] sm:flex"
                title={status?.llm_model ?? undefined}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    providerAttached ? "animate-pulse-soft" : ""
                  }`}
                  style={{
                    backgroundColor: providerAttached
                      ? "var(--tone-green)"
                      : "var(--tone-amber)",
                  }}
                />
                <span className="max-w-[180px] truncate">
                  {status
                    ? providerAttached
                      ? `provider · ${status.llm_model ?? "configured"}`
                      : "deterministic local"
                    : "checking mode"}
                </span>
              </NavLink>
              <NavLink to="/analyses/new" className="btn-primary !px-3 !py-1.5 text-xs">
                New analysis
              </NavLink>
            </div>
          </header>

          <nav className="flex gap-1 overflow-x-auto border-b border-[var(--border-hairline)] bg-[var(--bg-surface)] px-3 py-2 lg:hidden">
            {navigation.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `whitespace-nowrap rounded-full border px-3 py-1.5 text-xs transition ${
                    isActive
                      ? "border-moss/25 bg-moss/10 font-medium text-[var(--tone-moss)]"
                      : "border-transparent text-[var(--text-secondary)]"
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>

          <main className="flex-1 px-4 py-6 sm:px-5 lg:px-10 lg:py-9">
            <div className="mx-auto w-full max-w-[1280px]">
              <Outlet />
            </div>
          </main>

          <footer className="border-t border-[var(--border-hairline)] px-4 py-4 sm:px-5 lg:px-10">
            <div className="mx-auto flex w-full max-w-[1280px] flex-col gap-1.5 font-mono text-[10px] leading-relaxed text-[var(--text-muted)] sm:flex-row sm:items-center sm:justify-between">
              <span>
                PARADOX · evidence-linked hypotheses for expert review. Demo graph relationships are
                curated, not expert-validated; inferred edges are labelled.
              </span>
              <span className="shrink-0 uppercase tracking-[0.16em]">
                Score = rank index, not probability
              </span>
            </div>
          </footer>
        </div>
      </div>
    </div>
  );
}
