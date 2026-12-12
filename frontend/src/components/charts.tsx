import type { AlternativeResult, HistogramBin, IndicatorResult, SensitivityItem } from "../lib/types";

function niceDomain(values: number[], pad = 0.08): [number, number] {
  let min = Math.min(...values);
  let max = Math.max(...values);
  if (!Number.isFinite(min) || !Number.isFinite(max)) return [-1, 1];
  if (min === max) {
    min -= 1;
    max += 1;
  }
  const span = max - min;
  return [min - span * pad, max + span * pad];
}

export function Histogram({
  bins,
  height = 84,
  label,
}: {
  bins: HistogramBin[];
  height?: number;
  label?: string;
}) {
  if (!bins.length) {
    return <div className="text-xs text-[var(--text-3)]">No distribution available.</div>;
  }
  const width = 260;
  const maxCount = Math.max(...bins.map((bin) => bin.count), 1);
  const barWidth = width / bins.length;
  const first = bins[0].x0;
  const last = bins[bins.length - 1].x1;
  return (
    <svg
      viewBox={`0 0 ${width} ${height + 16}`}
      className="w-full"
      role="img"
      aria-label={label ?? "Simulated distribution histogram"}
    >
      {bins.map((bin, index) => {
        const barHeight = (bin.count / maxCount) * height;
        return (
          <rect
            key={index}
            x={index * barWidth + 0.6}
            y={height - barHeight}
            width={Math.max(1, barWidth - 1.2)}
            height={barHeight}
            rx={1.4}
            fill="var(--primary)"
            opacity={0.68}
          />
        );
      })}
      <line x1={0} y1={height + 0.5} x2={width} y2={height + 0.5} stroke="var(--border)" strokeWidth={1} />
      <text x={0} y={height + 13} fontSize={8.5} fill="var(--text-3)">
        {first.toLocaleString(undefined, { maximumFractionDigits: 1 })}
      </text>
      <text x={width} y={height + 13} fontSize={8.5} textAnchor="end" fill="var(--text-3)">
        {last.toLocaleString(undefined, { maximumFractionDigits: 1 })}
      </text>
    </svg>
  );
}

export function DeltaRange({ indicator, width = 260 }: { indicator: IndicatorResult; width?: number }) {
  const [min, max] = niceDomain([indicator.delta_p05, indicator.delta_p95, 0]);
  const x = (value: number) => ((value - min) / (max - min)) * width;
  const zero = x(0);
  const left = Math.min(x(indicator.delta_median), zero);
  const right = Math.max(x(indicator.delta_median), zero);
  const good = indicator.direction_good === "higher" ? indicator.delta_median >= 0 : indicator.delta_median <= 0;
  const tone = indicator.delta_median === 0 ? "var(--text-3)" : good ? "var(--positive)" : "var(--danger)";
  return (
    <svg viewBox={`0 0 ${width} 34`} className="w-full" role="img" aria-label={`${indicator.label} range`}>
      <line x1={0} y1={17} x2={width} y2={17} stroke="var(--border)" strokeWidth={1} />
      <line x1={zero} y1={5} x2={zero} y2={29} stroke="var(--border-strong)" strokeWidth={1} />
      <line x1={x(indicator.delta_p05)} y1={17} x2={x(indicator.delta_p95)} y2={17} stroke={tone} strokeWidth={5} strokeLinecap="round" opacity={0.26} />
      <rect x={left} y={14} width={Math.max(2, right - left)} height={6} rx={3} fill={tone} opacity={0.85} />
      <circle cx={x(indicator.delta_median)} cy={17} r={3.4} fill={tone} stroke="var(--surface)" strokeWidth={1.5} />
    </svg>
  );
}

export function SensitivityBars({ items, limit = 8 }: { items: SensitivityItem[]; limit?: number }) {
  const visible = items.slice(0, limit);
  if (!visible.length) {
    return <div className="text-xs text-[var(--text-3)]">No sensitivity results.</div>;
  }
  const max = Math.max(...visible.map((item) => Math.abs(item.rank_correlation)), 0.01);
  return (
    <div className="space-y-2">
      {visible.map((item) => {
        const positive = item.rank_correlation >= 0;
        const width = (Math.abs(item.rank_correlation) / max) * 50;
        return (
          <div key={item.parameter} className="grid grid-cols-[minmax(0,1fr)_120px_44px] items-center gap-2">
            <span className="truncate text-[11px] text-[var(--text-2)]" title={item.label}>
              {item.label}
            </span>
            <div className="relative h-2 rounded-full bg-[var(--surface-3)]">
              <div
                className="absolute top-0 h-2 rounded-full"
                style={{
                  left: positive ? "50%" : `${50 - width}%`,
                  width: `${width}%`,
                  background: positive ? "var(--primary)" : "var(--warning)",
                }}
              />
              <div className="absolute left-1/2 top-[-2px] h-3 w-px bg-[var(--border-strong)]" />
            </div>
            <span className="num text-right text-[10px] text-[var(--text-3)]">
              {item.rank_correlation.toFixed(2)}
            </span>
          </div>
        );
      })}
    </div>
  );
}

export function ParetoChart({
  alternatives,
  objectives,
  height = 240,
}: {
  alternatives: AlternativeResult[];
  objectives: string[];
  height?: number;
}) {
  const keys = objectives.slice(0, 2);
  if (keys.length < 2 || !alternatives.length) {
    return <div className="text-xs text-[var(--text-3)]">At least two objectives are needed for the trade-off chart.</div>;
  }
  const width = 460;
  const padding = { left: 48, right: 16, top: 18, bottom: 40 };
  const xValues = alternatives.map((item) => item.objectives[keys[0]] ?? 0);
  const yValues = alternatives.map((item) => item.objectives[keys[1]] ?? 0);
  const [xMin, xMax] = niceDomain(xValues, 0.12);
  const [yMin, yMax] = niceDomain(yValues, 0.12);
  const px = (value: number) =>
    padding.left + ((value - xMin) / (xMax - xMin || 1)) * (width - padding.left - padding.right);
  const py = (value: number) =>
    height - padding.bottom - ((value - yMin) / (yMax - yMin || 1)) * (height - padding.top - padding.bottom);

  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="w-full"
      role="img"
      aria-label="Alternative trade-off scatter plot"
    >
      {[0, 0.25, 0.5, 0.75, 1].map((fraction) => {
        const y = padding.top + fraction * (height - padding.top - padding.bottom);
        return (
          <line
            key={fraction}
            x1={padding.left}
            y1={y}
            x2={width - padding.right}
            y2={y}
            stroke="var(--border)"
            strokeWidth={1}
            opacity={0.7}
          />
        );
      })}
      <line
        x1={padding.left}
        y1={height - padding.bottom}
        x2={width - padding.right}
        y2={height - padding.bottom}
        stroke="var(--border-strong)"
      />
      <line x1={padding.left} y1={padding.top} x2={padding.left} y2={height - padding.bottom} stroke="var(--border-strong)" />
      {alternatives.map((item) => {
        const x = px(item.objectives[keys[0]] ?? 0);
        const y = py(item.objectives[keys[1]] ?? 0);
        const pareto = item.is_pareto_efficient;
        return (
          <g key={item.key}>
            <circle
              cx={x}
              cy={y}
              r={pareto ? 6 : 4.5}
              fill={pareto ? "var(--primary)" : "var(--text-3)"}
              opacity={pareto ? 0.95 : 0.55}
              stroke="var(--surface)"
              strokeWidth={1.5}
            />
            <text
              x={x + 9}
              y={y + 3}
              fontSize={9}
              fill={pareto ? "var(--text)" : "var(--text-2)"}
            >
              {item.label.length > 26 ? `${item.label.slice(0, 24)}…` : item.label}
            </text>
          </g>
        );
      })}
      <text x={padding.left} y={height - 12} fontSize={9} textAnchor="middle" fill="var(--text-3)">
        {keys[0]}
      </text>
      <text
        x={13}
        y={height / 2}
        fontSize={9}
        textAnchor="middle"
        fill="var(--text-3)"
        transform={`rotate(-90 13 ${height / 2})`}
      >
        {keys[1]}
      </text>
    </svg>
  );
}

export function ScoreBar({ score, max = 100 }: { score: number; max?: number }) {
  const width = Math.max(1.5, Math.min(100, (score / max) * 100));
  return (
    <div className="flex items-center gap-2">
      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-[var(--surface-3)]">
        <div className="h-full rounded-full bg-[var(--primary)]" style={{ width: `${width}%` }} />
      </div>
      <span className="num text-[11px] font-medium text-[var(--text-2)]">{score.toFixed(1)}</span>
    </div>
  );
}

export function MiniBars({
  values,
  height = 30,
}: {
  values: number[];
  height?: number;
}) {
  if (!values.length) return null;
  const max = Math.max(...values.map((value) => Math.abs(value)), 1);
  return (
    <div className="flex items-end gap-0.5" style={{ height }}>
      {values.map((value, index) => (
        <span
          key={index}
          className="w-1 rounded-sm bg-[var(--primary)]"
          style={{
            height: `${Math.max(8, (Math.abs(value) / max) * 100)}%`,
            opacity: 0.35 + (index / values.length) * 0.6,
          }}
        />
      ))}
    </div>
  );
}
