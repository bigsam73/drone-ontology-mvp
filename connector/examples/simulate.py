#!/usr/bin/env python3
"""CLI drone simulator — sends a fixed number of telemetry events and exits.

Usage examples::

    # Basic — 10 events every 2 seconds
    python examples/simulate.py

    # Custom drone, faster rate, 100 events
    python examples/simulate.py --drone-id drone-foo --interval 1 --count 100

    # Run from the connector/ directory
    cd connector && python examples/simulate.py
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from drone_sdk import DroneClient  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("simulate")


async def run_simulation(
    drone_id: str,
    tenant_id: str,
    uri: str,
    interval_s: float,
    count: int,
    lat_start: float,
    lon_start: float,
    alt_base: float,
) -> int:
    """Run *count* telemetry events, return number successfully sent."""

    client = DroneClient(uri=uri, drone_id=drone_id, tenant_id=tenant_id)
    client.auto_reconnect = False

    try:
        await client.connect()
        logger.info(
            "%s connected — sending %d events at %.1f s intervals",
            drone_id,
            count,
            interval_s,
        )
    except ConnectionError:
        logger.error("Failed to connect; is the backend running at %s ?", uri)
        return 0

    lat, lon = lat_start, lon_start
    sent = 0

    for i in range(1, count + 1):
        lat += random.uniform(-0.002, 0.002)
        lon += random.uniform(-0.002, 0.002)
        alt = alt_base + random.uniform(-10.0, 10.0)
        battery = max(5.0, 100.0 - i * 0.4)

        result = await client.send_telemetry(
            lat=lat,
            lon=lon,
            alt_m=alt,
            heading_deg=(i * 15) % 360,
            speed_mps=8.0 + random.uniform(-1.0, 1.0),
            battery_pct=battery,
            altitude_agl_m=max(0, alt - 50.0),
        )
        if result:
            sent += 1

        logger.info(
            "[%s] event %d/%d  lat=%.4f  lon=%.4f  alt=%.1f  bat=%.0f%%",
            drone_id,
            i,
            count,
            lat,
            lon,
            alt,
            battery,
        )

        await asyncio.sleep(interval_s)

    await client.close()
    logger.info("%s done — %d/%d events sent", drone_id, sent, count)
    return sent


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Drone telemetry simulator — sends a batch of events",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--drone-id", default="drone-001", help="Drone identifier")
    parser.add_argument("--tenant-id", default="tenant-default", help="Tenant")
    parser.add_argument(
        "--uri", default="ws://localhost:8000/ws/telemetry", help="Backend WebSocket URI"
    )
    parser.add_argument("--interval", type=float, default=2.0, help="Seconds between events")
    parser.add_argument("--count", type=int, default=10, help="Number of events to send")
    parser.add_argument("--lat", type=float, default=51.505, help="Starting latitude")
    parser.add_argument("--lon", type=float, default=-0.090, help="Starting longitude")
    parser.add_argument("--alt", type=float, default=120.0, help="Base altitude (m)")

    args = parser.parse_args()

    sent = asyncio.run(
        run_simulation(
            drone_id=args.drone_id,
            tenant_id=args.tenant_id,
            uri=args.uri,
            interval_s=args.interval,
            count=args.count,
            lat_start=args.lat,
            lon_start=args.lon,
            alt_base=args.alt,
        )
    )

    sys.exit(0 if sent == args.count else 1)


if __name__ == "__main__":
    main()
