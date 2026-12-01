import time
import requests

API_BASE_URL = "http://127.0.0.1:8000"
_SESSION = requests.Session()
_FORECAST_CACHE = {}
_CACHE_TTL_SECONDS = 120

def fetch_ai_forecast(device_sn, days=7):
    cache_key = (device_sn, days)
    cached = _FORECAST_CACHE.get(cache_key)
    if cached and (time.time() - cached["ts"]) < _CACHE_TTL_SECONDS:
        return cached["data"]

    try:
        res = _SESSION.get(f"{API_BASE_URL}/api/forecast/breeding?device_sn={device_sn}&days_ahead={days}", timeout=30)
        if res.status_code == 200:
            data = res.json().get("forecast", [])
            if data:
                _FORECAST_CACHE[cache_key] = {"ts": time.time(), "data": data}
            return data
    except Exception:
        pass
    return []