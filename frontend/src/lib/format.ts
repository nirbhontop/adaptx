export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function titleCase(value: string): string {
  return value
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

export function classificationTone(classification: string): string {
  switch (classification) {
    case "directly_supported":
      return "border-signal-green/40 bg-signal-green/10 text-signal-green";
    case "indirectly_supported":
      return "border-signal-blue/40 bg-signal-blue/10 text-signal-blue";
    case "partially_supported":
      return "border-signal-amber/40 bg-signal-amber/10 text-signal-amber";
    case "hypothesis_requiring_verification":
      return "border-signal-violet/40 bg-signal-violet/10 text-signal-violet";
    case "contradicted_by_evidence":
      return "border-signal-red/40 bg-signal-red/10 text-signal-red";
    default:
      return "border-ink-600 bg-ink-800 text-slate-300";
  }
}

export function nodeTypeTone(nodeType: string): string {
  switch (nodeType) {
    case "intervention":
      return "#7cc4a2";
    case "variable":
      return "#69a6d8";
    case "mechanism":
      return "#a794e0";
    case "outcome":
      return "#d97b7b";
    case "ecosystem":
      return "#5fa887";
    case "population":
      return "#e0b25f";
    case "location":
      return "#8aa0b4";
    case "sector":
      return "#c58fb0";
    default:
      return "#9aa7b4";
  }
}

export function signed(value: number, digits = 1): string {
  if (value === 0) return "0";
  return `${value > 0 ? "+" : ""}${value.toFixed(digits)}`;
}
