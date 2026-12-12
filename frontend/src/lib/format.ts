const CLASSIFICATION_LABELS: Record<string, string> = {
  directly_supported: "Directly supported",
  indirectly_supported: "Indirectly supported",
  partially_supported: "Partially supported",
  hypothesis_requiring_verification: "Requires verification",
  contradicted_by_evidence: "Contradicted by evidence",
  insufficient_evidence: "Insufficient evidence",
};

const CLASSIFICATION_TONES: Record<string, "green" | "amber" | "red" | "neutral" | "blue"> = {
  directly_supported: "green",
  indirectly_supported: "green",
  partially_supported: "amber",
  hypothesis_requiring_verification: "amber",
  contradicted_by_evidence: "red",
  insufficient_evidence: "neutral",
};

const RISK_TONES: Record<string, "green" | "amber" | "red" | "neutral"> = {
  low: "green",
  moderate: "amber",
  high: "red",
  critical: "red",
};

const CATEGORY_LABELS: Record<string, string> = {
  forest: "Forest & watershed",
  flood: "Flood protection",
  urban: "Urban drainage & cooling",
  roads: "Road infrastructure",
  hydro: "Hydropower",
  agriculture: "Agricultural adaptation",
  wetland: "Wetland restoration",
  solar: "Solar energy",
  restoration: "Land & soil restoration",
  wastewater: "Wastewater treatment",
  unclassified: "Unclassified",
};

const INTERVENTION_LABELS: Record<string, string> = {
  afforestation_reforestation: "Forest restoration",
  forest_restoration: "Forest restoration",
  hydropower: "Hydropower",
  flood_protection: "Flood protection",
  flood_adaptation: "Flood adaptation",
  urban_drainage: "Urban drainage",
  urban_cooling: "Urban cooling",
  road_development: "Road development",
  agricultural_adaptation: "Agricultural adaptation",
  wetland_restoration: "Wetland restoration",
  solar_energy: "Solar energy",
  land_restoration: "Land restoration",
  soil_remediation: "Soil remediation",
  industrial_pollution_remediation: "Industrial pollution remediation",
  ecological_restoration: "Ecological restoration",
  wastewater_treatment: "Wastewater treatment",
  unclassified: "Unclassified",
};

const INTERVENTION_CATEGORY: Record<string, string> = {
  afforestation_reforestation: "forest",
  forest_restoration: "forest",
  hydropower: "hydro",
  flood_protection: "flood",
  flood_adaptation: "flood",
  urban_drainage: "urban",
  urban_cooling: "urban",
  road_development: "roads",
  agricultural_adaptation: "agriculture",
  wetland_restoration: "wetland",
  solar_energy: "solar",
  land_restoration: "restoration",
  soil_remediation: "restoration",
  industrial_pollution_remediation: "restoration",
  ecological_restoration: "restoration",
  wastewater_treatment: "wastewater",
};

export const INTERVENTION_OPTIONS = [
  { value: "afforestation_reforestation", label: "Forest restoration / afforestation" },
  { value: "land_restoration", label: "Land restoration" },
  { value: "soil_remediation", label: "Soil remediation" },
  { value: "industrial_pollution_remediation", label: "Industrial pollution remediation" },
  { value: "ecological_restoration", label: "Ecological restoration" },
  { value: "wetland_restoration", label: "Wetland restoration" },
  { value: "flood_protection", label: "Flood protection infrastructure" },
  { value: "urban_drainage", label: "Urban drainage & stormwater" },
  { value: "urban_cooling", label: "Urban cooling & green space" },
  { value: "wastewater_treatment", label: "Wastewater treatment" },
  { value: "road_development", label: "Road / transport infrastructure" },
  { value: "hydropower", label: "Hydropower" },
  { value: "agricultural_adaptation", label: "Agricultural adaptation" },
  { value: "solar_energy", label: "Solar energy" },
  { value: "unclassified", label: "Unclassified — needs manual review" },
];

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

export function relativeTime(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  const delta = Date.now() - date.getTime();
  const minutes = Math.round(delta / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days}d ago`;
  return formatDate(value);
}

export function titleCase(value: string): string {
  return value
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

export function classificationLabel(value: string): string {
  return CLASSIFICATION_LABELS[value] ?? titleCase(value);
}

export function classificationTone(
  value: string,
): "green" | "amber" | "red" | "neutral" | "blue" {
  return CLASSIFICATION_TONES[value] ?? "neutral";
}

export function riskTone(value: string): "green" | "amber" | "red" | "neutral" {
  return RISK_TONES[value] ?? "neutral";
}

export function categoryLabel(value: string | null | undefined): string {
  if (!value) return "Unclassified";
  const category = INTERVENTION_CATEGORY[value] ?? value;
  return CATEGORY_LABELS[category] ?? titleCase(value);
}

export function interventionLabel(value: string | null | undefined): string {
  if (!value) return "Unclassified";
  return INTERVENTION_LABELS[value] ?? titleCase(value);
}

export function categoryForIntervention(value: string | null | undefined): string {
  if (!value) return "unclassified";
  return INTERVENTION_CATEGORY[value] ?? value;
}

export function formatNumber(value: number | null | undefined, digits = 0): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat(undefined, {
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  }).format(value);
}

export function compactNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return new Intl.NumberFormat(undefined, {
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(value);
}

export function formatNPR(value: number | null | undefined): string {
  if (value === null || value === undefined) return "Not set";
  if (value >= 1_000_000_000) return `NPR ${(value / 1_000_000_000).toFixed(1)}B`;
  if (value >= 1_000_000) return `NPR ${(value / 1_000_000).toFixed(1)}M`;
  if (value >= 1_000) return `NPR ${(value / 1_000).toFixed(0)}k`;
  return `NPR ${formatNumber(value)}`;
}

export function signed(value: number, digits = 1): string {
  if (value === 0) return "0";
  return `${value > 0 ? "+" : ""}${value.toFixed(digits)}`;
}

export function percent(value: number, digits = 0): string {
  return `${value.toFixed(digits)}%`;
}

export function statusLabel(value: string): string {
  const labels: Record<string, string> = {
    draft: "Draft",
    analyzed: "Analyzed",
    reviewed: "Reviewed",
    unreviewed: "Unreviewed",
    under_review: "Under review",
    expert_validated: "Expert validated",
    rejected: "Rejected",
    needs_review: "Needs category review",
    unmatched: "No category matched",
  };
  return labels[value] ?? titleCase(value);
}

export function statusTone(value: string): "green" | "amber" | "red" | "neutral" | "blue" {
  switch (value) {
    case "analyzed":
    case "expert_validated":
      return "green";
    case "under_review":
      return "amber";
    case "rejected":
      return "red";
    case "draft":
    case "unreviewed":
      return "neutral";
    default:
      return "neutral";
  }
}

export function directionIsGood(delta: number, directionGood: string): boolean {
  if (delta === 0) return true;
  if (directionGood === "higher") return delta > 0;
  return delta < 0;
}

export function objectiveDirection(value: number): "positive" | "negative" | "neutral" {
  if (value > 0) return "positive";
  if (value < 0) return "negative";
  return "neutral";
}
