import { Icon } from "../components/Icons";
import {
  Badge,
  InfoNote,
  PageHeader,
  Panel,
  SectionHeading,
  StatTile,
} from "../components/ui";
import { api } from "../lib/api";
import { useApi, useDocumentTitle } from "../lib/hooks";
import { formatNumber } from "../lib/format";

const PIPELINE = [
  {
    title: "Intervention intake",
    body: "A plain-language description is parsed into structured fields: intervention type, location, horizon, intended benefits and affected populations. An optional OpenAI-compatible model may assist; every field is editable and the review step is mandatory before persistence.",
  },
  {
    title: "Bounded pathway discovery",
    body: "The engine walks the causal graph from the matched intervention node. Paths of 2–5 hops that terminate at adverse nodes are enumerated, capped at 40 candidates, scored, deduplicated and stored. The search is deterministic for a fixed graph.",
  },
  {
    title: "Evidence-linked scoring",
    body: "Each pathway is scored from edge evidence quality, relationship confidence, mechanistic plausibility, spatial and temporal compatibility, contradiction adjustments and an inferred-edge penalty. Every factor is stored alongside the pathway.",
  },
  {
    title: "Risk screening",
    body: "The screening index is 0.65 × strongest pathway index + 0.35 × share of pathways with documented support. The level is a band on that index. It ranks concern in this graph; it is not a probability or expected loss.",
  },
  {
    title: "Scenario stress testing",
    body: "Seeded Monte Carlo draws sample triangular parameter ranges for the intervention family, apply deterministic indicator formulas, and report intervention-minus-baseline medians with p05–p95 intervals. Identical inputs and seed reproduce identical output.",
  },
  {
    title: "Alternative comparison",
    body: "Two to eight design alternatives are scored on shared objectives. The Pareto set contains alternatives that no other option dominates on every objective under the demo ranges. Caveats are stored with each result.",
  },
  {
    title: "Report assembly",
    body: "Reports are assembled live from the database: analysis metadata, risk summary, ranked pathways, cited evidence, latest scenario and latest comparison. PDF export uses the browser print pipeline, so no server-side rendering dependency is required.",
  },
];

const LIMITS = [
  "Graph relationships are curated from abstracts and are not expert-validated for any site.",
  "Inferred bridges are explicit placeholders that require local verification; they are marked as inferred everywhere they appear.",
  "Absence of an adverse pathway is not evidence of safety: the search is bounded and the graph is incomplete.",
  "Scenario parameter ranges are demo estimates assembled from literature directions, not local measurements.",
  "Monte Carlo draws are independent; real biophysical variables are correlated.",
  "Indicators are simple deterministic formulas, not a calibrated ecosystem, hydrological or geotechnical model.",
  "The horizon is treated as one endpoint; interannual climate variability is not simulated.",
  "Budget, duration and target population are user-supplied metadata and never enter scoring or simulation.",
  "Scores are ranking indices, not probabilities. They must not be read as expected damage or investment risk.",
];

export default function Methods() {
  useDocumentTitle("Methods");
  const status = useApi(() => api.systemStatus(), []);

  return (
    <div>
      <PageHeader
        eyebrow="Methods and integrity"
        title="How ADAPT-X works"
        description="An evidence-linked screening workbench for climate adaptation proposals in Nepal. This page documents exactly what each stage computes, what the numbers mean, and where the system stops."
      />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <div className="space-y-4">
          <Panel>
            <SectionHeading
              title="Design position"
              hint="Decision support, not decision automation"
            />
            <p className="text-[12px] leading-relaxed text-[var(--text-2)]">
              ADAPT-X assembles candidate causal chains from documented evidence, labels every
              inferred step, and stress-tests design alternatives with transparent, seeded
              calculations. It exists to surface consequences that a proposal narrative tends to
              omit, and to make the evidence behind each claim inspectable. It does not rank
              proposals for funding, predict realised outcomes, or replace environmental impact
              assessment, hydrological modelling or expert review.
            </p>
            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              <div className="rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2.5">
                <div className="eyebrow mb-1">In scope</div>
                <p className="text-[10.5px] leading-relaxed text-[var(--text-2)]">
                  Evidence-linked adverse pathways, screening risk indices, scenario ranges,
                  alternative trade-offs and traceable reports.
                </p>
              </div>
              <div className="rounded-md border border-[var(--border)] bg-[var(--surface-2)] px-3 py-2.5">
                <div className="eyebrow mb-1">Out of scope</div>
                <p className="text-[10.5px] leading-relaxed text-[var(--text-2)]">
                  Probability of harm, cost–benefit appraisal, legal compliance, procurement
                  decisions and site-specific engineering design.
                </p>
              </div>
            </div>
          </Panel>

          <Panel>
            <SectionHeading title="Pipeline" hint="Every stage is persisted and inspectable" />
            <ol className="space-y-3">
              {PIPELINE.map((step, index) => (
                <li key={step.title} className="flex gap-3">
                  <span className="num mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-[var(--primary-border)] bg-[var(--primary-soft)] text-[10px] font-semibold text-[var(--primary)]">
                    {index + 1}
                  </span>
                  <div>
                    <h3 className="text-[12px] font-semibold">{step.title}</h3>
                    <p className="mt-0.5 text-[11px] leading-relaxed text-[var(--text-2)]">
                      {step.body}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
          </Panel>

          <Panel>
            <SectionHeading
              title="Pathway scoring"
              hint="Multiplicative factors, stored per pathway"
            />
            <div className="overflow-x-auto">
              <table className="table-base">
                <thead>
                  <tr>
                    <th>Factor</th>
                    <th>What it captures</th>
                    <th>Source</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td className="text-[11px]">Evidence quality</td>
                    <td className="text-[10.5px] text-[var(--text-2)]">
                      Strength of the weakest documented link
                    </td>
                    <td className="text-[10px] text-[var(--text-3)]">Edge evidence class</td>
                  </tr>
                  <tr>
                    <td className="text-[11px]">Relationship confidence</td>
                    <td className="text-[10.5px] text-[var(--text-2)]">
                      Geometric mean of edge confidence values
                    </td>
                    <td className="text-[10px] text-[var(--text-3)]">Curated edge metadata</td>
                  </tr>
                  <tr>
                    <td className="text-[11px]">Mechanistic plausibility</td>
                    <td className="text-[10.5px] text-[var(--text-2)]">
                      Whether each step has a stated mechanism
                    </td>
                    <td className="text-[10px] text-[var(--text-3)]">Relation type</td>
                  </tr>
                  <tr>
                    <td className="text-[11px]">Spatial compatibility</td>
                    <td className="text-[10.5px] text-[var(--text-2)]">
                      Overlap between analysis and edge geography
                    </td>
                    <td className="text-[10px] text-[var(--text-3)]">Geo scope fields</td>
                  </tr>
                  <tr>
                    <td className="text-[11px]">Temporal compatibility</td>
                    <td className="text-[10.5px] text-[var(--text-2)]">
                      Whether edge lags fit the assessment horizon
                    </td>
                    <td className="text-[10px] text-[var(--text-3)]">Time lag fields</td>
                  </tr>
                  <tr>
                    <td className="text-[11px]">Contradiction adjustment</td>
                    <td className="text-[10.5px] text-[var(--text-2)]">
                      Penalty where counterevidence is attached
                    </td>
                    <td className="text-[10px] text-[var(--text-3)]">Edge counterevidence</td>
                  </tr>
                  <tr>
                    <td className="text-[11px]">Inferred-edge penalty</td>
                    <td className="text-[10.5px] text-[var(--text-2)]">
                      Discounts chains that rely on labelled bridges
                    </td>
                    <td className="text-[10px] text-[var(--text-3)]">Edge is_inferred</td>
                  </tr>
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-[10.5px] leading-relaxed text-[var(--text-3)]">
              The composite index is the product of the factors × 100, so one weak link lowers the
              whole chain. Classification uses thresholds on evidence quality, confidence, unsupported
              links, spatial and temporal compatibility, and contradiction adjustment. Stored labels
              are: directly supported, indirectly supported, partially supported, hypothesis requiring
              verification, contradicted by available evidence, insufficient evidence.
            </p>
          </Panel>

          <Panel>
            <SectionHeading
              title="Scenario engine"
              hint="Seeded, transparent and deliberately simple"
            />
            <p className="text-[11.5px] leading-relaxed text-[var(--text-2)]">
              Each intervention family defines a set of uncertain parameters with triangular ranges
              and a deterministic indicator function. Draws are independent within a run, generated
              with NumPy from the supplied seed. An area scaling factor between 0.85 and 1.10 is
              applied to per-hectare outcomes. The baseline is current land use with zero net change,
              so every indicator delta is attributed to the design, not to climate trends. Histograms,
              sampled parameter ranges and Spearman rank correlations against the weighted composite
              are returned with each run and persisted for history.
            </p>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {[
                "triangular distributions",
                "independent draws",
                "seeded reproducibility",
                "p05 / median / p95",
                "demo ranges",
                "no calibration",
              ].map((tag) => (
                <Badge key={tag} tone="neutral">
                  {tag}
                </Badge>
              ))}
            </div>
          </Panel>

          <Panel>
            <SectionHeading title="Known limitations" hint="Read before using any output" />
            <ul className="space-y-2">
              {LIMITS.map((item, index) => (
                <li
                  key={index}
                  className="flex gap-2 text-[11px] leading-relaxed text-[var(--text-2)]"
                >
                  <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--warning)]" />
                  {item}
                </li>
              ))}
            </ul>
          </Panel>
        </div>

        <div className="space-y-4">
          <Panel>
            <SectionHeading title="Runtime status" hint="Live from the API" />
            {status.loading ? (
              <p className="text-xs text-[var(--text-3)]">Reading system status…</p>
            ) : status.error || !status.data ? (
              <p className="text-xs text-[var(--text-3)]">
                Status endpoint unavailable. The workspace may still be running locally.
              </p>
            ) : (
              <>
                <div className="grid grid-cols-2 gap-2.5">
                  <StatTile label="Version" value={status.data.version} />
                  <StatTile
                    label="AI extraction"
                    value={status.data.llm_mode === "provider" ? "Provider" : "Local"}
                    hint={status.data.llm_model ?? "Deterministic fallback"}
                  />
                  <StatTile label="Documents" value={formatNumber(status.data.document_count)} />
                  <StatTile
                    label="Graph links"
                    value={formatNumber(status.data.relationship_count)}
                  />
                  <StatTile label="Pathways" value={formatNumber(status.data.pathway_count)} />
                  <StatTile
                    label="Inferred edges"
                    value={formatNumber(status.data.inferred_edge_count)}
                    hint="Labelled bridges"
                  />
                </div>
                <div className="mt-3 space-y-1.5 border-t border-[var(--border)] pt-3 text-[10.5px] text-[var(--text-3)]">
                  <div className="flex justify-between gap-2">
                    <span>Environment</span>
                    <span className="num text-[var(--text-2)]">{status.data.environment}</span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span>Embedding</span>
                    <span className="num text-[var(--text-2)]">
                      {status.data.embedding_mode} · {status.data.embedding_model}
                    </span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span>Database</span>
                    <span className="num text-[var(--text-2)]">{status.data.database}</span>
                  </div>
                  <div className="flex justify-between gap-2">
                    <span>Demo data</span>
                    <span className="num text-[var(--text-2)]">
                      {status.data.demo_data_enabled ? "Enabled" : "Disabled"}
                    </span>
                  </div>
                </div>
              </>
            )}
          </Panel>

          <Panel>
            <SectionHeading title="AI role" hint="Assistance at intake only" />
            <p className="text-[11px] leading-relaxed text-[var(--text-2)]">
              Extraction is the only stage that may call a language model. Providers must be
              OpenAI-compatible and are configured exclusively through environment variables. If no
              provider is configured, deterministic local extraction runs and every page remains
              functional. The model never performs pathway scoring, simulation arithmetic, risk
              aggregation, comparison or report assembly — those are deterministic Python services.
            </p>
          </Panel>

          <Panel>
            <SectionHeading title="Data provenance" hint="What is real and what is demo" />
            <ul className="space-y-2 text-[10.5px] leading-relaxed text-[var(--text-2)]">
              <li className="flex gap-2">
                <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--positive)]" />
                Bibliographic metadata and abstracts for demo records are real published sources,
                including a subset imported from OpenAlex.
              </li>
              <li className="flex gap-2">
                <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--warning)]" />
                Graph relationships are curated demo links at abstract level, with explicit inferred
                bridges for drainage and road cases. Demo records are tagged throughout the interface.
              </li>
              <li className="flex gap-2">
                <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-[var(--info)]" />
                Assessments, pathway reviews, scenario runs and comparisons created in the workspace
                are real persisted records in the local SQLite database.
              </li>
            </ul>
          </Panel>

          <Panel>
            <SectionHeading title="Nepal case coverage" />
            <p className="text-[10.5px] leading-relaxed text-[var(--text-2)]">
              Demo assessments cover Terai flood adaptation, Kathmandu Valley drainage, Himalayan
              road development, middle-hills forest restoration and Karnali hydropower. All five carry
              real coordinates and appear on the district map. District boundaries use a simplified
              national GeoJSON dataset rendered locally without external tile services.
            </p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {["Terai flood", "Kathmandu drainage", "Himalayan roads"].map((tag) => (
                <Badge key={tag} tone="primary">
                  {tag}
                </Badge>
              ))}
            </div>
          </Panel>

          <InfoNote tone="neutral">
            <strong className="font-semibold">Reproducibility.</strong> Scenario runs are seeded and
            pathway discovery is deterministic for a fixed graph. The graph version is stored so demo
            data can be re-seeded idempotently without duplicating records. The method is documented;
            conclusions remain bounded by the evidence shown.
          </InfoNote>

          <div className="flex items-center gap-2 text-[10px] text-[var(--text-3)]">
            <Icon name="info" size={12} />
            ADAPT-X 1.0.0 · Nepal adaptation stress tester · local-first
          </div>
        </div>
      </div>
    </div>
  );
}
