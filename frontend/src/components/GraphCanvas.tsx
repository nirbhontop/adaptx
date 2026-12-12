import { useEffect, useRef, useState } from "react";
import type { GraphEdge, NodeOut } from "../lib/types";

interface GraphCanvasProps {
  nodes: NodeOut[];
  edges: GraphEdge[];
  selectedId: string | null;
  onSelect: (nodeId: string) => void;
}

interface Position {
  x: number;
  y: number;
  vx: number;
  vy: number;
}

interface GraphPalette {
  nodes: Record<string, string>;
  label: string;
  edgePositive: string;
  edgeNegative: string;
  edgeInferred: string;
  selected: string;
}

const NODE_TYPES = [
  "intervention",
  "mechanism",
  "variable",
  "ecosystem",
  "outcome",
  "population",
  "sector",
  "location",
];

function readPalette(): GraphPalette {
  const styles = getComputedStyle(document.documentElement);
  const read = (name: string, fallback: string) =>
    styles.getPropertyValue(name).trim() || fallback;
  const nodes: Record<string, string> = {};
  for (const type of NODE_TYPES) {
    nodes[type] = read(`--node-${type}`, "#5b6b7a");
  }
  nodes.default = read("--node-default", "#5b6b7a");
  return {
    nodes,
    label: read("--graph-label", "rgba(82, 93, 104, 0.9)"),
    edgePositive: read("--graph-edge-positive", "rgba(45, 106, 79, 0.34)"),
    edgeNegative: read("--graph-edge-negative", "rgba(179, 64, 47, 0.32)"),
    edgeInferred: read("--graph-edge-inferred", "rgba(109, 79, 163, 0.42)"),
    selected: read("--graph-selected", "rgba(217, 119, 6, 0.9)"),
  };
}

const TYPE_ORDER: Record<string, number> = {
  intervention: 0,
  mechanism: 1,
  variable: 2,
  ecosystem: 3,
  outcome: 4,
  population: 5,
  sector: 6,
  location: 7,
};

export default function GraphCanvas({ nodes, edges, selectedId, onSelect }: GraphCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const positionsRef = useRef<Map<string, Position>>(new Map());
  const hoverRef = useRef<string | null>(null);
  const [hoveredLabel, setHoveredLabel] = useState<string | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const context = canvas.getContext("2d");
    if (!context) return;

    let width = 0;
    let height = 0;
    let palette = readPalette();
    const pixelRatio = window.devicePixelRatio || 1;
    let frame = 0;
    let running = true;

    const themeObserver = new MutationObserver(() => {
      palette = readPalette();
    });
    themeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class"],
    });

    function resize() {
      const rect = canvas!.getBoundingClientRect();
      width = rect.width;
      height = rect.height;
      canvas!.width = Math.floor(width * pixelRatio);
      canvas!.height = Math.floor(height * pixelRatio);
      context!.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    }
    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(canvas);

    // Seed positions deterministically by node type and index.
    const positions = new Map<string, Position>();
    const nodeMap = new Map(nodes.map((node) => [node.id, node]));
    nodes.forEach((node, index) => {
      const previous = positionsRef.current.get(node.id);
      if (previous) {
        positions.set(node.id, previous);
        return;
      }
      const ring = (TYPE_ORDER[node.node_type] ?? 8) + 1;
      const angle = (index / Math.max(1, nodes.length)) * Math.PI * 2 + ring * 0.7;
      const radius = 100 + ring * 50 + (index % 5) * 16;
      positions.set(node.id, {
        x: width / 2 + Math.cos(angle) * radius,
        y: height / 2 + Math.sin(angle) * radius,
        vx: 0,
        vy: 0,
      });
    });

    const degree = new Map<string, number>();
    for (const edge of edges) {
      degree.set(edge.source, (degree.get(edge.source) ?? 0) + 1);
      degree.set(edge.target, (degree.get(edge.target) ?? 0) + 1);
    }

    const edgeList = edges.filter(
      (edge) => positions.has(edge.source) && positions.has(edge.target)
    );

    function step() {
      const entries = [...positions.entries()];
      // Repulsion
      for (let i = 0; i < entries.length; i += 1) {
        const [idA, a] = entries[i];
        for (let j = i + 1; j < entries.length; j += 1) {
          const [idB, b] = entries[j];
          let dx = a.x - b.x;
          let dy = a.y - b.y;
          const distanceSq = dx * dx + dy * dy + 0.01;
          const distance = Math.sqrt(distanceSq);
          if (distance < 0.01) {
            dx = Math.random() - 0.5;
            dy = Math.random() - 0.5;
          }
          const force = 1500 / distanceSq;
          const nx = (dx / (distance || 1)) * force;
          const ny = (dy / (distance || 1)) * force;
          a.vx += nx;
          a.vy += ny;
          b.vx -= nx;
          b.vy -= ny;
          void idA;
          void idB;
        }
        a.vx *= 0.86;
        a.vy *= 0.86;
      }
      // Springs
      for (const edge of edgeList) {
        const a = positions.get(edge.source)!;
        const b = positions.get(edge.target)!;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const distance = Math.sqrt(dx * dx + dy * dy) + 0.001;
        const target = 135;
        const force = (distance - target) * 0.012;
        const nx = (dx / distance) * force;
        const ny = (dy / distance) * force;
        a.vx += nx;
        a.vy += ny;
        b.vx -= nx;
        b.vy -= ny;
      }
      // Gravity and integration
      for (const [, position] of positions) {
        position.vx += (width / 2 - position.x) * 0.0011;
        position.vy += (height / 2 - position.y) * 0.0011;
        const speed = Math.hypot(position.vx, position.vy);
        if (speed > 6) {
          position.vx = (position.vx / speed) * 6;
          position.vy = (position.vy / speed) * 6;
        }
        position.x += position.vx;
        position.y += position.vy;
        position.x = Math.max(28, Math.min(width - 28, position.x));
        position.y = Math.max(28, Math.min(height - 28, position.y));
      }
      positionsRef.current = positions;
    }

    function draw() {
      if (!running) return;
      context!.clearRect(0, 0, width, height);

      // Edges
      for (const edge of edgeList) {
        const a = positions.get(edge.source)!;
        const b = positions.get(edge.target)!;
        context!.beginPath();
        context!.moveTo(a.x, a.y);
        context!.lineTo(b.x, b.y);
        if (edge.is_inferred) {
          context!.setLineDash([4, 4]);
          context!.strokeStyle = palette.edgeInferred;
        } else {
          context!.setLineDash([]);
          context!.strokeStyle = edge.polarity < 0 ? palette.edgeNegative : palette.edgePositive;
        }
        context!.lineWidth = 0.6 + edge.confidence * 1.1;
        context!.stroke();
      }
      context!.setLineDash([]);

      // Nodes
      for (const node of nodes) {
        const position = positions.get(node.id);
        if (!position) continue;
        const baseRadius = 4 + Math.min(9, (degree.get(node.id) ?? 0) * 1.1);
        const radius = node.id === hoverRef.current || node.id === selectedId ? baseRadius + 3 : baseRadius;
        const color = palette.nodes[node.node_type] ?? palette.nodes.default;
        if (node.id === selectedId) {
          context!.beginPath();
          context!.arc(position.x, position.y, radius + 6, 0, Math.PI * 2);
          context!.strokeStyle = palette.selected;
          context!.lineWidth = 1.4;
          context!.stroke();
        }
        context!.beginPath();
        context!.arc(position.x, position.y, radius, 0, Math.PI * 2);
        context!.fillStyle = color;
        context!.globalAlpha = node.is_adverse ? 0.95 : 0.82;
        context!.fill();
        context!.globalAlpha = 1;

        const showLabel =
          node.id === hoverRef.current ||
          node.id === selectedId ||
          node.node_type === "intervention";
        if (showLabel) {
          context!.font = "9px 'JetBrains Mono', monospace";
          context!.fillStyle = palette.label;
          context!.textAlign = "center";
          const label =
            node.label.length > 30 ? `${node.label.slice(0, 28)}…` : node.label;
          context!.fillText(label, position.x, position.y + radius + 11);
        }
      }

      frame = requestAnimationFrame(draw);
    }

    step();
    frame = requestAnimationFrame(draw);
    const warmup = window.setInterval(() => {
      for (let i = 0; i < 6; i += 1) step();
    }, 30);
    const stopWarmup = window.setTimeout(() => window.clearInterval(warmup), 2600);

    function pointer(event: MouseEvent) {
      const rect = canvas!.getBoundingClientRect();
      const x = event.clientX - rect.left;
      const y = event.clientY - rect.top;
      let closest: string | null = null;
      let closestDistance = 16;
      for (const [id, position] of positions) {
        const distance = Math.hypot(position.x - x, position.y - y);
        if (distance < closestDistance) {
          closestDistance = distance;
          closest = id;
        }
      }
      hoverRef.current = closest;
      canvas!.style.cursor = closest ? "pointer" : "grab";
      setHoveredLabel(closest ? nodeMap.get(closest)?.label ?? null : null);
      return closest;
    }

    function handleClick(event: MouseEvent) {
      const id = pointer(event);
      if (id) onSelect(id);
    }

    canvas.addEventListener("mousemove", pointer);
    canvas.addEventListener("click", handleClick);
    canvas.addEventListener("mouseleave", () => {
      hoverRef.current = null;
      setHoveredLabel(null);
    });

    return () => {
      running = false;
      cancelAnimationFrame(frame);
      window.clearInterval(warmup);
      window.clearTimeout(stopWarmup);
      observer.disconnect();
      themeObserver.disconnect();
      canvas.removeEventListener("mousemove", pointer);
      canvas.removeEventListener("click", handleClick);
    };
  }, [nodes, edges, selectedId, onSelect]);

  return (
    <div className="relative h-[600px] w-full overflow-hidden rounded-xl border border-[var(--border-hairline)] bg-[var(--graph-canvas)]">
      <canvas ref={canvasRef} className="h-full w-full" />
      <div className="graph-overlay pointer-events-none absolute left-3 top-3 rounded-md px-2.5 py-2">
        <div className="font-mono text-[9px] uppercase tracking-wider text-[var(--text-muted)]">
          {nodes.length} nodes · {edges.length} edges
        </div>
        <div className="mt-1 space-y-0.5">
          {["intervention", "mechanism", "outcome", "ecosystem"].map((type) => (
            <div
              key={type}
              className="flex items-center gap-1.5 text-[9px] text-[var(--text-muted)]"
            >
              <span
                className="h-1.5 w-1.5 rounded-full"
                style={{ background: `var(--node-${type})` }}
              />
              {type}
            </div>
          ))}
          <div className="flex items-center gap-1.5 text-[9px] text-[var(--text-muted)]">
            <span className="h-px w-3 border-t border-dashed border-signal-violet" />
            inferred edge
          </div>
        </div>
      </div>
      {hoveredLabel ? (
        <div className="graph-overlay pointer-events-none absolute bottom-3 left-3 max-w-sm rounded-md px-2.5 py-1.5 text-[10px] text-[var(--text-secondary)]">
          {hoveredLabel}
        </div>
      ) : null}
    </div>
  );
}
