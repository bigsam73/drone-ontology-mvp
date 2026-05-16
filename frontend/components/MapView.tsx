"use client";

import { useEffect, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import { api, type OntologyNode, type ActiveIncident } from "@/lib/api";

interface MapViewProps {
  className?: string;
}

// NOTE: Replace this with a real MapLibre-compatible token if using a tile provider
// that requires one. For demo purposes, we use free OSM-based tiles via demotiles.
const MAP_STYLE =
  "https://demotiles.maplibre.org/style.json";

export default function MapView({ className = "" }: MapViewProps) {
  const mapContainer = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const markersRef = useRef<maplibregl.Marker[]>([]);
  const [mapLoaded, setMapLoaded] = useState(false);
  const [nodes, setNodes] = useState<OntologyNode[]>([]);
  const [incidents, setIncidents] = useState<ActiveIncident[]>([]);
  const [selectedNode, setSelectedNode] = useState<OntologyNode | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!mapContainer.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: mapContainer.current,
      style: MAP_STYLE,
      center: [0, 20],
      zoom: 2,
      attributionControl: true,
    });

    map.addControl(new maplibregl.NavigationControl(), "top-right");

    map.on("load", () => {
      setMapLoaded(true);
    });

    mapRef.current = map;

    return () => {
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!mapLoaded) return;
    fetchData();
  }, [mapLoaded]);

  useEffect(() => {
    if (!mapRef.current || nodes.length === 0) return;

    // Clear old markers
    markersRef.current.forEach((m) => m.remove());
    markersRef.current = [];

    const map = mapRef.current;
    const newMarkers: maplibregl.Marker[] = [];

    // Fit bounds to show all markers
    const bounds = new maplibregl.LngLatBounds();

    // Filter nodes with position data
    const positionedNodes = nodes.filter(
      (n) => n.position?.lat != null && n.position?.lng != null
    );

    positionedNodes.forEach((node) => {
      if (!node.position) return;
      const { lat, lng } = node.position;

      bounds.extend([lng, lat]);

      const color = getNodeColor(node.type);
      const el = document.createElement("div");
      el.className = "flex items-center justify-center";
      el.innerHTML = `<svg width="24" height="24" viewBox="0 0 24 24" fill="${color}"><circle cx="12" cy="12" r="8" stroke="#1e293b" stroke-width="2"/></svg>`;
      el.style.cursor = "pointer";
      el.title = `${node.label} (${node.type})`;

      const marker = new maplibregl.Marker({ element: el })
        .setLngLat([lng, lat])
        .setPopup(
          new maplibregl.Popup({ offset: 25 }).setHTML(
            `<div class="min-w-[160px]">
              <p class="font-bold text-sm mb-1">${node.label}</p>
              <p class="text-xs text-slate-400">${node.type}</p>
              <p class="text-xs text-slate-400">ID: ${node.id.substring(0, 12)}...</p>
            </div>`
          )
        )
        .addTo(map);

      newMarkers.push(marker);
    });

    // Add incident markers (larger, pulsing)
    incidents.forEach((inc) => {
      if (!inc.position?.lat || !inc.position?.lng) return;
      const { lat, lng } = inc.position;

      bounds.extend([lng, lat]);

      const severityColor =
        inc.severity === "critical"
          ? "#ef4444"
          : inc.severity === "warning"
            ? "#f59e0b"
            : "#3b82f6";

      const el = document.createElement("div");
      el.className = "incident-marker";
      el.innerHTML = `<svg width="32" height="32" viewBox="0 0 32 32"><polygon points="16,4 28,28 4,28" fill="${severityColor}" stroke="#1e293b" stroke-width="2"/><text x="16" y="22" text-anchor="middle" fill="white" font-size="12" font-weight="bold">!</text></svg>`;
      el.style.cursor = "pointer";
      el.title = `${inc.title} (${inc.severity})`;

      const marker = new maplibregl.Marker({ element: el })
        .setLngLat([lng, lat])
        .setPopup(
          new maplibregl.Popup({ offset: 25 }).setHTML(
            `<div class="min-w-[180px]">
              <p class="font-bold text-sm mb-1">${inc.title}</p>
              <p class="text-xs ${inc.severity === "critical" ? "text-red-400" : inc.severity === "warning" ? "text-amber-400" : "text-blue-400"}">${inc.severity.toUpperCase()}</p>
              <p class="text-xs text-slate-400 mt-1">${inc.description || ""}</p>
            </div>`
          )
        )
        .addTo(map);

      newMarkers.push(marker);
    });

    if (positionedNodes.length > 0 || incidents.length > 0) {
      if (!bounds.isEmpty()) {
        map.fitBounds(bounds, { padding: 60, maxZoom: 14 });
      }
    }

    markersRef.current = newMarkers;
  }, [nodes, incidents, mapLoaded]);

  async function fetchData() {
    try {
      const [nodeData, incidentData] = await Promise.all([
        api.getNodes(),
        api.getActiveIncidents(),
      ]);
      setNodes(nodeData);
      setIncidents(incidentData);
      setError(null);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load map data"
      );
    }
  }

  function getNodeColor(type: string): string {
    const colorMap: Record<string, string> = {
      drone: "#22c55e",
      zone: "#3b82f6",
      incident: "#ef4444",
      pilot: "#a855f7",
      facility: "#f59e0b",
      no_fly_zone: "#ef4444",
      landing_pad: "#06b6d4",
      weather_station: "#8b5cf6",
      waypoint: "#14b8a6",
    };
    return colorMap[type.toLowerCase()] || "#94a3b8";
  }

  return (
    <div className={`relative rounded-lg overflow-hidden border border-slate-800 bg-slate-900 ${className}`}>
      <div ref={mapContainer} className="w-full h-full" />

      {/* Legend overlay */}
      {mapLoaded && (
        <div className="absolute top-3 left-3 bg-slate-900/90 backdrop-blur-sm border border-slate-800 rounded-lg p-2.5 text-[10px] z-10">
          {[
            { type: "Drone", color: "#22c55e" },
            { type: "Zone", color: "#3b82f6" },
            { type: "Incident", color: "#ef4444" },
            { type: "Critical", color: "#ef4444", isIncident: true },
            { type: "Warning", color: "#f59e0b", isIncident: true },
          ].map((item) => (
            <div key={item.type} className="flex items-center gap-1.5 mb-1 last:mb-0">
              {item.isIncident ? (
                <svg width="12" height="12" viewBox="0 0 12 12">
                  <polygon points="6,1 11,11 1,11" fill={item.color} />
                </svg>
              ) : (
                <svg width="12" height="12" viewBox="0 0 12 12">
                  <circle cx="6" cy="6" r="4" fill={item.color} />
                </svg>
              )}
              <span className="text-slate-400">{item.type}</span>
            </div>
          ))}
        </div>
      )}

      {/* Refresh button */}
      <button
        onClick={fetchData}
        className="absolute bottom-3 right-3 bg-slate-900/90 backdrop-blur-sm border border-slate-800 rounded-lg px-3 py-1.5 text-xs text-slate-400 hover:text-slate-200 hover:bg-slate-800 transition-colors z-10"
      >
        Refresh
      </button>

      {error && (
        <div className="absolute bottom-3 left-3 bg-red-900/80 backdrop-blur-sm border border-red-800 rounded-lg px-3 py-1.5 text-xs text-red-300 z-10">
          {error}
        </div>
      )}

      {selectedNode && (
        <div className="absolute top-3 right-3 bg-slate-900/95 backdrop-blur-sm border border-slate-800 rounded-lg p-3 z-10 min-w-[200px]">
          <div className="flex items-center justify-between mb-1">
            <p className="text-sm font-medium text-slate-200">
              {selectedNode.label}
            </p>
            <button
              onClick={() => setSelectedNode(null)}
              className="text-slate-500 hover:text-slate-300"
            >
              ✕
            </button>
          </div>
          <p className="text-xs text-slate-500">{selectedNode.type}</p>
          <p className="text-[10px] text-slate-600 mt-1 font-mono break-all">
            {selectedNode.id}
          </p>
        </div>
      )}
    </div>
  );
}
