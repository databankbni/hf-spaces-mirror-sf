"""OpenWeatherMap-backed weather helper for the Reachy Mini Weather Tool Space."""

import os
import json
import logging
from typing import Any
from urllib.error import URLError, HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


logger = logging.getLogger(__name__)

WEATHER_URL = "https://api.openweathermap.org/data/2.5/weather"
FORECAST_URL = "https://api.openweathermap.org/data/2.5/forecast"
TIMEOUT_S = 8.0
USER_AGENT = "reachy-mini-weather-tool/2.0 (+https://huggingface.co/spaces/pollen-robotics/reachy-mini-weather-tool)"
FORECAST_BLOCKS = 8  # next 24 hours in 3-hour steps


def get_weather(location: str) -> dict[str, Any]:
    """Return today's weather for a place."""
    location = (location or "").strip()
    if not location:
        return {"error": "location must be a non-empty string"}

    api_key = os.environ.get("OPENWEATHER_API_KEY", "").strip()
    if not api_key:
        logger.error("OPENWEATHER_API_KEY is not set")
        return {"error": "weather service is not configured"}

    logger.info("get_weather location=%s", location)
    try:
        current = _get_json(WEATHER_URL, {"q": location, "units": "metric", "appid": api_key})
        forecast = _get_json(FORECAST_URL, {"q": location, "units": "metric", "appid": api_key})
    except HTTPError as exc:
        if exc.code == 404:
            return {"error": f"no location match for '{location}'"}
        logger.warning("get_weather failed for %r: HTTP %s", location, exc.code)
        return {"error": f"weather lookup failed for '{location}'"}
    except (URLError, TimeoutError, ValueError) as exc:
        logger.warning("get_weather failed for %r: %s", location, exc)
        return {"error": f"weather lookup failed for '{location}'"}

    today = (forecast.get("list") or [])[:FORECAST_BLOCKS]
    temps = [block["main"]["temp"] for block in today if isinstance(block.get("main"), dict) and "temp" in block["main"]]
    pops = [block.get("pop", 0) for block in today]
    temperature = (current.get("main") or {}).get("temp")
    country = (current.get("sys") or {}).get("country") or ""
    label = ", ".join(part for part in (current.get("name"), country) if part)
    conditions = (current.get("weather") or [{}])[0].get("description") or "unknown conditions"
    now_c = round(temperature) if isinstance(temperature, (int, float)) else None
    high_c = round(max(temps)) if temps else None
    low_c = round(min(temps)) if temps else None
    rain_pct = round(max(pops) * 100) if pops else None
    return {
        "location": label,
        "conditions": conditions,
        "temperature_c": now_c,
        "high_c": high_c,
        "low_c": low_c,
        "rain_chance_pct": rain_pct,
        "summary": f"{label}: {conditions}, {now_c}°C now, high {high_c}°C, low {low_c}°C, rain chance {rain_pct}%.",
    }


def _get_json(url: str, params: dict[str, Any]) -> dict[str, Any]:
    request = Request(
        f"{url}?{urlencode(params)}",
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
    )
    with urlopen(request, timeout=TIMEOUT_S) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("expected JSON object")
    return payload
