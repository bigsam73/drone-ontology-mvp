"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { wsClient } from "@/lib/websocket";

export default function Navbar() {
  const pathname = usePathname();
  const router = useRouter();
  const [wsConnected, setWsConnected] = useState(false);
  const [userRole, setUserRole] = useState<string | null>(null);

  useEffect(() => {
    const stored = localStorage.getItem("drone_ontology_role");
    setUserRole(stored);

    const unsub = wsClient.onStatus((connected) => {
      setWsConnected(connected);
    });

    if (!wsClient.connected) {
      wsClient.connect();
    }

    return unsub;
  }, []);

  const handleLogout = () => {
    wsClient.disconnect();
    localStorage.removeItem("drone_ontology_token");
    localStorage.removeItem("drone_ontology_role");
    localStorage.removeItem("drone_ontology_tenant");
    router.push("/");
  };

  if (pathname === "/") return null;

  return (
    <nav className="h-14 bg-slate-900 border-b border-slate-800 flex items-center px-6 shrink-0">
      <div className="flex items-center gap-2 mr-8">
        <svg
          className="w-6 h-6 text-blue-500"
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          strokeWidth={2}
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            d="M3 15a4 4 0 004 4h9a5 5 0 10-.1-9.999 5.002 5.002 0 10-9.78 2.096A4.001 4.001 0 003 15z"
          />
        </svg>
        <span className="font-semibold text-slate-200 text-sm">
          Drone Ontology
        </span>
      </div>

      <div className="flex items-center gap-1">
        <Link
          href="/dashboard"
          className={`px-3 py-1.5 rounded-md text-xs font-medium transition-colors ${
            pathname === "/dashboard"
              ? "bg-slate-800 text-white"
              : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/50"
          }`}
        >
          Dashboard
        </Link>
      </div>

      <div className="ml-auto flex items-center gap-4">
        {/* WebSocket Status */}
        <div className="flex items-center gap-1.5">
          <span
            className={`w-2 h-2 rounded-full ${
              wsConnected ? "bg-green-500" : "bg-red-500"
            }`}
          />
          <span className="text-xs text-slate-500">
            {wsConnected ? "Live" : "Disconnected"}
          </span>
        </div>

        {/* User Role Badge */}
        {userRole && (
          <span className="px-2 py-0.5 bg-slate-800 rounded text-xs text-slate-400 font-mono uppercase">
            {userRole}
          </span>
        )}

        {/* Logout */}
        <button
          onClick={handleLogout}
          className="px-3 py-1.5 text-xs font-medium text-slate-400 hover:text-slate-200 hover:bg-slate-800 rounded-md transition-colors"
        >
          Logout
        </button>
      </div>
    </nav>
  );
}
