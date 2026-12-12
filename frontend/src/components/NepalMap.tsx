import { useMemo, useRef, useState } from "react";
import nepal from "../assets/nepal-districts.json";

interface GeoFeature {
  properties: { name: string };
  geometry: { type: string; coordinates: number[][][][] };
}

const features = (nepal as { features: GeoFeature[] }).features;

const VIEW_W = 640;
const VIEW_H = 360;
const PAD = 18;

const allPoints = features.flatMap((feature) =>
  feature.geometry.coordinates.flatMap((polygon) => polygon.flat()),
);
const lonMin = Math.min(...allPoints.map((point) => point[0]));
const lonMax = Math.max(...allPoints.map((point) => point[0]));
const latMin = Math.min(...allPoints.map((point) => point[1]));
const latMax = Math.max(...allPoints.map((point) => point[1]));
const cosMid = Math.cos((((latMin + latMax) / 2) * Math.PI) / 180);
const worldW = (lonMax - lonMin) * cosMid;
const worldH = latMax - latMin;
const scale = Math.min((VIEW_W - PAD * 2) / worldW, (VIEW_H - PAD * 2) / worldH);
const mapW = worldW * scale;
const mapH = worldH * scale;
const offsetX = (VIEW_W - mapW) / 2;
const offsetY = (VIEW_H - mapH) / 2;

function project(lon: number, lat: number): [number, number] {
  return [
    offsetX + (lon - lonMin) * cosMid * scale,
    offsetY + (latMax - lat) * scale,
  ];
}

function unproject(x: number, y: number): [number, number] {
  const lon = lonMin + (x - offsetX) / (cosMid * scale);
  const lat = latMax - (y - offsetY) / scale;
  return [lon, lat];
}

const districtPaths = features.map((feature) => {
  const d = feature.geometry.coordinates
    .flatMap((polygon) => polygon)
    .map((ring) => {
      const parts = ring.map(([lon, lat], index) => {
        const [x, y] = project(lon, lat);
        return `${index === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`;
      });
      return `${parts.join("")}Z`;
    })
    .join("");
  return { name: feature.properties.name, d };
});

export type MapTone = "primary" | "green" | "amber" | "red" | "neutral";

export interface MapSite {
  id: string;
  name: string;
  lat: number;
  lon: number;
  theme?: string;
  tone?: MapTone;
  analysisId?: string | null;
}

interface NepalMapProps {
  sites?: MapSite[];
  selectedId?: string | null;
  onSelect?: (site: MapSite) => void;
  onPick?: (lat: number, lon: number) => void;
  picked?: { lat: number; lon: number } | null;
  alwaysLabels?: boolean;
  height?: number;
  className?: string;
}

const TONE_COLORS: Record<MapTone, string> = {
  primary: "var(--primary)",
  green: "var(--positive)",
  amber: "var(--warning)",
  red: "var(--danger)",
  neutral: "var(--text-2)",
};

export default function NepalMap({
  sites = [],
  selectedId = null,
  onSelect,
  onPick,
  picked = null,
  alwaysLabels = false,
  height = 340,
  className = "",
}: NepalMapProps) {
  const svgRef = useRef<SVGSVGElement>(null);
  const [hovered, setHovered] = useState<string | null>(null);

  const markers = useMemo(() => {
    const items = sites.map((site) => {
      const [x, y] = project(site.lon, site.lat);
      return { ...site, x, y };
    });
    if (picked) {
      const [x, y] = project(picked.lon, picked.lat);
      items.push({
        id: "picked",
        name: "Selected location",
        lat: picked.lat,
        lon: picked.lon,
        theme: `${picked.lat.toFixed(4)}, ${picked.lon.toFixed(4)}`,
        tone: "primary",
        analysisId: null,
        x,
        y,
      });
    }
    return items;
  }, [sites, picked]);

  function handleClick(event: React.MouseEvent<SVGSVGElement>) {
    if (!onPick || !svgRef.current) return;
    const point = svgRef.current.createSVGPoint();
    point.x = event.clientX;
    point.y = event.clientY;
    const matrix = svgRef.current.getScreenCTM();
    if (!matrix) return;
    const local = point.matrixTransform(matrix.inverse());
    const [lon, lat] = unproject(local.x, local.y);
    if (lon < lonMin || lon > lonMax || lat < latMin || lat > latMax) return;
    onPick(Number(lat.toFixed(5)), Number(lon.toFixed(5)));
  }

  return (
    <div
      className={`relative overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface-2)] ${className}`}
      style={{ height }}
    >
      <svg
        ref={svgRef}
        viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
        className={`h-full w-full ${onPick ? "cursor-crosshair" : ""}`}
        role="img"
        aria-label="Map of Nepal districts with assessment sites"
        onClick={handleClick}
      >
        <rect x={0} y={0} width={VIEW_W} height={VIEW_H} fill="var(--surface-2)" />
        <g>
          {districtPaths.map((district) => (
            <path
              key={district.name}
              d={district.d}
              fill="var(--map-land)"
              stroke="var(--map-border)"
              strokeWidth={0.55}
            >
              <title>{district.name}</title>
            </path>
          ))}
        </g>

        {markers.map((marker) => {
          const active = selectedId === marker.id || hovered === marker.id;
          const color = TONE_COLORS[marker.tone ?? "primary"];
          const showLabel = alwaysLabels || active;
          return (
            <g
              key={marker.id}
              onMouseEnter={() => setHovered(marker.id)}
              onMouseLeave={() => setHovered(null)}
              onClick={(event) => {
                if (marker.id === "picked") return;
                event.stopPropagation();
                onSelect?.(marker);
              }}
              style={{ cursor: onSelect && marker.id !== "picked" ? "pointer" : "default" }}
            >
              <circle cx={marker.x} cy={marker.y} r={active ? 10 : 8} fill={color} opacity={0.16} />
              <circle
                cx={marker.x}
                cy={marker.y}
                r={active ? 5 : 4}
                fill={color}
                stroke="var(--surface)"
                strokeWidth={1.5}
              />
              {showLabel ? (
                <g pointerEvents="none">
                  <rect
                    x={marker.x + 8}
                    y={marker.y - 18}
                    width={Math.min(180, marker.name.length * 5.6 + 12)}
                    height={17}
                    rx={3}
                    fill="var(--surface)"
                    stroke="var(--border)"
                    opacity={0.96}
                  />
                  <text x={marker.x + 14} y={marker.y - 6} fontSize={9.5} fill="var(--text)">
                    {marker.name.length > 28 ? `${marker.name.slice(0, 26)}…` : marker.name}
                  </text>
                </g>
              ) : null}
              <title>{`${marker.name}${marker.theme ? ` — ${marker.theme}` : ""}`}</title>
            </g>
          );
        })}

        <g pointerEvents="none">
          <text x={VIEW_W - 14} y={20} fontSize={9} textAnchor="end" fill="var(--text-3)">
            N ↑
          </text>
          <text x={14} y={VIEW_H - 10} fontSize={8.5} fill="var(--text-3)">
            80.0°E – 88.2°E · 26.4°N – 30.4°N
          </text>
        </g>
      </svg>
      {onPick ? (
        <div className="pointer-events-none absolute left-2 top-2 rounded bg-[var(--surface)] px-2 py-1 text-[10px] text-[var(--text-2)] shadow-sm">
          Click anywhere in Nepal to set the assessment location
        </div>
      ) : null}
    </div>
  );
}
