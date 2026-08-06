from datetime import datetime, timezone
from typing import Any, Optional
import math

import httpx
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware


ICAO24 = "44bb57"
REGISTRATION = "OO-NZW"
AIRCRAFT_NAME = "P-51D Mustang"
OPENSKY_URL = "https://opensky-network.org/api/states/all"


app = FastAPI(
    title="OO-NZW Warbird Tracking Center API",
    version="2.2.0",
    description="Live status backend for OO-NZW / P-51D Mustang"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def meters_to_feet(value: Optional[float]) -> Optional[int]:
    if value is None:
        return None
    return round(value * 3.28084)


def ms_to_knots(value: Optional[float]) -> Optional[int]:
    if value is None:
        return None
    return round(value * 1.94384)


def ms_to_kmh(value: Optional[float]) -> Optional[int]:
    if value is None:
        return None
    return round(value * 3.6)


def clean_callsign(value: Any) -> Optional[str]:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def fake_n51zw_data():
    """
    Fake-Flugzyklus:
    Boden -> Start -> Flug -> Anflug -> Landung -> Boden
    Damit kann das Frontend TAKEOFF und LANDING testen.
    """

    route = [
        {"lat": 50.1264, "lon": 8.9283, "name": "Hanau Ground", "ground": True, "alt": 0, "speed": 0, "phase": "on_ground"},
        {"lat": 50.1264, "lon": 8.9283, "name": "Hanau Takeoff Roll", "ground": True, "alt": 0, "speed": 35, "phase": "on_ground"},
        {"lat": 50.1400, "lon": 8.8800, "name": "TAKEOFF Hanau", "ground": False, "alt": 900, "speed": 115, "phase": "airborne"},
        {"lat": 50.1109, "lon": 8.6821, "name": "Frankfurt", "ground": False, "alt": 2500, "speed": 150, "phase": "airborne"},
        {"lat": 50.0379, "lon": 8.5622, "name": "EDDF Area", "ground": False, "alt": 3600, "speed": 162, "phase": "airborne"},
        {"lat": 50.0782, "lon": 8.2398, "name": "Wiesbaden", "ground": False, "alt": 3200, "speed": 155, "phase": "airborne"},
        {"lat": 50.5841, "lon": 8.6784, "name": "Giessen", "ground": False, "alt": 4100, "speed": 168, "phase": "airborne"},
        {"lat": 50.3000, "lon": 8.8200, "name": "Return Hanau", "ground": False, "alt": 2200, "speed": 142, "phase": "airborne"},
        {"lat": 50.1550, "lon": 8.9100, "name": "Approach Hanau", "ground": False, "alt": 850, "speed": 105, "phase": "airborne"},
        {"lat": 50.1264, "lon": 8.9283, "name": "LANDING Hanau", "ground": True, "alt": 0, "speed": 42, "phase": "on_ground"},
        {"lat": 50.1264, "lon": 8.9283, "name": "Hanau Parked", "ground": True, "alt": 0, "speed": 0, "phase": "on_ground"},
    ]

    timestamp = int(datetime.now(timezone.utc).timestamp())

    # Alle 7 Sekunden ein neuer Zustand
    index = (timestamp // 7) % len(route)
    point = route[index]

    on_ground = bool(point["ground"])
    status = "on_ground" if on_ground else "airborne"

    wobble = 0 if on_ground else math.sin(timestamp / 6) * 0.01

    lat = point["lat"] + wobble
    lon = point["lon"] + wobble

    altitude_ft = point["alt"]
    speed_knots = point["speed"]
    heading = (timestamp * 7) % 360
    vertical_rate = 0 if on_ground else round(math.sin(timestamp / 10) * 2.5, 2)

    return {
        "status": status,
        "source": "mock",
        "mock": True,
        "message": f"TESTMODUS aktiv - {point['name']}",
        "aircraft": REGISTRATION,
        "name": AIRCRAFT_NAME,
        "icao24": ICAO24,
        "callsign": "OONZW",
        "origin_country": "United States",
        "time_position": timestamp,
        "last_contact": timestamp,
        "longitude": round(lon, 6),
        "latitude": round(lat, 6),
        "baro_altitude_m": round(altitude_ft / 3.28084),
        "baro_altitude_ft": altitude_ft,
        "on_ground": on_ground,
        "velocity_ms": round(speed_knots / 1.94384, 2),
        "speed_knots": speed_knots,
        "speed_kmh": round(speed_knots * 1.852),
        "heading": round(heading),
        "vertical_rate": vertical_rate,
        "geo_altitude_m": round(altitude_ft / 3.28084),
        "geo_altitude_ft": altitude_ft,
        "squawk": "7000",
        "category": 1,
        "time_utc": now_utc(),
    }


@app.get("/")
async def root():
    return {
        "app": "OO-NZW Warbird Tracking Center V2.0",
        "status": "online",
        "aircraft": REGISTRATION,
        "icao24": ICAO24,
        "time_utc": now_utc(),
    }


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "service": "backend",
        "version": "2.2.0",
        "time_utc": now_utc(),
    }


@app.get("/api/aircraft/n51zw")
async def aircraft_n51zw(mock: bool = Query(False)):
    if mock:
        return fake_n51zw_data()

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(OPENSKY_URL, params={"icao24": ICAO24})
            response.raise_for_status()
            data = response.json()

    except httpx.TimeoutException:
        return {
            "status": "no_data",
            "source": "opensky",
            "mock": False,
            "message": "OpenSky timeout - aktuell keine Live-Daten",
            "aircraft": REGISTRATION,
            "icao24": ICAO24,
            "time_utc": now_utc(),
        }

    except Exception as exc:
        return {
            "status": "no_data",
            "source": "opensky",
            "mock": False,
            "message": str(exc),
            "aircraft": REGISTRATION,
            "icao24": ICAO24,
            "time_utc": now_utc(),
        }

    states = data.get("states") or []

    if not states:
        return {
            "status": "no_data",
            "source": "opensky",
            "mock": False,
            "message": "No live state available for N51ZW at the moment",
            "aircraft": REGISTRATION,
            "icao24": ICAO24,
            "time_utc": now_utc(),
        }

    state = states[0]

    on_ground = bool(state[8])
    status = "on_ground" if on_ground else "airborne"

    return {
        "status": status,
        "source": "opensky",
        "mock": False,
        "aircraft": REGISTRATION,
        "name": AIRCRAFT_NAME,
        "icao24": state[0],
        "callsign": clean_callsign(state[1]),
        "origin_country": state[2],
        "time_position": state[3],
        "last_contact": state[4],
        "longitude": state[5],
        "latitude": state[6],
        "baro_altitude_m": state[7],
        "baro_altitude_ft": meters_to_feet(state[7]),
        "on_ground": on_ground,
        "velocity_ms": state[9],
        "speed_knots": ms_to_knots(state[9]),
        "speed_kmh": ms_to_kmh(state[9]),
        "heading": state[10],
        "vertical_rate": state[11],
        "geo_altitude_m": state[13],
        "geo_altitude_ft": meters_to_feet(state[13]),
        "squawk": state[14],
        "category": state[17] if len(state) > 17 else None,
        "time_utc": now_utc(),
    }



