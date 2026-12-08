"""Open-Meteo forecasts, cached per location and refreshed in the background.

A sleep request never waits for the network once a location is known: the
refresher thread keeps each recently used location fresh, and a failed
refresh keeps serving the last good forecast.
"""

import json
import logging
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass

log = logging.getLogger("weather")

API = "https://api.open-meteo.com/v1/forecast"
USER_AGENT = "sleep-dashboard/0.1 (+https://github.com/)"
KEEP_REQUESTED = 48 * 3600  # stop refreshing a location nobody asked for in 48 h


@dataclass
class Forecast:
    fetched: float
    data: dict

    @property
    def utc_offset(self) -> int:
        return int(self.data.get("utc_offset_seconds", 0))


class WeatherCache:
    def __init__(self, ttl: int):
        self.ttl = ttl
        self._lock = threading.Lock()
        self._items: dict[tuple, Forecast] = {}
        self._requested: dict[tuple, float] = {}
        threading.Thread(target=self._refresher, name="weather-refresh", daemon=True).start()

    @staticmethod
    def key(lat: float, lon: float, unit: str) -> tuple:
        return (round(lat, 3), round(lon, 3), unit)

    def get(self, lat: float, lon: float, unit: str) -> Forecast | None:
        k = self.key(lat, lon, unit)
        with self._lock:
            self._requested[k] = time.time()
            item = self._items.get(k)
        if item is None:
            item = self._fetch(k, timeout=6)
        return item

    def _fetch(self, k: tuple, timeout: float) -> Forecast | None:
        lat, lon, unit = k
        q = {
            "latitude": lat,
            "longitude": lon,
            "current": "temperature_2m,weather_code,is_day",
            "hourly": "temperature_2m,precipitation_probability,weather_code,is_day",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min",
            "timezone": "auto",
            "forecast_days": 4,
            "temperature_unit": "fahrenheit" if unit == "f" else "celsius",
        }
        url = API + "?" + urllib.parse.urlencode(q)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.load(r)
            if "current" not in data or "hourly" not in data or "daily" not in data:
                raise ValueError("incomplete response")
        except Exception as e:  # keep serving the previous forecast
            log.warning("forecast fetch failed for %s: %s", k, e)
            with self._lock:
                return self._items.get(k)
        item = Forecast(time.time(), data)
        with self._lock:
            self._items[k] = item
        log.info("forecast updated for %s", k)
        return item

    def _refresher(self) -> None:
        while True:
            time.sleep(60)
            now = time.time()
            with self._lock:
                for k, t in list(self._requested.items()):
                    if now - t > KEEP_REQUESTED:
                        self._requested.pop(k, None)
                        self._items.pop(k, None)
                due = [k for k in self._requested if now - self._items.get(k, Forecast(0, {})).fetched > self.ttl]
            for k in due:
                self._fetch(k, timeout=15)
