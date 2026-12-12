import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { api } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { SystemStatus } from "../lib/types";
import { Icon, type IconName } from "./Icons";
import { Button } from "./ui";

const navigation: { to: string; label: string; icon: IconName; end?: boolean }[] = [
  { to: "/dashboard", label: "Dashboard", icon: "dashboard", end: true },
  { to: "/assessments", label: "Assessments", icon: "folder" },
  { to: "/graph", label: "Causal graph", icon: "graph" },
  { to: "/scenario-lab", label: "Scenario lab", icon: "flask" },
  { to: "/validation", label: "Validation", icon: "check" },
  { to: "/evidence", label: "Evidence", icon: "book" },
  { to: "/reports", label: "Reports", icon: "report" },
  { to: "/methods", label: "Methods", icon: "methods" },
];

function readTheme(): boolean {
  try {
    return localStorage.getItem("adaptx-theme") === "dark";
  } catch {
    return false;
  }
}

function BrandMark({ size = 30 }: { size?: number }) {
  return (
    <span
      className="flex shrink-0 items-center justify-center rounded-md border border-[var(--primary-border)] bg-[var(--primary-soft)] text-[var(--primary)]"
      style={{ width: size, height: size }}
      aria-hidden
    >
      <svg width={size * 0.62} height={size * 0.62} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round">
        <path d="M4 18 9 8l4 5 3-3 4 8" />
        <path d="M4 21h16" opacity="0.45" />
        <circle cx="18.5" cy="5" r="1.6" fill="currentColor" stroke="none" />
      </svg>
    </span>
  );
}

export default function Layout() {
  const [status, setStatus] = useState<SystemStatus | null>(null);
  const [dark, setDark] = useState<boolean>(readTheme);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const location = useLocation();
  const auth = useAuth();

  useEffect(() => {
    api
      .systemStatus()
      .then(setStatus)
      .catch(() => setStatus(null));
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    try {
      localStorage.setItem("adaptx-theme", dark ? "dark" : "light");
    } catch {
      /* storage unavailable */
    }
  }, [dark]);

  useEffect(() => {
    setDrawerOpen(false);
    window.scrollTo({ top: 0 });
  }, [location.pathname]);

  const provider = status?.llm_mode === "provider";

  const brand = (
    <NavLink to="/dashboard" className="flex items-center gap-2.5" aria-label="ADAPT-X dashboard">
      <BrandMark />
      <span>
        <span className="block text-[15px] font-bold tracking-[-0.01em]">ADAPT-X</span>
        <span className="block text-[9.5px] font-medium uppercase tracking-[0.14em] text-[var(--text-3)]">
          Nepal adaptation lab
        </span>
      </span>
    </NavLink>
  );

  const navList = (
    <nav className="flex flex-col gap-0.5" aria-label="Primary">
      {navigation.map((item) => (
        <NavLink
          key={item.to}
          to={item.to}
          end={item.end}
          className={({ isActive }) =>
            `flex items-center gap-2.5 rounded-md border px-2.5 py-2 text-[13px] font-medium transition ${
              isActive
                ? "border-[var(--primary-border)] bg-[var(--primary-soft)] text-[var(--primary)]"
                : "border-transparent text-[var(--text-2)] hover:bg-[var(--surface-2)] hover:text-[var(--text)]"
            }`
          }
        >
          <Icon name={item.icon} size={15} />
          {item.label}
        </NavLink>
      ))}
    </nav>
  );

  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      <div className="mx-auto flex min-h-screen w-full max-w-[1500px]">
        <aside className="sticky top-0 hidden h-screen w-[234px] shrink-0 flex-col border-r border-[var(--border)] bg-[var(--surface)] px-4 py-5 lg:flex">
          {brand}
          <div className="mt-7 flex-1">{navList}</div>

          <div className="space-y-3">
            {auth.enabled && auth.user ? (
              <div className="rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2.5">
                <p className="truncate text-[11.5px] font-semibold text-[var(--text)]">
                  {auth.user.display_name}
                </p>
                <p className="mt-0.5 text-[10px] uppercase tracking-[0.08em] text-[var(--text-3)]">
                  {auth.user.role} role
                </p>
                <button
                  type="button"
                  onClick={() => void auth.logout()}
                  className="mt-1.5 text-[10.5px] font-medium text-[var(--primary)] hover:underline"
                >
                  Sign out
                </button>
              </div>
            ) : null}
            <div className="rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2.5">
              <div className="flex items-center gap-1.5">
                <span
                  className={`h-1.5 w-1.5 rounded-full ${provider ? "animate-pulse" : ""}`}
                  style={{ background: provider ? "var(--positive)" : "var(--warning)" }}
                />
                <span className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[var(--text-2)]">
                  {provider ? "AI provider online" : "Local mode"}
                </span>
              </div>
              <p className="mt-1 text-[10.5px] leading-relaxed text-[var(--text-3)]">
                {provider
                  ? `${status?.llm_model ?? "Configured model"} assists intake only.`
                  : "Deterministic extraction. No external model needed."}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setDark((value) => !value)}
              className="flex w-full items-center justify-between rounded-md px-2 py-1.5 text-[12px] text-[var(--text-2)] hover:bg-[var(--surface-2)]"
              aria-label="Toggle dark mode"
            >
              <span className="flex items-center gap-2">
                <Icon name={dark ? "moon" : "sun"} size={14} />
                {dark ? "Dark" : "Light"} appearance
              </span>
              <span className="relative h-4 w-7 rounded-full bg-[var(--surface-3)]">
                <span
                  className="absolute top-0.5 h-3 w-3 rounded-full bg-[var(--primary)] transition-all"
                  style={{ left: dark ? "14px" : "2px" }}
                />
              </span>
            </button>
            <p className="px-2 text-[9.5px] leading-relaxed text-[var(--text-3)]">
              Demo workspace · evidence-linked hypotheses, not verified predictions.
            </p>
          </div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-30 flex h-[54px] items-center justify-between gap-3 border-b border-[var(--border)] bg-[color-mix(in_srgb,var(--bg)_92%,transparent)] px-4 backdrop-blur sm:px-6">
            <div className="flex items-center gap-2 lg:hidden">
              <button
                type="button"
                className="btn btn-ghost btn-sm !px-2"
                onClick={() => setDrawerOpen(true)}
                aria-label="Open navigation"
              >
                <Icon name="menu" size={18} />
              </button>
              {brand}
            </div>

            <div className="hidden items-center gap-2 text-xs text-[var(--text-3)] lg:flex">
              <Icon name="pin" size={13} />
              <span>Nepal climate adaptation workspace</span>
              {status?.demo_data_enabled ? (
                <span className="badge badge-amber !text-[9.5px]">Demo data</span>
              ) : null}
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setDark((value) => !value)}
                className="btn btn-ghost btn-sm !px-2 lg:hidden"
                aria-label="Toggle dark mode"
              >
                <Icon name={dark ? "moon" : "sun"} size={16} />
              </button>
              <NavLink
                to="/assessments/new"
                className="btn btn-primary btn-sm"
                aria-label="New assessment"
              >
                <Icon name="plus" size={14} />
                <span className="hidden sm:inline">New assessment</span>
                <span className="sm:hidden">New</span>
              </NavLink>
            </div>
          </header>

          <main className="flex-1 px-4 py-6 sm:px-6 sm:py-8">
            <div className="mx-auto w-full max-w-[1200px]">
              <Outlet />
            </div>
          </main>

          <footer className="border-t border-[var(--border)] px-4 py-4 sm:px-6">
            <div className="mx-auto flex w-full max-w-[1200px] flex-col gap-1 text-[10.5px] leading-relaxed text-[var(--text-3)] sm:flex-row sm:items-center sm:justify-between">
              <span>
                ADAPT-X · decision support for adaptation screening. Outputs are candidate hypotheses.
              </span>
              <span className="num shrink-0">Scores are ranking indices, not probabilities</span>
            </div>
          </footer>
        </div>
      </div>

      {drawerOpen ? (
        <div className="fixed inset-0 z-50 lg:hidden" role="presentation">
          <div
            className="absolute inset-0 bg-black/45"
            onClick={() => setDrawerOpen(false)}
            role="presentation"
          />
          <div className="absolute inset-y-0 left-0 flex w-[270px] flex-col border-r border-[var(--border)] bg-[var(--surface)] p-4">
            <div className="flex items-center justify-between">
              {brand}
              <button
                type="button"
                className="btn btn-ghost btn-sm !px-2"
                onClick={() => setDrawerOpen(false)}
                aria-label="Close navigation"
              >
                <Icon name="close" size={18} />
              </button>
            </div>
            <div className="mt-6 flex-1">{navList}</div>
            <Button
              variant="secondary"
              onClick={() => setDark((value) => !value)}
              icon={<Icon name={dark ? "moon" : "sun"} size={14} />}
            >
              {dark ? "Dark" : "Light"} appearance
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
