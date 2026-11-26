"""Keyless public HTTP API tool using Open-Meteo with strict timeouts and error handling."""

from __future__ import annotations

from typing import Any

import httpx

from tools.base import BaseTool, ToolResult

_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"


class WeatherTool(BaseTool):
    """Fetches current weather conditions for a city via the keyless Open-Meteo API."""

    name = "weather"
    description = "Fetch live current weather forecast for a location via Open-Meteo public HTTP API."
    parameters_schema = {
        "location": "City or port name, e.g. 'Singapore' or 'Rotterdam'",
        "timeout_seconds": "HTTP request timeout (default 8.0)",
    }

    def run(self, location: str = "", timeout_seconds: float = 8.0, **_: Any) -> ToolResult:
        city = location.strip()
        if not city or len(city) > 100:
            return ToolResult(
                tool_name=self.name,
                ok=False,
                error="A valid location string (1-100 chars) is required.",
                source="open-meteo",
            )

        try:
            with httpx.Client(timeout=timeout_seconds) as client:
                geo_resp = client.get(_GEOCODE_URL, params={"name": city, "count": 1, "format": "json"})
                geo_resp.raise_for_status()
                geo_data = geo_resp.json()
                results = geo_data.get("results") or []
                if not results:
                    return ToolResult(
                        tool_name=self.name,
                        ok=False,
                        error=f"Location '{city}' could not be geocoded.",
                        source="open-meteo",
                    )

                place = results[0]
                lat = place["latitude"]
                lon = place["longitude"]
                resolved_name = f"{place.get('name', city)}, {place.get('country', '')}".strip(", ")

                wx_resp = client.get(
                    _FORECAST_URL,
                    params={
                        "latitude": lat,
                        "longitude": lon,
                        "current": "temperature_2m,wind_speed_10m,weather_code",
                    },
                )
                wx_resp.raise_for_status()
                wx_data = wx_resp.json()
                current = wx_data.get("current") or {}

                return ToolResult(
                    tool_name=self.name,
                    ok=True,
                    data={
                        "location": resolved_name,
                        "latitude": lat,
                        "longitude": lon,
                        "temperature_c": current.get("temperature_2m"),
                        "wind_speed_kmh": current.get("wind_speed_10m"),
                        "weather_code": current.get("weather_code"),
                        "observed_at": current.get("time"),
                    },
                    summary=(
                        f"Weather in {resolved_name}: {current.get('temperature_2m')}°C, "
                        f"wind {current.get('wind_speed_10m')} km/h (Open-Meteo)."
                    ),
                    source="open-meteo",
                )
        except (httpx.TimeoutException, httpx.HTTPStatusError, httpx.RequestError, KeyError, ValueError) as exc:
            return ToolResult(
                tool_name=self.name,
                ok=False,
                error=f"Open-Meteo API request failed: {type(exc).__name__}: {exc}",
                source="open-meteo",
            )
