"use client";

import { useState, useEffect, useRef, useCallback } from "react";
import { api, type OntologyEvent } from "@/lib/api";
import { wsClient, type WsEvent } from "@/lib/websocket";

interface EventLogProps {
  className?: string;
  maxEvents?: number;
}

const EVENT_TYPE_COLORS: Record<string, string> = {
  node_created: "text-green-400",
  node_updated: "text-blue-400",
  node_deleted: "text-red-400",
  edge_created: "text-purple-400",
  edge_deleted: "text-orange-400",
  incident_created: "text-red-400",
  incident_resolved: "text-green-500",
  drone_moved: "text-cyan-400",
  drone_connected: "text-green-400",
  drone_disconnected: "text-yellow-400",
};

function getActionColor(action: string): string {
  const lower = action.toLowerCase();
  if (lower.includes("created") || lower.includes("connected"))
    return "text-green-400";
  if (lower.includes("updated") || lower.includes("moved"))
    return "text-blue-400";
  if (lower.includes("deleted") || lower.includes("disconnected"))
    return "text-red-400";
  if (lower.includes("resolved")) return "text-green-500";
  if (lower.includes("warning") || lower.includes("flagged"))
    return "text-amber-400";
  return "text-slate-400";
}

export default function EventLog({
  className = "",
  maxEvents = 200,
}: EventLogProps) {
  const [events, setEvents] = useState<OntologyEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<string>("all");
  const listRef = useRef<HTMLDivElement>(null);
  const [autoScroll, setAutoScroll] = useState(true);

  useEffect(() => {
    let mounted = true;

    async function fetchEvents() {
      try {
        const data = await api.getEvents();
        if (mounted) {
          setEvents(data.slice(0, maxEvents));
          setError(null);
        }
      } catch (err) {
        if (mounted) {
          setError(
            err instanceof Error ? err.message : "Failed to load events"
          );
        }
      } finally {
        if (mounted) setLoading(false);
      }
    }

    fetchEvents();

    // WebSocket: add real-time events
    const unsub = wsClient.onEvent((wsEvent: WsEvent) => {
      if (!mounted) return;
      const mappedEvent: OntologyEvent = {
        id: wsEvent.node_id || crypto.randomUUID(),
        type: wsEvent.type,
        node_id: wsEvent.node_id || "",
        node_label: wsEvent.node_label || "",
        action: wsEvent.action,
        timestamp: wsEvent.timestamp,
        details: wsEvent.data,
      };
      setEvents((prev) => [mappedEvent, ...prev].slice(0, maxEvents));
    });

    // Connect WebSocket if not connected
    if (!wsClient.connected) {
      wsClient.connect();
    }

    return () => {
      mounted = false;
      unsub();
    };
  }, [maxEvents]);

  // Auto-scroll
  useEffect(() => {
    if (autoScroll && listRef.current) {
      listRef.current.scrollTop = 0;
    }
  }, [events, autoScroll]);

  const filteredEvents = events.filter((e) => {
    if (filter === "all") return true;
    return e.type === filter || e.action === filter;
  });

  const eventTypes = [
    "all",
    ...new Set(events.map((e) => e.type || e.action)),
  ] as string[];

  return (
    <div
      className={`bg-slate-900 border border-slate-800 rounded-lg flex flex-col ${className}`}
    >
      {/* Header */}
      <div className="px-4 py-2 border-b border-slate-800 flex items-center justify-between shrink-0">
        <h3 className="text-xs font-semibold text-slate-300">
          Event Log
          <span className="ml-2 text-[10px] text-slate-600 font-normal">
            {events.length} events
          </span>
        </h3>
        <label className="flex items-center gap-1.5 text-[10px] text-slate-500">
          <input
            type="checkbox"
            checked={autoScroll}
            onChange={(e) => setAutoScroll(e.target.checked)}
            className="w-3 h-3 rounded border-slate-600 bg-slate-800 accent-blue-500"
          />
          Auto-scroll
        </label>
      </div>

      {/* Filter bar */}
      <div className="px-3 py-1.5 border-b border-slate-800/50 flex gap-1 overflow-x-auto shrink-0">
        {eventTypes.slice(0, 8).map((type) => (
          <button
            key={type}
            onClick={() => setFilter(type)}
            className={`px-2 py-0.5 rounded text-[10px] whitespace-nowrap transition-colors ${
              filter === type
                ? "bg-blue-500/20 text-blue-300 border border-blue-500/30"
                : "text-slate-500 hover:text-slate-300 hover:bg-slate-800 border border-transparent"
            }`}
          >
            {type === "all" ? "All" : type.replace(/_/g, " ")}
          </button>
        ))}
      </div>

      {/* Event list */}
      <div ref={listRef} className="flex-1 overflow-y-auto">
        {loading ? (
          <div className="p-4 text-center">
            <div className="flex items-center justify-center gap-2 text-slate-500 text-xs">
              <svg className="animate-spin h-3 w-3" viewBox="0 0 24 24">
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
              Loading events...
            </div>
          </div>
        ) : error ? (
          <div className="p-4 text-center">
            <p className="text-xs text-red-400">{error}</p>
          </div>
        ) : filteredEvents.length === 0 ? (
          <div className="p-4 text-center">
            <p className="text-xs text-slate-600">
              {events.length === 0
                ? "No events yet. Connect WebSocket for live updates."
                : "No events match the current filter."}
            </p>
          </div>
        ) : (
          <div className="divide-y divide-slate-800/50">
            {filteredEvents.map((event, idx) => (
              <div
                key={event.id || idx}
                className="px-4 py-2 hover:bg-slate-800/30 transition-colors"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    {/* Event header */}
                    <div className="flex items-center gap-2 mb-0.5">
                      <span
                        className={`text-[10px] font-medium uppercase ${getActionColor(event.action || event.type)}`}
                      >
                        {event.action || event.type}
                      </span>
                      {event.node_label && (
                        <span className="text-[10px] text-slate-500 truncate">
                          {event.node_label}
                        </span>
                      )}
                      <span className="text-[9px] text-slate-700 ml-auto font-mono">
                        {event.type?.replace(/_/g, " ")}
                      </span>
                    </div>
                    {/* Timestamp */}
                    {event.timestamp && (
                      <p className="text-[9px] text-slate-600 font-mono">
                        {new Date(event.timestamp).toLocaleString()}
                      </p>
                    )}
                    {/* Details */}
                    {event.details && (
                      <p className="text-[9px] text-slate-600 mt-0.5 truncate">
                        {JSON.stringify(event.details).substring(0, 120)}
                      </p>
                    )}
                  </div>
                  {/* Node ID */}
                  {event.node_id && (
                    <span className="text-[8px] text-slate-700 font-mono shrink-0 mt-0.5">
                      {event.node_id.substring(0, 8)}...
                    </span>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
