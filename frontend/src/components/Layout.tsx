import { NavLink, Outlet } from "react-router-dom";

const navigation = [
  { to: "/", label: "Overview", end: true, hint: "Workspace" },
  { to: "/analyses", label: "Analyses", hint: "Pathway discovery" },
  { to: "/graph", label: "Evidence graph", hint: "Temporal-spatial" },
  { to: "/evidence", label: "Library", hint: "Sources & ingestion" },
  { to: "/assistant", label: "Evidence assistant", hint: "Grounded retrieval" },
  { to: "/methods", label: "Methods", hint: "Limits & integrity" },
];

export default function Layout() {
  return (
    <div className="min-h-screen">
      <div className="mx-auto flex min-h-screen w-full max-w-[1500px]">
        <aside className="hidden w-64 shrink-0 flex-col border-r border-ink-700/60 px-5 py-6 lg:flex">
          <NavLink to="/" className="group block">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-moss-600/50 bg-moss-600/10">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" aria-hidden>
                  <circle cx="12" cy="12" r="8.2" stroke="#7fb69a" strokeWidth="1.3" />
                  <circle cx="12" cy="12" r="3.2" stroke="#7fb69a" strokeWidth="1.3" />
                  <path d="M12 3.8v3M12 17.2v3M3.8 12h3M17.2 12h3" stroke="#5fa887" strokeWidth="1.2" strokeLinecap="round" />
                </svg>
              </div>
              <div>
                <div className="font-display text-lg tracking-wide text-slate-100">PARADOX</div>
                <div className="font-mono text-[9px] uppercase tracking-[0.24em] text-moss-400/80">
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
                  `group flex items-center justify-between rounded-lg px-3 py-2.5 text-sm transition ${
                    isActive
                      ? "bg-moss-600/10 text-moss-400"
                      : "text-slate-400 hover:bg-ink-850 hover:text-slate-200"
                  }`
                }
              >
                <span>{item.label}</span>
                <span className="font-mono text-[9px] uppercase tracking-wider text-slate-600 group-hover:text-slate-500">
                  {item.hint}
                </span>
              </NavLink>
            ))}
          </nav>

          <div className="mt-auto space-y-3 pt-8">
            <div className="panel-flat p-3">
              <div className="eyebrow mb-1.5">Research mode</div>
              <p className="text-xs leading-relaxed text-slate-400">
                Hypotheses only. No pathway is a measured discovery or a probability.
              </p>
            </div>
            <div className="px-1 font-mono text-[9px] uppercase tracking-[0.18em] text-slate-600">
              Nepal demo workspace · v0.1
            </div>
          </div>
        </aside>

        <div className="flex min-w-0 flex-1 flex-col">
          <header className="sticky top-0 z-20 flex items-center justify-between border-b border-ink-700/60 bg-ink-950/85 px-5 py-3 backdrop-blur lg:px-8">
            <div className="flex items-center gap-3 lg:hidden">
              <span className="font-display text-base tracking-wide">PARADOX</span>
            </div>
            <nav className="hidden items-center gap-5 lg:flex lg:opacity-0 lg:pointer-events-none">
              <span className="text-sm text-slate-400">Climate evidence workbench</span>
            </nav>
            <div className="flex items-center gap-3">
              <span className="hidden items-center gap-2 rounded-full border border-ink-600 bg-ink-900 px-3 py-1 font-mono text-[10px] uppercase tracking-wider text-slate-400 sm:flex">
                <span className="h-1.5 w-1.5 rounded-full bg-moss-400 animate-pulse-soft" />
                deterministic local mode
              </span>
              <NavLink to="/analyses/new" className="btn-primary !px-3 !py-1.5 text-xs">
                New analysis
              </NavLink>
            </div>
          </header>

          <nav className="flex gap-1 overflow-x-auto border-b border-ink-700/50 px-4 py-2 lg:hidden">
            {navigation.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) =>
                  `whitespace-nowrap rounded-md px-3 py-1.5 text-xs ${
                    isActive ? "bg-moss-600/15 text-moss-400" : "text-slate-400"
                  }`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>

          <main className="flex-1 px-5 py-6 lg:px-8 lg:py-8">
            <Outlet />
          </main>

          <footer className="border-t border-ink-700/50 px-5 py-4 lg:px-8">
            <p className="max-w-4xl text-[11px] leading-relaxed text-slate-600">
              PARADOX surfaces evidence-linked hypotheses for expert review. Bibliographic metadata is real;
              demo graph relationships are curated and not expert-validated. Inferred edges are labelled.
            </p>
          </footer>
        </div>
      </div>
    </div>
  );
}
