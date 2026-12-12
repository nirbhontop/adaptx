import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Icon } from "../components/Icons";
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  InfoNote,
  LoadingState,
  PageHeader,
  SectionHeading,
  StatTile,
} from "../components/ui";
import { api } from "../lib/api";
import { useApi, useDocumentTitle } from "../lib/hooks";
import { formatDate, formatDateTime } from "../lib/format";
import type { ValidationImportResult, ValidationSummary } from "../lib/types";

function ratio(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return `${(value * 100).toFixed(1)}%`;
}

function kappa(value: number | null | undefined): string {
  if (value === null || value === undefined) return "—";
  return value.toFixed(3);
}

function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export default function Validation() {
  useDocumentTitle("Independent validation");
  const [params, setParams] = useSearchParams();
  const list = useApi(() => api.listAnalyses(), []);
  const [selectedId, setSelectedId] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [importing, setImporting] = useState(false);
  const [importResult, setImportResult] = useState<ValidationImportResult | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  const summary = useApi<ValidationSummary>(
    () => (selectedId ? api.validation(selectedId) : Promise.resolve(null as unknown as ValidationSummary)),
    [selectedId],
  );

  useEffect(() => {
    const fromQuery = params.get("assessment");
    const items = list.data?.items ?? [];
    if (fromQuery && items.some((item) => item.id === fromQuery)) {
      setSelectedId(fromQuery);
      return;
    }
    if (!selectedId && items.length) {
      setSelectedId(items[0].id);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [list.data, params]);

  function choose(id: string) {
    setSelectedId(id);
    const next = new URLSearchParams(params);
    next.set("assessment", id);
    setParams(next, { replace: true });
    setImportResult(null);
    setFile(null);
    setActionError(null);
  }

  async function exportSheet() {
    if (!selectedId) return;
    setExporting(true);
    setActionError(null);
    try {
      const blob = await api.downloadValidationExport(selectedId);
      saveBlob(blob, `adaptx_blinded_pathways_${selectedId}.csv`);
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "Export failed.");
    } finally {
      setExporting(false);
    }
  }

  async function uploadSheet() {
    if (!selectedId || !file) return;
    setImporting(true);
    setActionError(null);
    setImportResult(null);
    try {
      const result = await api.importValidation(selectedId, file);
      setImportResult(result);
      summary.reload();
      setFile(null);
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "Import failed.");
    } finally {
      setImporting(false);
    }
  }

  const analyses = list.data?.items ?? [];
  const metrics = summary.data?.metrics ?? null;
  const selected = analyses.find((item) => item.id === selectedId);

  return (
    <div>
      <PageHeader
        eyebrow="Independent validation"
        title="Validation"
        description="Send a blinded pathway sheet to independent environmental-science researchers, then import their judgements. The workspace compares system calls with expert consensus and reports precision, recall, false positives and inter-reviewer agreement. No scores appear until real reviews exist."
        actions={
          selectedId ? (
            <Link to={`/assessments/${selectedId}?tab=pathways`}>
              <Button variant="secondary" icon={<Icon name="folder" />}>
                Open pathways
              </Button>
            </Link>
          ) : null
        }
      />

      {list.loading ? (
        <LoadingState label="Loading assessments" rows={4} />
      ) : list.error ? (
        <ErrorState message={list.error} onRetry={list.reload} />
      ) : analyses.length === 0 ? (
        <EmptyState
          icon="check"
          title="No assessments to validate"
          description="Create an assessment and run pathway discovery first. Validation operates on generated pathways."
          action={
            <Link to="/assessments/new">
              <Button variant="primary" size="sm" icon={<Icon name="plus" />}>
                New assessment
              </Button>
            </Link>
          }
        />
      ) : (
        <div className="space-y-4">
          <section className="panel !p-3.5">
            <div className="grid gap-2 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
              <div>
                <label className="field-label" htmlFor="validation-assessment">
                  Assessment
                </label>
                <select
                  id="validation-assessment"
                  className="select"
                  value={selectedId}
                  onChange={(event) => choose(event.target.value)}
                >
                  {analyses.map((analysis) => (
                    <option key={analysis.id} value={analysis.id}>
                      {analysis.title} — {analysis.location}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex items-end">
                {selected ? (
                  <p className="pb-2 text-[10.5px] leading-relaxed text-[var(--text-3)]">
                    {selected.pathway_count} pathway{selected.pathway_count === 1 ? "" : "s"} ·
                    created {formatDate(selected.created_at)}
                  </p>
                ) : null}
              </div>
            </div>
          </section>

          <div className="grid gap-4 lg:grid-cols-2">
            <section className="panel">
              <SectionHeading
                title="1 · Export blinded review sheet"
                hint="CSV with pathway claims and outcome nodes only"
              />
              <p className="text-[11.5px] leading-relaxed text-[var(--text-2)]">
                The export deliberately omits classifications, scores and any system
                recommendation. Reviewers add their name, affiliation, decision
                (<em>supported</em>, <em>rejected</em> or <em>uncertain</em>), confidence and notes.
              </p>
              <Button
                variant="secondary"
                className="mt-3"
                onClick={exportSheet}
                loading={exporting}
                icon={<Icon name="download" />}
                disabled={!selectedId}
              >
                Download review CSV
              </Button>
            </section>

            <section className="panel">
              <SectionHeading
                title="2 · Import completed reviews"
                hint="CSV, UTF-8, max 2 MB"
              />
              <p className="text-[11.5px] leading-relaxed text-[var(--text-2)]">
                Required columns: <span className="num">pathway_id</span>,{" "}
                <span className="num">reviewer</span>, <span className="num">decision</span>.
                Optional: <span className="num">affiliation</span>,{" "}
                <span className="num">confidence</span> (1–5), <span className="num">notes</span>.
                Re-importing the same reviewer and pathway updates that review.
              </p>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <input
                  type="file"
                  accept=".csv,text/csv"
                  className="text-[11px] text-[var(--text-2)] file:mr-2 file:rounded file:border file:border-[var(--border)] file:bg-[var(--surface-2)] file:px-2.5 file:py-1.5 file:text-[11px] file:text-[var(--text-2)]"
                  onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                />
                <Button
                  variant="primary"
                  onClick={uploadSheet}
                  loading={importing}
                  disabled={!file}
                  icon={<Icon name="check" />}
                >
                  Import reviews
                </Button>
              </div>
              {importResult ? (
                <div className="mt-3 rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2 text-[11px] text-[var(--text-2)]">
                  <p>
                    Imported <span className="num font-semibold">{importResult.imported}</span>,
                    updated <span className="num font-semibold">{importResult.updated}</span>,
                    skipped <span className="num font-semibold">{importResult.skipped}</span>.
                  </p>
                  {importResult.errors.length ? (
                    <ul className="mt-1.5 list-disc space-y-0.5 pl-4 text-[10.5px] text-[var(--warning)]">
                      {importResult.errors.slice(0, 6).map((error) => (
                        <li key={error}>{error}</li>
                      ))}
                    </ul>
                  ) : null}
                </div>
              ) : null}
            </section>
          </div>

          {actionError ? (
            <div className="rounded-md border border-[color-mix(in_srgb,var(--danger)_30%,transparent)] bg-[var(--danger-soft)] px-3.5 py-2.5 text-[11.5px] text-[var(--danger)]">
              {actionError}
            </div>
          ) : null}

          {!selectedId || summary.loading ? (
            <LoadingState label="Loading validation data" rows={4} />
          ) : summary.error || !summary.data ? (
            <ErrorState
              message={summary.error ?? "Validation data could not be loaded."}
              onRetry={summary.reload}
            />
          ) : summary.data.metrics === null ? (
            <EmptyState
              icon="check"
              title="No independent reviews yet"
              description={summary.data.empty_state}
            />
          ) : (
            <>
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 xl:grid-cols-6">
                <StatTile
                  label="Reviewed"
                  value={`${metrics?.reviewed_pathways}/${metrics?.total_pathways}`}
                  hint={`${metrics?.coverage_pct.toFixed(0)}% of generated pathways`}
                  accent
                />
                <StatTile
                  label="Precision"
                  value={ratio(metrics?.precision)}
                  hint="System-positive calls confirmed"
                />
                <StatTile
                  label="Recall"
                  value={ratio(metrics?.recall)}
                  hint="Expert-supported pathways found"
                />
                <StatTile
                  label="F1"
                  value={ratio(metrics?.f1)}
                  hint="Harmonic mean of precision and recall"
                />
                <StatTile
                  label="False-positive rate"
                  value={ratio(metrics?.false_positive_rate)}
                  hint={`${metrics?.false_positive ?? 0} system-positive calls rejected`}
                />
                <StatTile
                  label="System agreement"
                  value={ratio((metrics?.agreement_pct ?? 0) / 100)}
                  hint="Binary agreement with consensus"
                />
              </div>

              <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
                <section className="panel">
                  <SectionHeading
                    title="Agreement statistics"
                    hint="Computed on uploaded reviews only"
                  />
                  <dl className="grid grid-cols-2 gap-3">
                    <div>
                      <dt className="field-label">Cohen's κ (system vs consensus)</dt>
                      <dd className="num text-lg font-semibold">
                        {kappa(metrics?.cohen_kappa)}
                      </dd>
                    </div>
                    <div>
                      <dt className="field-label">Fleiss' κ (among reviewers)</dt>
                      <dd className="num text-lg font-semibold">
                        {kappa(metrics?.fleiss_kappa)}
                      </dd>
                    </div>
                  </dl>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-[10.5px] text-[var(--text-3)]">
                    <span>
                      Expert-supported:{" "}
                      <span className="num text-[var(--text-2)]">
                        {metrics?.expert_positive ?? 0}
                      </span>
                    </span>
                    <span>
                      Expert-rejected:{" "}
                      <span className="num text-[var(--text-2)]">
                        {metrics?.expert_negative ?? 0}
                      </span>
                    </span>
                    <span>
                      Consensus uncertain:{" "}
                      <span className="num text-[var(--text-2)]">
                        {metrics?.expert_uncertain ?? 0}
                      </span>
                    </span>
                    <span>
                      System-positive calls:{" "}
                      <span className="num text-[var(--text-2)]">
                        {metrics?.system_positive ?? 0}
                      </span>
                    </span>
                  </div>
                  <p className="mt-3 border-t border-[var(--border)] pt-2 text-[10px] leading-relaxed text-[var(--text-3)]">
                    κ near 0 is chance-level agreement; 1 is perfect. Reported only for the reviewed
                    sample.
                  </p>
                </section>

                <section className="panel">
                  <SectionHeading
                    title="Confusion matrix"
                    hint="System call × expert consensus (binary)"
                  />
                  <div className="overflow-x-auto">
                    <table className="table-base">
                      <thead>
                        <tr>
                          <th />
                          <th className="text-right">Expert supported</th>
                          <th className="text-right">Expert rejected</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr>
                          <td className="text-[11px] font-medium">System positive</td>
                          <td className="num text-right text-[var(--positive)]">
                            {metrics?.true_positive ?? 0}
                          </td>
                          <td className="num text-right text-[var(--danger)]">
                            {metrics?.false_positive ?? 0}
                          </td>
                        </tr>
                        <tr>
                          <td className="text-[11px] font-medium">System negative</td>
                          <td className="num text-right text-[var(--danger)]">
                            {metrics?.false_negative ?? 0}
                          </td>
                          <td className="num text-right text-[var(--positive)]">
                            {metrics?.true_negative ?? 0}
                          </td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                  <p className="mt-2 text-[10px] leading-relaxed text-[var(--text-3)]">
                    Consensus uncertain rows are excluded from the binary matrix and reported
                    separately.
                  </p>
                </section>
              </div>

              <section className="panel">
                <SectionHeading
                  title="Reviewers"
                  hint={`${metrics?.reviewers.length ?? 0} independent reviewer${
                    (metrics?.reviewers.length ?? 0) === 1 ? "" : "s"
                  }`}
                />
                {metrics?.reviewers.length ? (
                  <div className="overflow-x-auto">
                    <table className="table-base">
                      <thead>
                        <tr>
                          <th>Reviewer</th>
                          <th>Affiliation</th>
                          <th className="text-right">Reviews</th>
                          <th className="text-right">Supported</th>
                          <th className="text-right">Rejected</th>
                          <th className="text-right">Uncertain</th>
                          <th className="text-right">System agreement</th>
                        </tr>
                      </thead>
                      <tbody>
                        {metrics.reviewers.map((reviewer) => (
                          <tr key={reviewer.reviewer}>
                            <td className="text-[11px] font-medium">{reviewer.reviewer}</td>
                            <td className="text-[10.5px] text-[var(--text-2)]">
                              {reviewer.affiliation || "—"}
                            </td>
                            <td className="num text-right text-[10.5px]">{reviewer.reviews}</td>
                            <td className="num text-right text-[10.5px]">
                              {reviewer.supported}
                            </td>
                            <td className="num text-right text-[10.5px]">
                              {reviewer.rejected}
                            </td>
                            <td className="num text-right text-[10.5px]">
                              {reviewer.uncertain}
                            </td>
                            <td className="num text-right text-[10.5px]">
                              {reviewer.system_agreement_pct === null
                                ? "—"
                                : `${reviewer.system_agreement_pct.toFixed(1)}%`}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="text-[11px] text-[var(--text-3)]">
                    Reviews are uploaded but none carries a reviewer label.
                  </p>
                )}
              </section>

              <section className="panel">
                <SectionHeading
                  title="Review ledger"
                  hint="Newest first · reviewer judgements only"
                  action={<Badge tone="neutral">{summary.data.reviews.length} records</Badge>}
                />
                <div className="overflow-x-auto">
                  <table className="table-base">
                    <thead>
                      <tr>
                        <th className="min-w-[240px]">Pathway</th>
                        <th>Reviewer</th>
                        <th>Decision</th>
                        <th className="text-right">Confidence</th>
                        <th>Notes</th>
                        <th className="text-right">Recorded</th>
                      </tr>
                    </thead>
                    <tbody>
                      {summary.data.reviews.map((review) => (
                        <tr key={review.id}>
                          <td className="text-[10.5px] leading-snug">{review.pathway_name}</td>
                          <td className="text-[10.5px]">{review.reviewer}</td>
                          <td>
                            <Badge
                              tone={
                                review.decision === "supported"
                                  ? "green"
                                  : review.decision === "rejected"
                                    ? "red"
                                    : "amber"
                              }
                            >
                              {review.decision}
                            </Badge>
                          </td>
                          <td className="num text-right text-[10.5px]">
                            {review.confidence}/5
                          </td>
                          <td className="max-w-[260px] truncate text-[10.5px] text-[var(--text-2)]">
                            {review.notes || "—"}
                          </td>
                          <td className="text-right text-[10px] text-[var(--text-3)]">
                            {formatDateTime(review.created_at)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}

          <InfoNote tone="neutral">
            <div className="space-y-1">
              <p className="font-medium text-[var(--text-2)]">Method notes</p>
              <ul className="list-disc space-y-1 pl-4">
                {(summary.data?.methodology_notes ?? []).map((note) => (
                  <li key={note}>{note}</li>
                ))}
              </ul>
            </div>
          </InfoNote>
        </div>
      )}
    </div>
  );
}
