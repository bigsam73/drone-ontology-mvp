"use client";

import { useState, useEffect } from "react";
import { api, type OntologySummary } from "@/lib/api";

export default function SummaryCards() {
  const [summary, setSummary] = useState<OntologySummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;

    async function fetchSummary() {
      try {
        const data = await api.getSummary();
        if (mounted) {
          setSummary(data);
          setError(null);
        }
      } catch (err) {
        if (mounted) {
          setError(
            err instanceof Error ? err.message : "Failed to load summary"
          );
        }
      } finally {
        if (mounted) setLoading(false);
      }
    }

    fetchSummary();

    // Refresh every 30 seconds
    const interval = setInterval(fetchSummary, 30000);
    return () => {
      mounted = false;
      clearInterval(interval);
    };
  }, []);

  if (loading) {
    return (
      <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
        {[...Array(5)].map((_, i) => (
          <div
            key={i}
            className="bg-slate-900 border border-slate-800 rounded-lg p-4 animate-pulse"
          >
            <div className="h-3 w-20 bg-slate-800 rounded mb-2" />
            <div className="h-7 w-12 bg-slate-800 rounded" />
          </div>
        ))}
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-slate-900 border border-slate-800 rounded-lg p-4">
        <p className="text-xs text-red-400">Failed to load summary: {error}</p>
      </div>
    );
  }

  if (!summary) return null;

  const cards = [
    {
      label: "Total Nodes",
      value: summary.total_nodes,
      color: "text-blue-400",
      bg: "bg-blue-500/10",
      border: "border-blue-500/20",
    },
    {
      label: "Connections",
      value: summary.total_edges,
      color: "text-purple-400",
      bg: "bg-purple-500/10",
      border: "border-purple-500/20",
    },
    {
      label: "Node Types",
      value: Object.keys(summary.node_types).length,
      color: "text-cyan-400",
      bg: "bg-cyan-500/10",
      border: "border-cyan-500/20",
    },
    {
      label: "Active Drones",
      value: summary.active_drones,
      color: "text-green-400",
      bg: "bg-green-500/10",
      border: "border-green-500/20",
    },
    {
      label: "Active Incidents",
      value: summary.active_incidents,
      color:
        summary.active_incidents > 0 ? "text-red-400" : "text-slate-400",
      bg:
        summary.active_incidents > 0
          ? "bg-red-500/10"
          : "bg-slate-800/50",
      border:
        summary.active_incidents > 0
          ? "border-red-500/20"
          : "border-slate-800",
    },
  ];

  return (
    <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
      {cards.map((card) => (
        <div
          key={card.label}
          className={`bg-slate-900 border ${card.border} rounded-lg p-4 transition-colors hover:bg-slate-800/50`}
        >
          <p className="text-xs text-slate-500 mb-1 font-medium">
            {card.label}
          </p>
          <p className={`text-2xl font-bold ${card.color}`}>{card.value}</p>
        </div>
      ))}
      {summary.last_updated && (
        <div className="col-span-full text-[10px] text-slate-600 text-right">
          Last updated: {new Date(summary.last_updated).toLocaleString()}
        </div>
      )}
    </div>
  );
}
