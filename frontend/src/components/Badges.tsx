import { ReactNode } from "react";
import { classificationTone } from "../lib/format";

export function ClassificationBadge({ value }: { value: string }) {
  return (
    <span className={`chip ${classificationTone(value)}`}>
      {value.replace(/_/g, " ")}
    </span>
  );
}

export function Tag({ children, tone = "neutral" }: { children: ReactNode; tone?: string }) {
  const tones: Record<string, string> = {
    neutral: "border-ink-600 bg-ink-850 text-slate-300",
    moss: "border-moss-600/40 bg-moss-600/10 text-moss-400",
    blue: "border-signal-blue/30 bg-signal-blue/10 text-signal-blue",
    violet: "border-signal-violet/30 bg-signal-violet/10 text-signal-violet",
    amber: "border-signal-amber/30 bg-signal-amber/10 text-signal-amber",
    red: "border-signal-red/30 bg-signal-red/10 text-signal-red",
  };
  return <span className={`chip ${tones[tone] ?? tones.neutral}`}>{children}</span>;
}

export function InferredBadge() {
  return (
    <span
      className="chip border-signal-violet/40 bg-signal-violet/10 text-signal-violet"
      title="Mechanistic bridge with no direct source citation. Requires verification."
    >
      inferred link
    </span>
  );
}
