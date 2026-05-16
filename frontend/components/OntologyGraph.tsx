"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import {
  forceSimulation,
  forceLink,
  forceManyBody,
  forceCenter,
  forceCollide,
  type SimulationNodeDatum,
  type SimulationLinkDatum,
} from "d3-force";
import { select, drag as d3Drag } from "d3-selection";
import { zoom as d3Zoom } from "d3-zoom";
import { api } from "@/lib/api";

interface GraphNode extends SimulationNodeDatum {
  id: string;
  label: string;
  type: string;
  x?: number;
  y?: number;
}

interface GraphLink extends SimulationLinkDatum<GraphNode> {
  relation: string;
}

interface OntologyGraphProps {
  className?: string;
}

const NODE_COLORS: Record<string, string> = {
  drone: "#22c55e",
  zone: "#3b82f6",
  no_fly_zone: "#ef4444",
  incident: "#f97316",
  pilot: "#a855f7",
  facility: "#f59e0b",
  landing_pad: "#06b6d4",
  weather_station: "#8b5cf6",
  waypoint: "#14b8a6",
};

const DEFAULT_COLOR = "#94a3b8";

// Haversine distance in km
function haversineDistance(
  lat1: number,
  lng1: number,
  lat2: number,
  lng2: number
): number {
  const R = 6371;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLng = ((lng2 - lng1) * Math.PI) / 180;
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos((lat1 * Math.PI) / 180) *
      Math.cos((lat2 * Math.PI) / 180) *
      Math.sin(dLng / 2) ** 2;
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  return R * c;
}

export default function OntologyGraph({ className = "" }: OntologyGraphProps) {
  const svgRef = useRef<SVGSVGElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const [graphData, setGraphData] = useState<{
    nodes: GraphNode[];
    links: GraphLink[];
  }>({ nodes: [], links: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  const fetchGraphData = useCallback(async () => {
    try {
      setLoading(true);
      const nodes = await api.getNodes();

      // Map nodes to graph nodes
      const graphNodes: GraphNode[] = nodes.map((n) => ({
        id: n.id,
        label: n.label,
        type: n.type,
      }));

      // Derive edges from proximity relationships
      const graphLinks: GraphLink[] = [];
      const droneNodes = nodes.filter((n) => n.type === "drone");
      const zoneNodes = nodes.filter(
        (n) => n.type === "zone" || n.type === "no_fly_zone" || n.type === "landing_pad"
      );

      droneNodes.forEach((drone) => {
        if (drone.position && drone.position.lat != null) {
          zoneNodes.forEach((zone) => {
            if (zone.position && zone.position.lat != null) {
              const dist = haversineDistance(
                drone.position.lat,
                drone.position.lng!,
                zone.position.lat,
                zone.position.lng!
              );
              if (dist < 0.1) {
                graphLinks.push({
                  source: drone.id,
                  target: zone.id,
                  relation: "located_in",
                });
              }
            }
          });
        }
      });

      // Connect pilots to drones
      const pilotNodes = nodes.filter((n) => n.type === "pilot");
      droneNodes.forEach((drone) => {
        const pilotId = drone.properties?.pilot_id as string | undefined;
        if (pilotId && pilotNodes.some((p) => p.id === pilotId)) {
          graphLinks.push({
            source: drone.id,
            target: pilotId,
            relation: "operated_by",
          });
        }
      });

      setGraphData({ nodes: graphNodes, links: graphLinks });
      setError(null);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load graph data"
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchGraphData();
  }, [fetchGraphData]);

  useEffect(() => {
    if (!svgRef.current || graphData.nodes.length === 0) return;

    const svgEl = svgRef.current;
    const width = containerRef.current?.clientWidth || 600;
    const height = containerRef.current?.clientHeight || 400;

    // Clear SVG
    while (svgEl.firstChild) {
      svgEl.removeChild(svgEl.firstChild);
    }

    const svg = select(svgEl);
    svg.attr("width", width).attr("height", height);

    // Zoom background
    svg
      .append("rect")
      .attr("width", width)
      .attr("height", height)
      .attr("fill", "transparent");

    // Container for zoom
    const container = svg.append("g").attr("class", "graph-container");

    // Zoom behavior
    const zoomBehavior = d3Zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.1, 4])
      .on("zoom", (event) => {
        container.attr("transform", event.transform);
      });

    svg.call(zoomBehavior);
    svg.on("dblclick.zoom", null);

    // Create links
    const link = container
      .append("g")
      .attr("class", "links")
      .selectAll("line")
      .data(graphData.links)
      .enter()
      .append("line")
      .attr("stroke", "#334155")
      .attr("stroke-width", 1.5)
      .attr("stroke-opacity", 0.6);

    // Create link labels
    const linkLabel = container
      .append("g")
      .attr("class", "link-labels")
      .selectAll("text")
      .data(graphData.links)
      .enter()
      .append("text")
      .text((d) => d.relation)
      .attr("fill", "#475569")
      .attr("font-size", "8px")
      .attr("text-anchor", "middle")
      .attr("dy", -4);

    // Create node groups
    const node = container
      .append("g")
      .attr("class", "nodes")
      .selectAll("g")
      .data(graphData.nodes)
      .enter()
      .append("g")
      .attr("cursor", "grab");

    // Node circles
    node
      .append("circle")
      .attr("r", 8)
      .attr("fill", (d) => NODE_COLORS[d.type] || DEFAULT_COLOR)
      .attr("stroke", "#1e293b")
      .attr("stroke-width", 2);

    // Node labels
    node
      .append("text")
      .text((d) => d.label)
      .attr("dx", 12)
      .attr("dy", 4)
      .attr("fill", "#94a3b8")
      .attr("font-size", "10px")
      .attr("font-family", "system-ui, sans-serif");

    // Drag behavior
    const dragBehavior = d3Drag<SVGGElement, GraphNode>()
      .on("start", (event, d) => {
        if (!event.active) simulation.alphaTarget(0.3).restart();
        d.fx = d.x;
        d.fy = d.y;
      })
      .on("drag", (event, d) => {
        d.fx = event.x;
        d.fy = event.y;
      })
      .on("end", (event, d) => {
        if (!event.active) simulation.alphaTarget(0);
        d.fx = null;
        d.fy = null;
      });

    node.call(dragBehavior);

    // Click to select
    node.on("click", (_event, d) => {
      setSelectedNodeId(d.id === selectedNodeId ? null : d.id);
    });

    // Force simulation
    const simulation = forceSimulation<GraphNode>(graphData.nodes)
      .force(
        "link",
        forceLink<GraphNode, GraphLink>(graphData.links)
          .id((d) => d.id)
          .distance(120)
          .strength(0.3)
      )
      .force("charge", forceManyBody().strength(-250))
      .force("center", forceCenter(width / 2, height / 2))
      .force("collide", forceCollide(35))
      .alphaDecay(0.02);

    simulation.on("tick", () => {
      link
        .attr("x1", (d) => (d.source as GraphNode).x!)
        .attr("y1", (d) => (d.source as GraphNode).y!)
        .attr("x2", (d) => (d.target as GraphNode).x!)
        .attr("y2", (d) => (d.target as GraphNode).y!);

      linkLabel
        .attr("x", (d) => {
          const sx = (d.source as GraphNode).x!;
          const tx = (d.target as GraphNode).x!;
          return (sx + tx) / 2;
        })
        .attr("y", (d) => {
          const sy = (d.source as GraphNode).y!;
          const ty = (d.target as GraphNode).y!;
          return (sy + ty) / 2;
        });

      node.attr("transform", (d) => `translate(${d.x},${d.y})`);
    });

    cleanupRef.current = () => {
      simulation.stop();
    };

    return () => {
      simulation.stop();
    };
  }, [graphData]);

  const cleanupRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    return () => {
      cleanupRef.current?.();
    };
  }, []);

  // Update highlight when selectedNodeId changes
  useEffect(() => {
    if (!svgRef.current) return;
    const svg = select(svgRef.current);
    const circles = svg.selectAll(".nodes circle");
    const texts = svg.selectAll(".nodes text");

    if (selectedNodeId) {
      circles
        .attr("stroke", (d: unknown) => {
          const node = d as GraphNode;
          return node.id === selectedNodeId ? "#f59e0b" : "#1e293b";
        })
        .attr("stroke-width", (d: unknown) => {
          const node = d as GraphNode;
          return node.id === selectedNodeId ? 3 : 2;
        })
        .attr("opacity", (d: unknown) => {
          const node = d as GraphNode;
          return node.id === selectedNodeId ? 1 : 0.4;
        });
      texts.attr("opacity", (d: unknown) => {
        const node = d as GraphNode;
        return node.id === selectedNodeId ? 1 : 0.4;
      });
    } else {
      circles
        .attr("stroke", "#1e293b")
        .attr("stroke-width", 2)
        .attr("opacity", 1);
      texts.attr("opacity", 1);
    }
  }, [selectedNodeId]);

  return (
    <div
      ref={containerRef}
      className={`relative bg-slate-900 border border-slate-800 rounded-lg overflow-hidden ${className}`}
    >
      {/* Header */}
      <div className="absolute top-0 left-0 right-0 z-10 px-4 py-2 bg-slate-900/80 backdrop-blur-sm border-b border-slate-800 flex items-center justify-between">
        <h3 className="text-xs font-semibold text-slate-300">
          Ontology Graph
        </h3>
        <div className="flex items-center gap-3">
          <span className="text-[10px] text-slate-600">
            {graphData.nodes.length} nodes · {graphData.links.length} edges
          </span>
          <button
            onClick={fetchGraphData}
            className="text-[10px] text-slate-500 hover:text-slate-300 transition-colors"
            title="Refresh graph"
          >
            ↻
          </button>
        </div>
      </div>

      {/* SVG Canvas */}
      <svg
        ref={svgRef}
        className="w-full h-full"
        style={{ minHeight: "350px" }}
      />

      {/* Selected node info */}
      {selectedNodeId && (
        <div className="absolute bottom-3 left-3 right-3 bg-slate-800/90 backdrop-blur-sm border border-slate-700 rounded-lg p-2.5 z-10">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-medium text-slate-200">
                {graphData.nodes.find((n) => n.id === selectedNodeId)?.label ||
                  selectedNodeId}
              </p>
              <p className="text-[10px] text-slate-500">
                {graphData.nodes.find((n) => n.id === selectedNodeId)?.type}
              </p>
            </div>
            <button
              onClick={() => setSelectedNodeId(null)}
              className="text-slate-500 hover:text-slate-300 text-xs"
            >
              ✕
            </button>
          </div>
        </div>
      )}

      {/* Loading overlay */}
      {loading && (
        <div className="absolute inset-0 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center z-20">
          <div className="flex items-center gap-2 text-slate-400 text-xs">
            <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24">
              <circle
                className="opacity-25"
                cx="12"
                cy="12"
                r="10"
                stroke="currentColor"
                strokeWidth="4"
                fill="none"
              />
              <path
                className="opacity-75"
                fill="currentColor"
                d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z"
              />
            </svg>
            Loading graph...
          </div>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="absolute bottom-12 left-3 right-3 bg-red-900/80 backdrop-blur-sm border border-red-800 rounded-lg px-3 py-2 z-20">
          <p className="text-xs text-red-300">{error}</p>
        </div>
      )}

      {/* Empty state */}
      {!loading && graphData.nodes.length === 0 && !error && (
        <div className="absolute inset-0 flex items-center justify-center z-10">
          <p className="text-xs text-slate-600">No ontology data available</p>
        </div>
      )}
    </div>
  );
}
