import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { titleCase } from "../lib/format";
import type { AnalysisDraft } from "../lib/types";
import { Tag } from "../components/Badges";
import { ErrorBanner, PageHeader, Panel } from "../components/Panels";

const INTERVENTIONS = [
  "afforestation_reforestation",
  "hydropower",
  "flood_protection",
  "agricultural_adaptation",
  "urban_cooling",
  "wetland_restoration",
  "solar_energy",
];

const EXAMPLE =
  "Restore 1,200 hectares of degraded community forest in the Middle Hills of Nepal with mixed native broadleaf species to sequester carbon, improve dry-season water availability, and reduce landslide risk. Community forest user groups would manage the plantation under a 25-year plan.";

export default function NewAnalysis() {
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [location, setLocation] = useState("");
  const [horizon, setHorizon] = useState(20);
  const [draft, setDraft] = useState<AnalysisDraft | null>(null);
  const [busy, setBusy] = useState(false);
  const [runNow, setRunNow] = useState(true);
  const [error, setError] = useState<string | null>(null);

  async function handleExtract() {
    setBusy(true);
    setError(null);
    try {
      const result = await api.extractAnalysis({
        intervention_text: text,
        location: location || null,
        time_horizon_years: horizon,
      });
      setDraft(result);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function handleSave() {
    if (!draft) return;
    setBusy(true);
    setError(null);
    try {
      const analysis = await api.createAnalysis({ ...draft, intervention_text: text });
      if (runNow) await api.runAnalysis(analysis.id);
      navigate(`/analyses/${analysis.id}`);
    } catch (err) {
      setError((err as Error).message);
      setBusy(false);
    }
  }

  function updateDraft(patch: Partial<AnalysisDraft>) {
    setDraft((current) => (current ? { ...current, ...patch } : current));
  }

  return (
    <div>
      <PageHeader
        eyebrow="New analysis"
        title="Describe an intervention, inspect the extraction."
        description="The first pass is deterministic and local: keyword rules map your description to a supported intervention category, ecosystems, variables and assumptions. Nothing is run until you review the draft."
      />

      <ErrorBanner message={error} />

      {!draft ? (
        <div className="grid gap-5 xl:grid-cols-3">
          <Panel className="xl:col-span-2" title="Intervention description" subtitle="At least 20 characters; be concrete about place, scale and intent">
            <div className="space-y-4 p-5">
              <div>
                <label className="label" htmlFor="description">
                  Description
                </label>
                <textarea
                  id="description"
                  value={text}
                  onChange={(event) => setText(event.target.value)}
                  rows={9}
                  className="input resize-y leading-relaxed"
                  placeholder={EXAMPLE}
                />
                <button
                  type="button"
                  className="mt-2 text-[11px] text-moss-400 hover:text-moss-400/80"
                  onClick={() => setText(EXAMPLE)}
                >
                  Use the Nepal forest-restoration example
                </button>
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="label" htmlFor="location">
                    Location (optional)
                  </label>
                  <input
                    id="location"
                    value={location}
                    onChange={(event) => setLocation(event.target.value)}
                    className="input"
                    placeholder="e.g. Kavre District, Nepal"
                  />
                </div>
                <div>
                  <label className="label" htmlFor="horizon">
                    Time horizon: {horizon} years
                  </label>
                  <input
                    id="horizon"
                    type="range"
                    min={1}
                    max={100}
                    value={horizon}
                    onChange={(event) => setHorizon(Number(event.target.value))}
                    className="mt-2 w-full accent-[#5fa887]"
                  />
                </div>
              </div>
              <div className="flex items-center justify-between border-t border-ink-800 pt-4">
                <p className="max-w-md text-[11px] leading-relaxed text-slate-500">
                  This step does not fabricate local measurements. Unsupported categories produce an
                  unclassified draft you can still save.
                </p>
                <button
                  type="button"
                  className="btn-primary"
                  disabled={busy || text.trim().length < 20}
                  onClick={handleExtract}
                >
                  {busy ? "Extracting…" : "Extract draft"}
                </button>
              </div>
            </div>
          </Panel>

          <div className="space-y-4">
            <Panel title="Supported categories">
              <div className="flex flex-wrap gap-1.5 p-4">
                {INTERVENTIONS.map((item) => (
                  <Tag key={item}>{titleCase(item)}</Tag>
                ))}
              </div>
            </Panel>
            <Panel title="What extraction does not do">
              <ul className="space-y-2 p-4 text-[11px] leading-relaxed text-slate-500">
                <li>· It does not claim the intervention will work.</li>
                <li>· It does not invent local measurements or citations.</li>
                <li>· It does not treat other-region evidence as transferable proof.</li>
                <li>· It does not rank your intervention above others before analysis.</li>
              </ul>
            </Panel>
          </div>
        </div>
      ) : (
        <div className="grid gap-5 xl:grid-cols-3">
          <Panel
            className="xl:col-span-2"
            title="Review the extracted draft"
            subtitle={`Mode: ${draft.extraction_mode} · confidence ${(draft.confidence * 100).toFixed(0)}%`}
            actions={
              <button type="button" className="text-xs text-slate-400 hover:text-slate-200" onClick={() => setDraft(null)}>
                ← Edit description
              </button>
            }
          >
            <div className="space-y-4 p-5">
              <div>
                <label className="label" htmlFor="title">
                  Title
                </label>
                <input
                  id="title"
                  value={draft.title}
                  onChange={(event) => updateDraft({ title: event.target.value })}
                  className="input"
                />
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className="label">Intervention type</label>
                  <select
                    value={draft.intervention_type}
                    onChange={(event) => updateDraft({ intervention_type: event.target.value })}
                    className="input"
                  >
                    {INTERVENTIONS.map((item) => (
                      <option key={item} value={item}>
                        {titleCase(item)}
                      </option>
                    ))}
                    <option value="unclassified">Unclassified</option>
                  </select>
                </div>
                <div>
                  <label className="label">Location</label>
                  <input
                    value={draft.location}
                    onChange={(event) => updateDraft({ location: event.target.value })}
                    className="input"
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <DraftList
                  title="Intended benefits"
                  items={draft.intended_benefits}
                />
                <DraftList title="Ecosystems" items={draft.ecosystems} />
                <DraftList
                  title="Environmental variables"
                  items={draft.environmental_variables}
                  empty="No category-specific variables yet."
                />
                <DraftList
                  title="Affected populations"
                  items={draft.affected_populations}
                  empty="Not inferred."
                />
              </div>

              <DraftList title="Assumptions carried into the analysis" items={draft.assumptions} numbered />

              {draft.notes.length > 0 && (
                <div className="rounded-lg border border-signal-amber/30 bg-signal-amber/5 p-3">
                  {draft.notes.map((note) => (
                    <p key={note} className="text-[11px] leading-relaxed text-signal-amber">
                      {note}
                    </p>
                  ))}
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-ink-800 pt-4">
                <label className="flex items-center gap-2 text-xs text-slate-400">
                  <input
                    type="checkbox"
                    checked={runNow}
                    onChange={(event) => setRunNow(event.target.checked)}
                    className="accent-[#5fa887]"
                  />
                  Run pathway discovery immediately after saving
                </label>
                <button type="button" className="btn-ember" disabled={busy} onClick={handleSave}>
                  {busy ? "Saving…" : runNow ? "Save & run discovery" : "Save draft"}
                </button>
              </div>
            </div>
          </Panel>

          <div className="space-y-4">
            <Panel title="Draft readiness">
              <div className="space-y-3 p-4">
                <ReadinessRow
                  ok={draft.intervention_type !== "unclassified"}
                  label="Intervention category matched"
                />
                <ReadinessRow ok={Boolean(draft.matched_intervention_node_id)} label="Graph entry node resolved" />
                <ReadinessRow ok={draft.time_horizon_years >= 1} label={`${draft.time_horizon_years}-year horizon set`} />
                <ReadinessRow ok={draft.environmental_variables.length > 0} label="Variables identified" />
                <ReadinessRow ok={draft.confidence >= 0.55} label="Extraction confidence at least 55%" />
              </div>
            </Panel>
            <Panel title="Interpretation">
              <p className="p-4 text-[11px] leading-relaxed text-slate-500">
                Saving creates an inspectable hypothesis record. Discovery traverses only documented and
                explicitly inferred causal links, then exposes why each pathway was ranked and classified.
              </p>
            </Panel>
          </div>
        </div>
      )}
    </div>
  );
}

function DraftList({
  title,
  items,
  empty = "None extracted.",
  numbered = false,
}: {
  title: string;
  items: string[];
  empty?: string;
  numbered?: boolean;
}) {
  return (
    <div>
      <div className="eyebrow mb-1.5">{title}</div>
      {items.length === 0 ? (
        <p className="text-[11px] text-slate-600">{empty}</p>
      ) : (
        <ul className="space-y-1">
          {items.map((item, index) => (
            <li key={`${item}-${index}`} className="text-[11px] leading-relaxed text-slate-400">
              {numbered ? `${index + 1}. ` : "· "}
              {item}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function ReadinessRow({ ok, label }: { ok: boolean; label: string }) {
  return (
    <div className="flex items-start gap-2 text-[11px]">
      <span className={ok ? "text-signal-green" : "text-slate-600"}>{ok ? "●" : "○"}</span>
      <span className={ok ? "text-slate-300" : "text-slate-500"}>{label}</span>
    </div>
  );
}
