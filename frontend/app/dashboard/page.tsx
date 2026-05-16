"use client";

import SummaryCards from "@/components/SummaryCards";
import MapView from "@/components/MapView";
import OntologyGraph from "@/components/OntologyGraph";
import EventLog from "@/components/EventLog";

export default function DashboardPage() {
  return (
    <div className="h-full flex flex-col p-4 gap-4">
      {/* Summary Cards */}
      <SummaryCards />

      {/* Main content: Map, Graph, Event Log */}
      <div className="flex-1 grid grid-cols-1 xl:grid-cols-3 gap-4 min-h-0">
        {/* Map */}
        <div className="xl:col-span-2 min-h-0">
          <MapView className="w-full h-full" />
        </div>

        {/* Right column: Graph + Event Log stacked */}
        <div className="flex flex-col gap-4 min-h-0">
          {/* Ontology Graph */}
          <div className="flex-1 min-h-[200px]">
            <OntologyGraph className="w-full h-full" />
          </div>

          {/* Event Log */}
          <div className="flex-1 min-h-[200px]">
            <EventLog className="w-full h-full" />
          </div>
        </div>
      </div>
    </div>
  );
}
