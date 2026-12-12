import { useEffect, useRef, useState } from "react";
import type { GraphEdge, NodeOut } from "../lib/types";

interface GraphCanvasProps {
  nodes: NodeOut[];
  edges: GraphEdge[];
  selectedId: string | null;
  onSelect: (nodeId: string) => void;
  height?: number;
  className?: string;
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
  halo: string;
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
    nodes[type] = read(`--node-${type}`, "#7a857e");
  }
  nodes.default = read("--node-default", "#7a857e");
  return {
    nodes,
    label: read("--graph-label", "rgba(49, 61, 53, 0.9)"),
    edgePositive: read("--graph-edge-positive", "rgba(30, 91, 67, 0.3)"),
    edgeNegative: read("--graph-edge-negative", "rgba(179, 57, 47, 0.28)"),
    edgeInferred: read("--graph-edge-inferred", "rgba(122, 90, 114, 0.45)"),
    selected: read("--graph-selected", "#9a6700"),
    halo: read("--graph-halo", "rgba(255,255,255,0.9)"),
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

export default function GraphCanvas({
  nodes,
  edges,
  selectedId,
  onSelect,
  height = 560,
  className = "",
}: GraphCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const positionsRef = useRef<Map<string, Position>>(new Map());
  const hoverRef = useRef<string | null>(null);
  const selectedRef = useRef<string | null>(selectedId);
  const drawRef = useRef<(() => void) | null>(null);
  const [hoveredLabel, setHoveredLabel] = useState<string | null>(null);

  useEffect(() => {
    selectedRef.current = selectedId;
    drawRef.current?.();
  }, [selectedId]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const context = canvas.getContext("2d");
    if (!context) return;

    let width = 0;
    let heightPx = 0;
    let palette = readPalette();
    const pixelRatio = Math.min(window.devicePixelRatio || 1, 2);
    let frame = 0;
    let running = true;

    const themeObserver = new MutationObserver(() => {
      palette = readPalette();
      drawRef.current?.();
    });
    themeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["class"],
    });

    function resize() {
      const rect = canvas!.getBoundingClientRect();
      width = rect.width;
      heightPx = rect.height;
      canvas!.width = Math.floor(width * pixelRatio);
      canvas!.height = Math.floor(heightPx * pixelRatio);
      context!.setTransform(pixelRatio, 0, 0, pixelRatio, 0, 0);
    }
    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(canvas);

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
      const radius = 80 + ring * 42 + (index % 5) * 14;
      positions.set(node.id, {
        x: width / 2 + Math.cos(angle) * radius,
        y: heightPx / 2 + Math.sin(angle) * radius,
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
      (edge) => positions.has(edge.source) && positions.has(edge.target),
    );

    function step() {
      const entries = [...positions.entries()];
      for (let i = 0; i < entries.length; i += 1) {
        const a = entries[i][1];
        for (let j = i + 1; j < entries.length; j += 1) {
          const b = entries[j][1];
          let dx = a.x - b.x;
          let dy = a.y - b.y;
          const distanceSq = dx * dx + dy * dy + 0.01;
          const distance = Math.sqrt(distanceSq);
          if (distance < 0.01) {
            dx = (i % 2 === 0 ? 1 : -1) * 0.5;
            dy = (j % 2 === 0 ? 1 : -1) * 0.5;
          }
          const force = 1300 / distanceSq;
          const nx = (dx / (distance || 1)) * force;
          const ny = (dy / (distance || 1)) * force;
          a.vx += nx;
          a.vy += ny;
          b.vx -= nx;
          b.vy -= ny;
        }
        a.vx *= 0.86;
        a.vy *= 0.86;
      }
      for (const edge of edgeList) {
        const a = positions.get(edge.source)!;
        const b = positions.get(edge.target)!;
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const distance = Math.sqrt(dx * dx + dy * dy) + 0.001;
        const target = 115;
        const force = (distance - target) * 0.014;
        const nx = (dx / distance) * force;
        const ny = (dy / distance) * force;
        a.vx += nx;
        a.vy += ny;
        b.vx -= nx;
        b.vy -= ny;
      }
      for (const [, position] of positions) {
        position.vx += (width / 2 - position.x) * 0.0015;
        position.vy += (heightPx / 2 - position.y) * 0.0015;
        const speed = Math.hypot(position.vx, position.vy);
        if (speed > 5) {
          position.vx = (position.vx / speed) * 5;
          position.vy = (position.vy / speed) * 5;
        }
        position.x += position.vx;
        position.y += position.vy;
        position.x = Math.max(24, Math.min(width - 24, position.x));
        position.y = Math.max(24, Math.min(heightPx - 24, position.y));
      }
      positionsRef.current = positions;
    }

    function draw() {
      if (!running) return;
      context!.clearRect(0, 0, width, heightPx);

      for (const edge of edgeList) {
        const a = positions.get(edge.source)!;
        const b = positions.get(edge.target)!;
        context!.beginPath();
        context!.moveTo(a.x, a.y);
        context!.lineTo(b.x, b.y);
        if (edge.is_inferred) {
          context!.setLineDash([3, 4]);
          context!.strokeStyle = palette.edgeInferred;
        } else {
          context!.setLineDash([]);
          context!.strokeStyle =
            edge.polarity < 0 ? palette.edgeNegative : palette.edgePositive;
        }
        context!.lineWidth = 0.55 + edge.confidence * 1.05;
        context!.stroke();
      }
      context!.setLineDash([]);

      for (const node of nodes) {
        const position = positions.get(node.id);
        if (!position) continue;
        const active =
          node.id === hoverRef.current || node.id === selectedRef.current;
        const baseRadius = 3.5 + Math.min(8, (degree.get(node.id) ?? 0) * 0.95);
        const radius = active ? baseRadius + 2.5 : baseRadius;
        const color = palette.nodes[node.node_type] ?? palette.nodes.default;
        if (active) {
          context!.beginPath();
          context!.arc(position.x, position.y, radius + 5.5, 0, Math.PI * 2);
          context!.strokeStyle =
            node.id === selectedRef.current ? palette.selected : palette.halo;
          context!.lineWidth = 1.5;
          context!.stroke();
        }
        context!.beginPath();
        context!.arc(position.x, position.y, radius, 0, Math.PI * 2);
        context!.fillStyle = color;
        context!.globalAlpha = node.is_adverse ? 0.95 : 0.82;
        context!.fill();
        context!.globalAlpha = 1;

        const labelWorthy =
          active ||
          node.node_type === "intervention" ||
          (degree.get(node.id) ?? 0) >= 7;
        if (labelWorthy) {
          context!.font =
            "9.5px 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif";
          context!.textAlign = "center";
          const label =
            node.label.length > 34 ? `${node.label.slice(0, 32)}…` : node.label;
          const textWidth = context!.measureText(label).width;
          context!.fillStyle = palette.halo;
          context!.fillRect(
            position.x - textWidth / 2 - 2,
            position.y + radius + 4,
            textWidth + 4,
            11,
          );
          context!.fillStyle = palette.label;
          context!.fillText(label, position.x, position.y + radius + 12);
        }
      }
    }
    drawRef.current = draw;

    let steps = 0;
    function tick() {
      if (!running) return;
      if (steps < 110) {
        step();
        steps += 1;
        draw();
        frame = requestAnimationFrame(tick);
      } else {
        draw();
      }
    }
    tick();

    function findNode(event: MouseEvent) {
      const rect = canvas!.getBoundingClientRect();
      const x = event.clientX - rect.left;
      const y = event.clientY - rect.top;
      let closest: string | null = null;
      let closestDistance = 18;
      for (const [id, position] of positions) {
        const distance = Math.hypot(position.x - x, position.y - y);
        if (distance < closestDistance) {
          closestDistance = distance;
          closest = id;
        }
      }
      return closest;
    }

    function handleMove(event: MouseEvent) {
      const id = findNode(event);
      if (id !== hoverRef.current) {
        hoverRef.current = id;
        setHoveredLabel(id ? nodeMap.get(id)?.label ?? null : null);
        canvas!.style.cursor = id ? "pointer" : "grab";
        drawRef.current?.();
      }
    }

    function handleClick(event: MouseEvent) {
      const id = findNode(event);
      if (id) onSelect(id);
    }

    function handleLeave() {
      hoverRef.current = null;
      setHoveredLabel(null);
      drawRef.current?.();
    }

    canvas.addEventListener("mousemove", handleMove);
    canvas.addEventListener("click", handleClick);
    canvas.addEventListener("mouseleave", handleLeave);

    return () => {
      running = false;
      cancelAnimationFrame(frame);
      observer.disconnect();
      themeObserver.disconnect();
      canvas.removeEventListener("mousemove", handleMove);
      canvas.removeEventListener("click", handleClick);
      canvas.removeEventListener("mouseleave", handleLeave);
    };
  }, [nodes, edges, onSelect]);

  return (
    <div
      className={`relative overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--graph-canvas)] ${className}`}
      style={{ height }}
    >
      <canvas ref={canvasRef} className="h-full w-full" />
      <div className="pointer-events-none absolute left-3 top-3 rounded-md border border-[var(--border)] bg-[color-mix(in_srgb,var(--surface)_88%,transparent)] px-2.5 py-2">
        <div className="num text-[10px] font-medium text-[var(--text-2)]">
          {nodes.length} nodes · {edges.length} edges
        </div>
        <div className="mt-1.5 space-y-0.5">
          {["intervention", "mechanism", "variable", "outcome"].map((type) => (
            <div
              key={type}
              className="flex items-center gap-1.5 text-[9px] capitalize text-[var(--text-3)]"
            >
              <span
                className="h-1.5 w-1.5 rounded-full"
                style={{ background: `var(--node-${type})` }}
              />
              {type}
            </div>
          ))}
          <div className="flex items-center gap-1.5 text-[9px] text-[var(--text-3)]">
            <span className="w-3 border-t border-dashed border-[var(--graph-edge-inferred)]" />
            inferred edge
          </div>
        </div>
      </div>
      {hoveredLabel ? (
        <div className="pointer-events-none absolute bottom-3 left-3 max-w-sm rounded-md border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1.5 text-[11px] text-[var(--text-2)] shadow-sm">
          {hoveredLabel}
        </div>
      ) : null}
    </div>
  );
}
