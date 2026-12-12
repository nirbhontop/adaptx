import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "../components/Icons";
import NepalMap from "../components/NepalMap";
import {
  Badge,
  Button,
  ErrorState,
  InfoNote,
  PageHeader,
  Panel,
  SectionHeading,
} from "../components/ui";
import { useDocumentTitle } from "../lib/hooks";
import { api } from "../lib/api";
import {
  categoryForIntervention,
  categoryLabel,
  INTERVENTION_OPTIONS,
  interventionLabel,
  titleCase,
} from "../lib/format";
import type { AnalysisCreate, AnalysisDraft, ResearchRun } from "../lib/types";

interface FormState {
  description: string;
  title: string;
  location: string;
  interventionType: string;
  budget: string;
  duration: string;
  targetPopulation: string;
  horizon: string;
  benefits: string;
  populations: string;
  latitude: string;
  longitude: string;
}

const EMPTY_FORM: FormState = {
  description: "",
  title: "",
  location: "",
  interventionType: "afforestation_reforestation",
  budget: "",
  duration: "",
  targetPopulation: "",
  horizon: "20",
  benefits: "",
  populations: "",
  latitude: "",
  longitude: "",
};

type Errors = Partial<Record<keyof FormState, string>>;

function toNumber(value: string): number | null {
  if (!value.trim()) return null;
  const parsed = Number(value.replace(/,/g, ""));
  return Number.isFinite(parsed) ? parsed : null;
}

function splitList(value: string): string[] {
  return value
    .split(/[,;\n]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

function asNumber(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function formatDate(value: string | null | undefined): string {
  if (!value) return "not stated";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms));
}

export default function NewAssessment() {
  useDocumentTitle("New assessment");
  const navigate = useNavigate();
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [draft, setDraft] = useState<AnalysisDraft | null>(null);
  const [extracting, setExtracting] = useState(false);
  const [extractError, setExtractError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [errors, setErrors] = useState<Errors>({});
  const [runNow, setRunNow] = useState(true);
  const [research, setResearch] = useState<ResearchRun | null>(null);
  const [researchPhase, setResearchPhase] = useState<
    "idle" | "researching" | "review" | "applying"
  >("idle");
  const [researchError, setResearchError] = useState<string | null>(null);
  const [expandedSource, setExpandedSource] = useState<string | null>(null);
  const [categoryTouched, setCategoryTouched] = useState(false);
  const [classificationConfirmed, setClassificationConfirmed] = useState(true);

  const picked = useMemo(() => {
    const lat = toNumber(form.latitude);
    const lon = toNumber(form.longitude);
    if (lat === null || lon === null) return null;
    if (lat < -90 || lat > 90 || lon < -180 || lon > 180) return null;
    return { lat, lon };
  }, [form.latitude, form.longitude]);

  function update<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({ ...current, [key]: undefined }));
  }

  function applyDraft(extracted: AnalysisDraft) {
    setDraft(extracted);
    setCategoryTouched(false);
    setClassificationConfirmed(!extracted.classification_requires_review);
    setForm((current) => ({
      ...current,
      title: extracted.title || current.title,
      location: extracted.location || current.location,
      interventionType: extracted.intervention_type || current.interventionType,
      budget:
        extracted.estimated_budget_npr !== null
          ? String(Math.round(extracted.estimated_budget_npr))
          : current.budget,
      duration:
        extracted.implementation_duration_years !== null
          ? String(extracted.implementation_duration_years)
          : current.duration,
      targetPopulation:
        extracted.target_population !== null
          ? String(extracted.target_population)
          : current.targetPopulation,
      horizon: String(extracted.time_horizon_years || current.horizon),
      benefits: extracted.intended_benefits.join(", ") || current.benefits,
      populations: extracted.affected_populations.join(", ") || current.populations,
      latitude:
        extracted.latitude !== null ? String(extracted.latitude) : current.latitude,
      longitude:
        extracted.longitude !== null ? String(extracted.longitude) : current.longitude,
    }));
  }

  async function extract() {
    if (form.description.trim().length < 20) {
      setErrors((current) => ({
        ...current,
        description: "Provide at least 20 characters describing the intervention.",
      }));
      return;
    }
    setExtracting(true);
    setExtractError(null);
    try {
      const extracted = await api.extractDraft({
        intervention_text: form.description.trim(),
        location: form.location.trim() || null,
        time_horizon_years: toNumber(form.horizon) ?? 20,
        intervention_type: categoryTouched ? form.interventionType : null,
      });
      applyDraft(extracted);
    } catch (cause) {
      setExtractError(
        cause instanceof Error
          ? cause.message
          : "Extraction failed. You can still complete the form manually.",
      );
    } finally {
      setExtracting(false);
    }
  }

  function validate(): boolean {
    const next: Errors = {};
    if (form.description.trim().length < 20) {
      next.description = "Describe the intervention in at least 20 characters.";
    }
    if (!form.title.trim()) next.title = "Give the assessment a name.";
    if (!form.location.trim()) next.location = "Enter or pick a location.";
    const budget = toNumber(form.budget);
    if (budget !== null && budget < 0) next.budget = "Budget cannot be negative.";
    const duration = toNumber(form.duration);
    if (duration !== null && (duration < 1 || duration > 100)) {
      next.duration = "Duration must be between 1 and 100 years.";
    }
    const population = toNumber(form.targetPopulation);
    if (population !== null && population < 0) {
      next.targetPopulation = "Population cannot be negative.";
    }
    const horizon = toNumber(form.horizon);
    if (horizon === null || horizon < 1 || horizon > 200) {
      next.horizon = "Horizon must be between 1 and 200 years.";
    }
    if (form.latitude.trim()) {
      const lat = toNumber(form.latitude);
      if (lat === null || lat < -90 || lat > 90) next.latitude = "Latitude must be -90 to 90.";
    }
    if (form.longitude.trim()) {
      const lon = toNumber(form.longitude);
      if (lon === null || lon < -180 || lon > 180) {
        next.longitude = "Longitude must be -180 to 180.";
      }
    }
    setErrors(next);
    return Object.keys(next).length === 0;
  }

  async function createDirect() {
    setSubmitError(null);
    if (!validate()) {
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    const interventionType = form.interventionType;
    const budget = toNumber(form.budget);
    const duration = toNumber(form.duration);
    const population = toNumber(form.targetPopulation);
    const latitude = toNumber(form.latitude);
    const longitude = toNumber(form.longitude);
    const horizon = toNumber(form.horizon) ?? 20;
    const manualCategory = categoryTouched || !draft;
    const effectiveType = form.interventionType;
    const classification = draft
      ? {
          classification_confidence: manualCategory ? 1 : draft.classification_confidence,
          classification_requires_review: manualCategory
            ? effectiveType === "unclassified" || !classificationConfirmed
            : draft.classification_requires_review && !classificationConfirmed,
          classification_basis: manualCategory
            ? [`user-selected category: ${effectiveType}`]
            : draft.classification_basis,
          classification_ambiguity_flags: manualCategory
            ? []
            : draft.classification_ambiguity_flags,
          supporting_activities: draft.supporting_activities,
          classification_manual_override: manualCategory,
          classification_alternatives: draft.classification_alternatives,
          classification_confirmed: manualCategory
            ? effectiveType !== "unclassified" && classificationConfirmed
            : classificationConfirmed,
        }
      : {
          classification_confidence: effectiveType === "unclassified" ? 0 : 1,
          classification_requires_review: effectiveType === "unclassified",
          classification_basis: ["Manual category selection; no extraction model was applied."],
          classification_ambiguity_flags: [],
          supporting_activities: [],
          classification_manual_override: true,
          classification_alternatives: [],
          classification_confirmed: effectiveType !== "unclassified",
        };

    const payload: AnalysisCreate = {
      title: form.title.trim(),
      intervention_text: form.description.trim(),
      intervention_type: interventionType,
      matched_intervention_node_id: manualCategory
        ? null
        : draft?.matched_intervention_node_id ?? null,
      intended_benefits: splitList(form.benefits),
      location: form.location.trim(),
      country: draft?.country ?? "Nepal",
      geo_scope: draft?.geo_scope ?? form.location.trim(),
      ecosystems: draft?.ecosystems ?? [],
      environmental_variables: draft?.environmental_variables ?? [],
      affected_populations: splitList(form.populations),
      time_horizon_years: horizon,
      estimated_budget_npr: budget,
      implementation_duration_years: duration,
      target_population: population,
      latitude,
      longitude,
      assumptions:
        draft?.assumptions && draft.assumptions.length
          ? draft.assumptions
          : [
              "Metadata was entered manually; no extraction model was applied.",
              "Pathway outputs are candidate hypotheses requiring local verification.",
            ],
      extraction_mode: draft?.extraction_mode ?? "manual",
      confidence: draft?.confidence ?? 0,
      notes: draft?.notes ?? [],
      ...classification,
    };

    setSubmitting(true);
    try {
      const analysis = await api.createAnalysis(payload);
      if (runNow) {
        try {
          await api.runAnalysis(analysis.id);
        } catch (cause) {
          // The assessment exists; surface the run failure on its workspace.
          console.error(cause);
        }
      }
      navigate(`/assessments/${analysis.id}`);
    } catch (cause) {
      setSubmitError(cause instanceof Error ? cause.message : "Could not create the assessment.");
      setSubmitting(false);
    }
  }

  async function beginResearch() {
    setSubmitError(null);
    setResearchError(null);
    if (!validate()) {
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }
    setResearchPhase("researching");
    setResearch(null);
    window.scrollTo({ top: 0, behavior: "smooth" });
    try {
      let current = await api.startResearch({
        description: form.description.trim(),
        location: form.location.trim() || undefined,
        intervention_type: categoryTouched ? form.interventionType : undefined,
        time_horizon_years: toNumber(form.horizon) ?? 20,
        latitude: toNumber(form.latitude) ?? undefined,
        longitude: toNumber(form.longitude) ?? undefined,
        use_llm: true,
      });
      setResearch(current);
      for (
        let attempt = 0;
        attempt < 120 && ["queued", "running"].includes(current.status);
        attempt += 1
      ) {
        await delay(1600);
        current = await api.getResearch(current.id);
        setResearch(current);
      }
      if (current.status === "failed") {
        setResearchError(
          "Research could not complete. You can retry, or create a limited-evidence assessment without live research.",
        );
        setResearchPhase("idle");
      } else {
        const proposed =
          typeof current.draft.intervention_type === "string"
            ? current.draft.intervention_type
            : "";
        if (proposed) {
          setForm((existing) => ({
            ...existing,
            interventionType: proposed,
          }));
          setCategoryTouched(false);
          setClassificationConfirmed(!Boolean(current.draft.classification_requires_review));
        }
        setResearchPhase("review");
      }
    } catch (cause) {
      setResearchError(
        cause instanceof Error
          ? cause.message
          : "Research could not start. You can still create the assessment manually.",
      );
      setResearchPhase("idle");
    }
  }

  async function startFromResearch() {
    if (!research) return;
    setResearchError(null);
    setResearchPhase("applying");
    try {
      const result = await api.applyResearch(research.id, {
        runPathways: runNow,
        interventionType: form.interventionType,
        classificationConfirmed,
      });
      navigate(`/assessments/${result.analysis_id}`);
    } catch (cause) {
      setResearchError(
        cause instanceof Error ? cause.message : "Could not create the assessment from research.",
      );
      setResearchPhase("review");
    }
  }

  const researchProgress = useMemo(() => {
    const stages = research?.stages ?? [];
    if (!stages.length) return 0;
    const finished = stages.filter((stage) =>
      ["done", "failed", "skipped"].includes(stage.status),
    ).length;
    return Math.round((finished / stages.length) * 100);
  }, [research]);

  const researchClassification = useMemo(() => {
    const draft = (research?.draft ?? {}) as Record<string, unknown>;
    const asStrings = (value: unknown): string[] =>
      Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
    return {
      proposed: typeof draft.intervention_type === "string" ? draft.intervention_type : "",
      confidence:
        typeof draft.classification_confidence === "number"
          ? draft.classification_confidence
          : 0,
      requiresReview: Boolean(draft.classification_requires_review),
      flags: asStrings(draft.classification_ambiguity_flags),
      supporting: asStrings(draft.supporting_activities),
      basis: asStrings(draft.classification_basis),
    };
  }, [research]);

  return (
    <div>
      <PageHeader
        eyebrow="Intervention intake"
        title="New assessment"
        description="Describe the proposal in plain language. AI-assisted extraction proposes structure; you review every field before persistence. No simulation runs until you create the record."
        actions={
          <Button variant="ghost" onClick={() => navigate("/assessments")} icon={<Icon name="arrowLeft" />}>
            Back to assessments
          </Button>
        }
      />

      {submitError ? (
        <div className="mb-4">
          <ErrorState title="Assessment not created" message={submitError} />
        </div>
      ) : null}

      {researchError ? (
        <div className="mb-4 space-y-2">
          <ErrorState title="Live research unavailable" message={researchError} />
          <div className="flex flex-wrap gap-2">
            <Button variant="secondary" onClick={beginResearch}>
              Retry research
            </Button>
            <Button variant="ghost" onClick={createDirect} loading={submitting}>
              Create assessment without research
            </Button>
          </div>
        </div>
      ) : null}

      {researchPhase === "researching" ? (
        <Panel className="mb-4">
          <SectionHeading
            title="Researching the intervention and location"
            hint="Each stage below is a completed retrieval or processing operation. Progress is not simulated."
            action={<Badge tone="blue">{researchProgress}% of stages finished</Badge>}
          />
          <div className="space-y-2">
            {(research?.stages ?? []).map((stage) => (
              <div
                key={stage.key}
                className="flex items-start gap-3 rounded-md border border-[var(--border)] px-3 py-2"
              >
                <span
                  className={`mt-0.5 h-2 w-2 shrink-0 rounded-full ${
                    stage.status === "done"
                      ? "bg-[var(--success)]"
                      : stage.status === "running"
                        ? "bg-[var(--primary)]"
                        : stage.status === "failed"
                          ? "bg-[var(--danger)]"
                          : "bg-[var(--border-strong)]"
                  }`}
                />
                <div className="min-w-0">
                  <p className="text-xs font-medium text-[var(--text-1)]">
                    {stage.label}
                    <span className="ml-2 text-[10px] font-normal text-[var(--text-3)]">
                      {stage.status}
                    </span>
                  </p>
                  {stage.detail ? (
                    <p className="mt-0.5 text-[11px] leading-relaxed text-[var(--text-2)]">
                      {stage.detail}
                    </p>
                  ) : null}
                </div>
              </div>
            ))}
            {!research ? (
              <p className="text-xs text-[var(--text-2)]">Starting retrieval session…</p>
            ) : null}
          </div>
          {research?.failures?.length ? (
            <p className="mt-3 text-[11px] text-[var(--text-3)]">
              {research.failures.length} retrieval step(s) reported a failure; the run
              continues with the remaining sources and will mark the gaps.
            </p>
          ) : null}
        </Panel>
      ) : null}

      {researchPhase === "review" || researchPhase === "applying" ? (
        research ? (
        <div className="space-y-4">
          <Panel>
            <SectionHeading
              title="Research review"
              hint="Inspect retrieved evidence before any assessment or simulation is created. Nothing below is generated from the model's unaided memory."
              action={
                <Badge tone={research.status === "complete" ? "green" : "amber"}>
                  {titleCase(research.status.replace("_", " "))}
                </Badge>
              }
            />
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <p className="text-[10.5px] uppercase tracking-wide text-[var(--text-3)]">Location</p>
                <p className="text-xs text-[var(--text-1)]">{form.location || "not stated"}</p>
              </div>
              <div>
                <p className="text-[10.5px] uppercase tracking-wide text-[var(--text-3)]">Intervention</p>
                <p className="text-xs text-[var(--text-1)]">
                  {interventionLabel(
                    String(research.draft.intervention_type ?? form.interventionType),
                  )}
                </p>
              </div>
              <div>
                <p className="text-[10.5px] uppercase tracking-wide text-[var(--text-3)]">Sources</p>
                <p className="text-xs text-[var(--text-1)]">
                  {research.sources.length} · {research.cache_hits} cache hits
                </p>
              </div>
              <div>
                <p className="text-[10.5px] uppercase tracking-wide text-[var(--text-3)]">Provider role</p>
                <p className="text-xs text-[var(--text-1)]">{research.llm_mode}</p>
              </div>
            </div>
            <div className="mt-4 rounded-md border border-[var(--border)] px-3 py-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="text-[11px] font-semibold text-[var(--text-1)]">
                    Intervention category review
                  </p>
                  <p className="text-[10.5px] leading-relaxed text-[var(--text-3)]">
                    Proposed from the primary objective:{" "}
                    {interventionLabel(researchClassification.proposed || form.interventionType)}.
                    Correct it below if the description was misread. The description itself is
                    preserved unchanged.
                  </p>
                </div>
                <Badge tone={researchClassification.requiresReview ? "amber" : "green"}>
                  {Math.round(researchClassification.confidence * 100)}% confidence
                </Badge>
              </div>
              {researchClassification.basis.length ? (
                <p className="mt-2 text-[10.5px] leading-relaxed text-[var(--text-3)]">
                  Basis: {researchClassification.basis.join("; ")}.
                </p>
              ) : null}
              {researchClassification.supporting.length ? (
                <p className="mt-1 text-[10.5px] leading-relaxed text-[var(--text-3)]">
                  Supporting or secondary activities:{" "}
                  {researchClassification.supporting.join(", ")}.
                </p>
              ) : null}
              {researchClassification.flags.length ? (
                <ul className="mt-2 space-y-1 text-[10.5px] leading-relaxed text-[var(--text-2)]">
                  {researchClassification.flags.map((flag, index) => (
                    <li key={index} className="flex gap-2">
                      <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--warning)]" />
                      {flag}
                    </li>
                  ))}
                </ul>
              ) : null}
              <div className="mt-3 grid gap-2 sm:grid-cols-2">
                <div>
                  <label className="field-label" htmlFor="research-category">
                    Confirmed category
                  </label>
                  <select
                    id="research-category"
                    className="select"
                    value={form.interventionType}
                    onChange={(event) => {
                      update("interventionType", event.target.value);
                      setCategoryTouched(true);
                      setClassificationConfirmed(event.target.value !== "unclassified");
                    }}
                  >
                    {INTERVENTION_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </select>
                </div>
                <label className="flex cursor-pointer items-start gap-2 self-end text-[11px] text-[var(--text-2)]">
                  <input
                    type="checkbox"
                    checked={
                      classificationConfirmed && form.interventionType !== "unclassified"
                    }
                    onChange={(event) => setClassificationConfirmed(event.target.checked)}
                    className="mt-0.5 h-3.5 w-3.5 accent-[var(--primary)]"
                  />
                  <span>
                    I confirm this category reflects the project&apos;s primary objective.
                  </span>
                </label>
              </div>
            </div>
            <div className="mt-4 flex flex-wrap gap-2">
              <Button
                variant="primary"
                onClick={startFromResearch}
                loading={researchPhase === "applying"}
                disabled={
                  !classificationConfirmed || form.interventionType === "unclassified"
                }
                icon={<Icon name="arrowRight" />}
              >
                {researchPhase === "applying" ? "Creating assessment" : "Start assessment"}
              </Button>
              <Button
                variant="secondary"
                onClick={() => setResearchPhase("idle")}
                icon={<Icon name="arrowLeft" />}
              >
                Edit intervention or location
              </Button>
            </div>
          </Panel>

          <div className="grid gap-4 xl:grid-cols-2">
            <Panel>
              <SectionHeading title="Environmental context" />
              <dl className="grid grid-cols-2 gap-3 text-xs">
                <div>
                  <dt className="text-[10.5px] uppercase tracking-wide text-[var(--text-3)]">Annual precipitation</dt>
                  <dd className="text-[var(--text-1)]">
                    {asNumber(research.climate.annual_precip_mm) !== null
                      ? `${asNumber(research.climate.annual_precip_mm)} mm/yr`
                      : "not retrieved"}
                  </dd>
                </div>
                <div>
                  <dt className="text-[10.5px] uppercase tracking-wide text-[var(--text-3)]">Mean temperature</dt>
                  <dd className="text-[var(--text-1)]">
                    {asNumber(research.climate.mean_temp_c) !== null
                      ? `${asNumber(research.climate.mean_temp_c)} °C`
                      : "not retrieved"}
                  </dd>
                </div>
                <div>
                  <dt className="text-[10.5px] uppercase tracking-wide text-[var(--text-3)]">Dataset coverage</dt>
                  <dd className="text-[var(--text-1)]">
                    {String(research.climate.period ?? "not retrieved")}
                  </dd>
                </div>
                <div>
                  <dt className="text-[10.5px] uppercase tracking-wide text-[var(--text-3)]">Dataset</dt>
                  <dd className="break-words text-[var(--text-1)]">
                    {String(research.climate.source ?? "not retrieved")}
                  </dd>
                </div>
              </dl>
              <p className="mt-3 text-[10.5px] leading-relaxed text-[var(--text-3)]">
                {String(
                  research.climate.update_frequency ??
                    "Retrieved datasets are historical or reanalysis products, not live field measurements.",
                )}
              </p>
            </Panel>

            <Panel>
              <SectionHeading title="Simulation inputs and gaps" />
              <p className="text-xs text-[var(--text-1)]">
                Rainfall factor:{" "}
                {asNumber(research.simulation_inputs.rainfall_factor_suggested) !== null
                  ? asNumber(research.simulation_inputs.rainfall_factor_suggested)
                  : "default 1.0 (no retrieved climatology)"}
              </p>
              <p className="mt-1 text-[10.5px] leading-relaxed text-[var(--text-3)]">
                {String(research.simulation_inputs.formula ?? "")}
              </p>
              {research.missing.length ? (
                <div className="mt-3">
                  <p className="text-[10.5px] font-medium uppercase tracking-wide text-[var(--text-3)]">Missing evidence</p>
                  <ul className="mt-1 space-y-1 text-[11px] text-[var(--text-2)]">
                    {research.missing.map((item) => (
                      <li key={item} className="flex gap-2">
                        <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--warning)]" />
                        {item}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {research.notes.length ? (
                <div className="mt-3">
                  <p className="text-[10.5px] font-medium uppercase tracking-wide text-[var(--text-3)]">Assumptions and caveats</p>
                  <ul className="mt-1 space-y-1 text-[11px] text-[var(--text-2)]">
                    {research.notes.slice(0, 6).map((note, index) => (
                      <li key={index} className="flex gap-2">
                        <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--text-3)]" />
                        {note}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </Panel>
          </div>

          <Panel>
            <SectionHeading
              title="Scientific literature and institutional sources"
              hint="Open a source or inspect its retrieval metadata. Verification status reflects retrieval, not independent replication."
            />
            {research.sources.length ? (
              <div className="space-y-2">
                {research.sources.map((source) => (
                  <div key={source.id} className="rounded-md border border-[var(--border)] px-3 py-2">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="text-xs font-medium text-[var(--text-1)]">{source.title}</p>
                        <p className="mt-0.5 text-[10.5px] text-[var(--text-3)]">
                          {source.authors.length ? `${source.authors.join(", ")} · ` : ""}
                          {source.venue ?? "venue unstated"} · {source.year ?? "date unstated"}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        <Badge tone="neutral">{titleCase(source.source_class.replace("_", " "))}</Badge>
                        <Badge tone="blue">{titleCase(source.source_type.replace("_", " "))}</Badge>
                      </div>
                    </div>
                    <div className="mt-2 grid gap-1 text-[10.5px] text-[var(--text-2)] sm:grid-cols-2">
                      <span>Retrieved {formatDate(source.retrieval_date)}</span>
                      <span>Coverage: {source.temporal_coverage}</span>
                      <span>Geographic relevance: {source.geographic_relevance}</span>
                      <span>Status: {titleCase(source.verification_status.replace(/_/g, " "))}</span>
                    </div>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {source.url ? (
                        <a
                          className="text-[11px] font-medium text-[var(--primary)] underline decoration-dotted"
                          href={source.url}
                          target="_blank"
                          rel="noreferrer"
                        >
                          Open source
                        </a>
                      ) : (
                        <span className="text-[11px] text-[var(--text-3)]">No retrievable URL</span>
                      )}
                      {source.abstract ? (
                        <button
                          type="button"
                          className="text-[11px] text-[var(--text-2)] underline decoration-dotted"
                          onClick={() =>
                            setExpandedSource((current) =>
                              current === source.id ? null : source.id,
                            )
                          }
                        >
                          {expandedSource === source.id ? "Hide abstract" : "Inspect abstract"}
                        </button>
                      ) : null}
                    </div>
                    {expandedSource === source.id ? (
                      <p className="mt-2 whitespace-pre-line text-[11px] leading-relaxed text-[var(--text-2)]">
                        {source.abstract}
                      </p>
                    ) : null}
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs text-[var(--text-2)]">
                No literature sources were retrieved. This run can still be used as a
                clearly labelled limited-evidence assessment.
              </p>
            )}
          </Panel>

          <div className="grid gap-4 xl:grid-cols-2">
            <Panel>
              <SectionHeading
                title="Evidence statements"
                hint="Statements are retained from retrieved material or clearly labelled as pipeline-derived."
              />
              {research.evidence.length ? (
                <ul className="space-y-2">
                  {research.evidence.slice(0, 12).map((item, index) => (
                    <li key={index} className="rounded-md border border-[var(--border)] px-3 py-2">
                      <p className="text-[11.5px] leading-relaxed text-[var(--text-1)]">{item.claim}</p>
                      <p className="mt-1 text-[10.5px] text-[var(--text-3)]">
                        {item.source_name} · {item.evidence_type.replace(/_/g, " ")} ·{" "}
                        {item.temporal_coverage}
                      </p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-[var(--text-2)]">No evidence statements were extracted.</p>
              )}
            </Panel>

            <Panel>
              <SectionHeading
                title="Candidate causal relationships"
                hint="Only evidence-linked relationships enter the assessment graph. Unsupported claims stay out."
              />
              {research.relationships.length ? (
                <ul className="space-y-2">
                  {research.relationships.map((item, index) => (
                    <li key={index} className="rounded-md border border-[var(--border)] px-3 py-2">
                      <p className="text-[11.5px] text-[var(--text-1)]">
                        <span className="font-medium">{item.subject}</span>{" "}
                        <span className="text-[var(--text-3)]">{item.relation_type}</span>{" "}
                        <span className="font-medium">{item.target}</span>
                      </p>
                      <p className="mt-1 text-[10.5px] text-[var(--text-3)]">
                        {item.evidence_class} · confidence {Math.round(item.confidence * 100)}% ·{" "}
                        {item.validation_status.replace(/_/g, " ")}
                      </p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="text-xs text-[var(--text-2)]">
                  No directional relationships were extracted from the retrieved material.
                </p>
              )}
            </Panel>
          </div>

          {research.failures.length ? (
            <Panel>
              <SectionHeading title="Retrieval failures" />
              <ul className="space-y-1 text-[11px] text-[var(--text-2)]">
                {research.failures.map((failure, index) => (
                  <li key={index}>
                    <span className="text-[var(--text-3)]">{failure.stage}</span> ·{" "}
                    {failure.source} — {failure.error}
                  </li>
                ))}
              </ul>
            </Panel>
          ) : null}

          <div className="flex flex-wrap gap-2">
            <Button
              variant="primary"
              onClick={startFromResearch}
              loading={researchPhase === "applying"}
              icon={<Icon name="arrowRight" />}
            >
              {researchPhase === "applying" ? "Creating assessment" : "Start assessment"}
            </Button>
            <Button variant="secondary" onClick={() => setResearchPhase("idle")}>
              Edit intervention or location
            </Button>
          </div>
        </div>
        ) : null
      ) : null}

      {researchPhase === "idle" ? (
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
        <div className="space-y-4">
          <Panel>
            <SectionHeading
              title="1 · Describe the intervention"
              hint="Plain language works best. Include scale, place and intended benefits when known."
            />
            <label className="field-label" htmlFor="description">
              Intervention description <span className="text-[var(--danger)]">*</span>
            </label>
            <textarea
              id="description"
              className="textarea min-h-[150px]"
              placeholder="Example: Upgrade stormwater drainage across Kathmandu Valley with engineered channels, permeable surfaces, rain gardens and a connected blue-green corridor. The aim is to reduce localised urban flooding and heat exposure while limiting downstream peak flows. Budget around NPR 4.8 billion over 4 years, serving about 1.5 million residents."
              value={form.description}
              onChange={(event) => update("description", event.target.value)}
              aria-invalid={Boolean(errors.description)}
            />
            {errors.description ? <p className="field-error">{errors.description}</p> : null}
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <div>
                <label className="field-label" htmlFor="location">
                  Location <span className="text-[var(--danger)]">*</span>
                </label>
                <input
                  id="location"
                  className="input"
                  placeholder="District, province or basin"
                  value={form.location}
                  onChange={(event) => update("location", event.target.value)}
                  aria-invalid={Boolean(errors.location)}
                />
                {errors.location ? <p className="field-error">{errors.location}</p> : null}
              </div>
              <div>
                <label className="field-label" htmlFor="horizon">
                  Assessment horizon (years)
                </label>
                <input
                  id="horizon"
                  className="input"
                  type="number"
                  min={1}
                  max={200}
                  value={form.horizon}
                  onChange={(event) => update("horizon", event.target.value)}
                  aria-invalid={Boolean(errors.horizon)}
                />
                {errors.horizon ? <p className="field-error">{errors.horizon}</p> : null}
              </div>
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-2">
              <Button
                variant="primary"
                onClick={extract}
                loading={extracting}
                icon={<Icon name="sparkle" />}
              >
                {extracting ? "Extracting structure" : "Extract intervention details"}
              </Button>
              <span className="text-[11px] text-[var(--text-3)]">
                Extraction is deterministic in local mode. AI never runs simulations.
              </span>
            </div>
            {extractError ? (
              <div className="mt-3 rounded-md border border-[color-mix(in_srgb,var(--warning)_30%,transparent)] bg-[var(--warning-soft)] px-3 py-2 text-[11.5px] text-[var(--text-2)]">
                {extractError} You can complete the form manually.
              </div>
            ) : null}
          </Panel>

          <Panel>
            <SectionHeading
              title="2 · Review extracted structure"
              hint="Edit anything. These values are saved with the assessment and shape the simulation family."
              action={
                draft ? (
                  <Badge tone="green">
                    {titleCase(draft.extraction_mode)} · {Math.round(draft.confidence * 100)}% confidence
                  </Badge>
                ) : (
                  <Badge tone="neutral">Manual entry</Badge>
                )
              }
            />

            <div className="grid gap-3 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <label className="field-label" htmlFor="title">
                  Assessment name <span className="text-[var(--danger)]">*</span>
                </label>
                <input
                  id="title"
                  className="input"
                  placeholder="e.g. Kathmandu Valley drainage upgrade"
                  value={form.title}
                  onChange={(event) => update("title", event.target.value)}
                  aria-invalid={Boolean(errors.title)}
                />
                {errors.title ? <p className="field-error">{errors.title}</p> : null}
              </div>

              <div>
                <label className="field-label" htmlFor="category">
                  Intervention category
                </label>
                <select
                  id="category"
                  className="select"
                  value={form.interventionType}
                  onChange={(event) => {
                    update("interventionType", event.target.value);
                    setCategoryTouched(true);
                    setClassificationConfirmed(true);
                  }}
                >
                  {INTERVENTION_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
                <p className="field-hint">
                  Family: {categoryLabel(categoryForIntervention(form.interventionType))}
                </p>
              </div>

              <div>
                <label className="field-label" htmlFor="budget">
                  Estimated budget (NPR)
                </label>
                <input
                  id="budget"
                  className="input"
                  type="number"
                  min={0}
                  step={100000}
                  placeholder="4800000000"
                  value={form.budget}
                  onChange={(event) => update("budget", event.target.value)}
                  aria-invalid={Boolean(errors.budget)}
                />
                {errors.budget ? <p className="field-error">{errors.budget}</p> : null}
              </div>

              <div>
                <label className="field-label" htmlFor="duration">
                  Implementation duration (years)
                </label>
                <input
                  id="duration"
                  className="input"
                  type="number"
                  min={1}
                  max={100}
                  value={form.duration}
                  onChange={(event) => update("duration", event.target.value)}
                  aria-invalid={Boolean(errors.duration)}
                />
                {errors.duration ? <p className="field-error">{errors.duration}</p> : null}
              </div>

              <div>
                <label className="field-label" htmlFor="population">
                  Target population (people)
                </label>
                <input
                  id="population"
                  className="input"
                  type="number"
                  min={0}
                  step={1000}
                  placeholder="1500000"
                  value={form.targetPopulation}
                  onChange={(event) => update("targetPopulation", event.target.value)}
                  aria-invalid={Boolean(errors.targetPopulation)}
                />
                {errors.targetPopulation ? (
                  <p className="field-error">{errors.targetPopulation}</p>
                ) : null}
              </div>

              <div className="sm:col-span-2">
                <label className="field-label" htmlFor="benefits">
                  Intended benefits
                </label>
                <input
                  id="benefits"
                  className="input"
                  placeholder="Urban flood reduction, heat exposure reduction, water quality"
                  value={form.benefits}
                  onChange={(event) => update("benefits", event.target.value)}
                />
                <p className="field-hint">Separate multiple benefits with commas.</p>
              </div>

              <div className="sm:col-span-2">
                <label className="field-label" htmlFor="populations">
                  Affected populations
                </label>
                <input
                  id="populations"
                  className="input"
                  placeholder="Urban residents, downstream communities"
                  value={form.populations}
                  onChange={(event) => update("populations", event.target.value)}
                />
                <p className="field-hint">People who may experience consequences, positive or adverse.</p>
              </div>
            </div>

            {draft ? (
              <div className="mt-4 space-y-2 border-t border-[var(--border)] pt-3">
                <div className="flex flex-wrap gap-1.5">
                  {draft.ecosystems.map((item) => (
                    <Badge key={item} tone="neutral">
                      {item}
                    </Badge>
                  ))}
                  {draft.environmental_variables.map((item) => (
                    <Badge key={item} tone="blue">
                      {item}
                    </Badge>
                  ))}
                </div>
                <p className="text-[10.5px] text-[var(--text-3)]">
                  Extracted variables guide pathway discovery. Edit the description if these are
                  wrong; manual overrides are not available for individual variables.
                </p>
              </div>
            ) : null}

            {draft ? (
              <div className="mt-4 space-y-2 rounded-md border border-[var(--border)] px-3 py-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="text-[11px] font-semibold text-[var(--text-1)]">
                      Primary-objective classification
                    </p>
                    <p className="text-[11px] text-[var(--text-2)]">
                      Proposed: {interventionLabel(draft.intervention_type)} · selected:{" "}
                      {interventionLabel(form.interventionType)}
                    </p>
                  </div>
                  <Badge tone={draft.classification_requires_review ? "amber" : "green"}>
                    {Math.round(draft.classification_confidence * 100)}% confidence
                  </Badge>
                </div>
                {draft.classification_basis.length ? (
                  <p className="text-[10.5px] leading-relaxed text-[var(--text-3)]">
                    Basis: {draft.classification_basis.join("; ")}.
                  </p>
                ) : null}
                {draft.supporting_activities.length ? (
                  <p className="text-[10.5px] leading-relaxed text-[var(--text-3)]">
                    Supporting or secondary activities kept out of the category decision:{" "}
                    {draft.supporting_activities.join(", ")}.
                  </p>
                ) : null}
                {draft.classification_ambiguity_flags.length ? (
                  <ul className="space-y-1 text-[10.5px] leading-relaxed text-[var(--text-2)]">
                    {draft.classification_ambiguity_flags.map((flag, index) => (
                      <li key={index} className="flex gap-2">
                        <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--warning)]" />
                        {flag}
                      </li>
                    ))}
                  </ul>
                ) : null}
                {draft.classification_alternatives.length > 1 ? (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="text-[10.5px] text-[var(--text-3)]">Candidates:</span>
                    {draft.classification_alternatives.map((alternative) => (
                      <button
                        key={alternative.intervention_type}
                        type="button"
                        className="rounded-full border border-[var(--border)] px-2 py-0.5 text-[10.5px] text-[var(--text-2)] hover:border-[var(--primary)]"
                        onClick={() => {
                          update("interventionType", alternative.intervention_type);
                          setCategoryTouched(true);
                          setClassificationConfirmed(true);
                        }}
                      >
                        {alternative.label} ({Math.round(alternative.confidence * 100)}%)
                      </button>
                    ))}
                  </div>
                ) : null}
                <label className="flex cursor-pointer items-start gap-2 text-[11px] text-[var(--text-2)]">
                  <input
                    type="checkbox"
                    checked={classificationConfirmed && form.interventionType !== "unclassified"}
                    onChange={(event) => setClassificationConfirmed(event.target.checked)}
                    className="mt-0.5 h-3.5 w-3.5 accent-[var(--primary)]"
                  />
                  <span>
                    I confirm the selected category reflects the project&apos;s primary objective.
                    <span className="mt-0.5 block text-[10.5px] text-[var(--text-3)]">
                      Pathway discovery stays blocked until the category is confirmed. The
                      original description is preserved unchanged.
                    </span>
                  </span>
                </label>
              </div>
            ) : null}
          </Panel>
        </div>

        <div className="space-y-4">
          <Panel className="xl:sticky xl:top-[70px]">
            <SectionHeading
              title="3 · Pin the location"
              hint="Click the map or enter coordinates. Used for the Nepal site map and climate retrieval."
            />
            <NepalMap
              height={250}
              picked={picked}
              onPick={(lat, lon) => {
                update("latitude", String(lat));
                update("longitude", String(lon));
              }}
            />
            <div className="mt-3 grid grid-cols-2 gap-2">
              <div>
                <label className="field-label" htmlFor="lat">
                  Latitude
                </label>
                <input
                  id="lat"
                  className="input"
                  type="number"
                  step="0.0001"
                  min={-90}
                  max={90}
                  value={form.latitude}
                  onChange={(event) => update("latitude", event.target.value)}
                  aria-invalid={Boolean(errors.latitude)}
                />
                {errors.latitude ? <p className="field-error">{errors.latitude}</p> : null}
              </div>
              <div>
                <label className="field-label" htmlFor="lon">
                  Longitude
                </label>
                <input
                  id="lon"
                  className="input"
                  type="number"
                  step="0.0001"
                  min={-180}
                  max={180}
                  value={form.longitude}
                  onChange={(event) => update("longitude", event.target.value)}
                  aria-invalid={Boolean(errors.longitude)}
                />
                {errors.longitude ? <p className="field-error">{errors.longitude}</p> : null}
              </div>
            </div>
            <p className="field-hint">
              Optional. Coordinates guide climate retrieval for this site; without them the
              research layer attempts to geocode the location text.
            </p>

            <div className="mt-4 border-t border-[var(--border)] pt-3">
              <label className="flex cursor-pointer items-start gap-2 text-xs text-[var(--text-2)]">
                <input
                  type="checkbox"
                  checked={runNow}
                  onChange={(event) => setRunNow(event.target.checked)}
                  className="mt-0.5 h-3.5 w-3.5 accent-[var(--primary)]"
                />
                <span>
                  Run pathway discovery immediately after creating the assessment.
                  <span className="mt-0.5 block text-[10.5px] text-[var(--text-3)]">
                    Scans the evidence graph, including relationships retrieved for this site.
                  </span>
                </span>
              </label>
            </div>

            <Button
              variant="primary"
              className="mt-4 w-full"
              onClick={beginResearch}
              icon={<Icon name="sparkle" />}
            >
              Research & review assessment
            </Button>
            <p className="mt-2 text-center text-[10.5px] text-[var(--text-3)]">
              Retrieves location climate data and scientific literature, then shows a
              review screen before any assessment is created.
            </p>
          </Panel>

          <InfoNote tone="neutral">
            <strong className="font-semibold">What happens next.</strong> The research stage
            retrieves free public datasets and literature for the stated location, records every
            source and retrieval date, and prepares documented inputs. You review the evidence
            before the assessment graph and simulation are created.
          </InfoNote>

          {draft?.notes?.length ? (
            <Panel>
              <SectionHeading title="Extraction notes" />
              <ul className="space-y-1.5 text-[11.5px] leading-relaxed text-[var(--text-2)]">
                {draft.notes.map((note, index) => (
                  <li key={index} className="flex gap-2">
                    <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--text-3)]" />
                    {note}
                  </li>
                ))}
              </ul>
            </Panel>
          ) : null}
        </div>
      </div>
      ) : null}
    </div>
  );
}
