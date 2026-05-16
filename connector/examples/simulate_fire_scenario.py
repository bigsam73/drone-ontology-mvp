"""Simulated fire scenario: two drones patrol, detect fire, report incident, dispatch.

Run::

    python examples/simulate_fire_scenario.py

Requires the backend to be running at ws://localhost:8000/ws/telemetry.
"""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

# Ensure the SDK is importable when run from the connector/ directory
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from drone_sdk import DroneClient, make_timestamp  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("fire_scenario")


async def fire_scenario() -> None:
    """Coordinate four phases of a simulated fire response."""

    print("=" * 60)
    print("🔥  FIRE SCENARIO SIMULATION  🔥")
    print("=" * 60)

    # ── Phase 1: Drone-001 patrol (telemetry) ──────────────────────
    print("\n[PHASE 1] Drone-001 begins patrol flight ...")
    d1 = DroneClient(
        uri="ws://localhost:8000/ws/telemetry",
        drone_id="drone-001",
        tenant_id="tenant-default",
    )
    d1.auto_reconnect = False

    try:
        await d1.connect()
        print(f"  ✅ {d1.drone_id} registered")
    except ConnectionError as exc:
        print(f"  ❌ Could not connect: {exc}")
        print("  💡 Is the backend running at ws://localhost:8000 ?")
        return

    # Simulate a patrol route of 6 waypoints
    waypoints = [
        (51.505, -0.090, 120.0),
        (51.506, -0.092, 125.0),
        (51.507, -0.095, 130.0),
        (51.508, -0.098, 128.0),
        (51.509, -0.100, 132.0),
        (51.510, -0.105, 135.0),
    ]
    for i, (lat, lon, alt) in enumerate(waypoints, 1):
        ack = await d1.send_telemetry(
            lat=lat,
            lon=lon,
            alt_m=alt,
            heading_deg=45.0 + i * 10,
            speed_mps=12.5,
            battery_pct=100.0 - i * 2,
        )
        print(f"  📡 Telemetry waypoint {i}/6  ({lat:.3f}, {lon:.3f}, {alt:.0f}m)")
        await asyncio.sleep(0.3)

    await d1.close()
    print("  ✅ Drone-001 patrol complete, disconnected\n")

    # ── Phase 2: Detection ─────────────────────────────────────────
    print("[PHASE 2] Drone-001 detects fire ...")
    d2 = DroneClient(
        uri="ws://localhost:8000/ws/telemetry",
        drone_id="drone-001",
        tenant_id="tenant-default",
    )
    d2.auto_reconnect = False
    await d2.connect()

    await d2.send_telemetry(lat=51.511, lon=-0.108, alt_m=140.0, battery_pct=85.0)
    await asyncio.sleep(0.2)

    await d2.send_detection(
        detection_type="fire",
        confidence=0.92,
        lat=51.511,
        lon=-0.108,
        alt_m=140.0,
        radius_m=25.0,
        description="Open flame detected in vegetation, approximate radius 25m",
    )
    print("  🔥 Fire detection sent (confidence=0.92, radius=25m)")

    await d2.close()
    print("  ✅ Detection phase complete\n")

    # ── Phase 3: Incident report ───────────────────────────────────
    print("[PHASE 3] Incident report filed ...")
    d3 = DroneClient(
        uri="ws://localhost:8000/ws/telemetry",
        drone_id="drone-001",
        tenant_id="tenant-default",
    )
    d3.auto_reconnect = False
    await d3.connect()

    await d3.send_incident(
        incident_type="wildfire",
        severity="critical",
        lat=51.511,
        lon=-0.108,
        description="Wildfire detected at Greenwich Park perimeter, "
        "estimated 25m radius, spreading rapidly in dry conditions",
        reported_by="drone-001",
        area_m2=1963.0,
        status="active",
    )
    print("  🚨 Incident 'wildfire' filed (severity=critical, status=active)")

    await d3.close()
    print("  ✅ Incident phase complete\n")

    # ── Phase 4: Drone-002 dispatched ──────────────────────────────
    print("[PHASE 4] Drone-002 dispatched to fire location ...")
    d4 = DroneClient(
        uri="ws://localhost:8000/ws/telemetry",
        drone_id="drone-002",
        tenant_id="tenant-default",
    )
    d4.auto_reconnect = False
    await d4.connect()
    print(f"  ✅ {d4.drone_id} registered and en route")

    # Approach path
    approach = [
        (51.500, -0.080, 200.0),
        (51.505, -0.090, 180.0),
        (51.508, -0.100, 150.0),
        (51.511, -0.108, 120.0),
    ]
    for lat, lon, alt in approach:
        await d4.send_telemetry(
            lat=lat,
            lon=lon,
            alt_m=alt,
            heading_deg=225.0,
            speed_mps=15.0,
            battery_pct=100.0,
        )
        print(f"  🛸 Drone-002 approaching  ({lat:.3f}, {lon:.3f}, {alt:.0f}m)")
        await asyncio.sleep(0.3)

    # Confirm arrival
    await d4.send_detection(
        detection_type="fire",
        confidence=0.95,
        lat=51.511,
        lon=-0.108,
        description="Secondary verification: fire confirmed, spreading",
    )
    print("  ✅ Drone-002 confirms fire at scene")

    await d4.close()
    print("  ✅ Dispatch phase complete\n")

    print("=" * 60)
    print("✅  Fire scenario simulation finished successfully  ✅")
    print("=" * 60)


def main() -> None:
    asyncio.run(fire_scenario())


if __name__ == "__main__":
    main()
