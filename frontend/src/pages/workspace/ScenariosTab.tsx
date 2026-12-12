import { ScenarioWorkbench } from "../../components/ScenarioWorkbench";
import { SectionHeading } from "../../components/ui";
import type { WorkspaceBundle } from "./types";

export function ScenariosTab({
  data,
  onChanged,
}: {
  data: WorkspaceBundle;
  onChanged: () => void;
}) {
  if (!data.alternatives) {
    return (
      <section className="panel">
        <SectionHeading
          title="Scenario laboratory unavailable"
          hint="No simulation family is attached to this assessment yet"
        />
        <p className="text-[12px] leading-relaxed text-[var(--text-2)]">
          Confirm the intervention category in the assessment review panel before
          running scenarios. The scenario engine requires a supported intervention
          family and never substitutes a different one.
        </p>
        <p className="mt-2 text-[11px] text-[var(--text-3)]">
          Current category: {data.analysis.intervention_type.replace(/_/g, " ")} · status:{" "}
          {data.analysis.status.replace(/_/g, " ")}.
        </p>
      </section>
    );
  }
  return (
    <ScenarioWorkbench
      analysis={data.analysis}
      alternatives={data.alternatives}
      scenarios={data.scenarios}
      comparisons={data.comparisons}
      onChanged={onChanged}
    />
  );
}
