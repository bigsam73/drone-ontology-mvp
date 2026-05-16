"""Continuous telemetry stream at a configurable interval.

Use this to simulate a drone sending periodic telemetry forever (or until
Ctrl+C).  Example::

    python examples/simulate_continuous.py --interval 2 --drone-id drone-001

Press Ctrl+C to stop.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import random
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from drone_sdk import DroneClient  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("continuous")


class GracefulExit(SystemExit):
    pass


def _handle_sigint(loop):
    logger.info("Ctrl+C received — stopping ...")
    loop.stop()


async def continuous_telemetry(
    drone_id: str,
    tenant_id: str,
    uri: str,
    interval_s: float,
    lat_start: float = 51.505,
    lon_start: float = -0.090,
    alt_base: float = 120.0,
) -> None:
    """Send telemetry events on a loop at the given interval."""

    client = DroneClient(
        uri=uri,
        drone_id=drone_id,
        tenant_id=tenant_id,
    )

    try:
        await client.connect()
        logger.info("%s connected — streaming every %.1f s", drone_id, interval_s)
    except ConnectionError:
        logger.error("Failed to connect; is the backend running at %s ?", uri)
        return

    lat, lon = lat_start, lon_start
    tick = 0

    try:
        while True:
            # Simple circular path
            lat += random.uniform(-0.001, 0.001)
            lon += random.uniform(-0.001, 0.001)
            alt = alt_base + random.uniform(-5.0, 5.0)
            battery = max(5.0, 100.0 - tick * 0.5)
            heading = (tick * 10) % 360

            ack = await client.send_telemetry(
                lat=lat,
                lon=lon,
                alt_m=alt,
                heading_deg=heading,
                speed_mps=10.0 + random.uniform(-2.0, 2.0),
                battery_pct=battery,
                altitude_agl_m=alt - 50.0,
                hdop=round(random.uniform(0.5, 2.0), 2),
                satellites=random.randint(8, 16),
                tick=tick,
            )
            logger.info(
                "[%s] tick=%-4d  lat=%.4f  lon=%.4f  alt=%.1f  bat=%.0f%%  hdg=%.0f",
                drone_id, tick, lat, lon, alt, battery, heading,
            )

            tick += 1
            await asyncio.sleep(interval_s)

    except asyncio.CancelledError:
        pass
    finally:
        await client.close()
        logger.info("%s disconnected", drone_id)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Continuous drone telemetry stream simulator",
    )
    parser.add_argument("--drone-id", default="drone-001", help="Drone identifier")
    parser.add_argument("--tenant-id", default="tenant-default", help="Tenant identifier")
    parser.add_argument("--interval", type=float, default=2.0, help="Seconds between events")
    parser.add_argument("--uri", default="ws://localhost:8000/ws/telemetry", help="Backend URI")
    parser.add_argument("--lat", type=float, default=51.505, help="Starting latitude")
    parser.add_argument("--lon", type=float, default=-0.090, help="Starting longitude")
    parser.add_argument("--alt", type=float, default=120.0, help="Base altitude (m)")

    args = parser.parse_args()

    asyncio.run(
        continuous_telemetry(
            drone_id=args.drone_id,
            tenant_id=args.tenant_id,
            uri=args.uri,
            interval_s=args.interval,
            lat_start=args.lat,
            lon_start=args.lon,
            alt_base=args.alt,
        )
    )


if __name__ == "__main__":
    main()
