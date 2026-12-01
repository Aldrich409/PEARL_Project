import os
import json
import datetime
import requests
import streamlit as st

API_BASE_URL = "http://127.0.0.1:8000"
OFFLINE_CACHE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".offline_cache.json")
_SESSION = requests.Session()
_HAS_PENDING_OFFLINE = None

def _load_offline_cache():
    if os.path.exists(OFFLINE_CACHE_FILE):
        try:
            with open(OFFLINE_CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {
        "latest": {},
        "history": {},
        "bio_audit": {},
        "interventions": {},
        "weather": None,
        "telemetry_queue": [],
        "interventions_queue": [],
    }

def _save_offline_cache(cache_data):
    try:
        with open(OFFLINE_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache_data, f)
    except Exception:
        pass

def sync_offline_queues():
    """Automatically flushes any offline-saved telemetry or farmer interventions once backend is reachable."""
    global _HAS_PENDING_OFFLINE
    if _HAS_PENDING_OFFLINE is False:
        return 0
    cache = _load_offline_cache()
    t_queue = cache.get("telemetry_queue", [])
    i_queue = cache.get("interventions_queue", [])
    if not t_queue and not i_queue:
        _HAS_PENDING_OFFLINE = False
        return 0

    synced = 0
    remaining_t = []
    for item in t_queue:
        try:
            res = _SESSION.post(f"{API_BASE_URL}/api/telemetry", json=item, timeout=2)
            if res.status_code == 200:
                synced += 1
            else:
                remaining_t.append(item)
        except Exception:
            remaining_t.append(item)

    remaining_i = []
    for item in i_queue:
        try:
            res = _SESSION.post(f"{API_BASE_URL}/api/interventions", json=item, timeout=3)
            if res.status_code == 200:
                synced += 1
            else:
                remaining_i.append(item)
        except Exception:
            remaining_i.append(item)

    if synced > 0:
        cache["telemetry_queue"] = remaining_t
        cache["interventions_queue"] = remaining_i
        _save_offline_cache(cache)
    _HAS_PENDING_OFFLINE = bool(remaining_t or remaining_i)
    return synced

def fetch_latest_data(device_sn):
    try:
        res = _SESSION.get(f"{API_BASE_URL}/api/telemetry/latest?device_sn={device_sn}", timeout=3)
        if res.status_code == 200:
            data = res.json()
            cache = _load_offline_cache()
            cache.setdefault("latest", {})[device_sn] = data
            _save_offline_cache(cache)
            sync_offline_queues()
            return data
    except Exception:
        pass
    cache = _load_offline_cache()
    return cache.get("latest", {}).get(device_sn)

def post_telemetry_data(device_sn, temperature, ph, turbidity, water_level_cm):
    global _HAS_PENDING_OFFLINE
    payload = {
        "device_sn": device_sn,
        "temperature": round(float(temperature), 1),
        "ph": round(float(ph), 2),
        "turbidity": round(float(turbidity), 1),
        "water_level_cm": round(float(water_level_cm), 1),
    }
    try:
        res = _SESSION.post(f"{API_BASE_URL}/api/telemetry", json=payload, timeout=2)
        if res.status_code == 200:
            sync_offline_queues()
            return True
    except Exception:
        pass
    cache = _load_offline_cache()
    payload["offline_synced"] = True
    cache.setdefault("telemetry_queue", []).append(payload)
    _save_offline_cache(cache)
    _HAS_PENDING_OFFLINE = True
    return True

def fetch_history_data(device_sn, limit=30):
    try:
        res = _SESSION.get(f"{API_BASE_URL}/api/telemetry/history?device_sn={device_sn}&limit={limit}", timeout=5)
        if res.status_code == 200:
            data = res.json()
            if limit <= 120:
                cache = _load_offline_cache()
                cache.setdefault("history", {})[device_sn] = data
                _save_offline_cache(cache)
            return data
    except Exception:
        pass
    cache = _load_offline_cache()
    return cache.get("history", {}).get(device_sn, [])

@st.cache_data(ttl=10, show_spinner=False)
def fetch_bio_audit(device_sn):
    try:
        res = _SESSION.get(f"{API_BASE_URL}/api/telemetry/bio-audit?device_sn={device_sn}", timeout=4)
        if res.status_code == 200:
            data = res.json()
            cache = _load_offline_cache()
            cache.setdefault("bio_audit", {})[device_sn] = data
            _save_offline_cache(cache)
            return data
    except Exception:
        pass
    cache = _load_offline_cache()
    return cache.get("bio_audit", {}).get(device_sn)

def post_farmer_intervention(payload):
    global _HAS_PENDING_OFFLINE
    fetch_farmer_interventions.clear()
    try:
        res = _SESSION.post(f"{API_BASE_URL}/api/interventions", json=payload, timeout=4)
        if res.status_code == 200:
            sync_offline_queues()
            return True
    except Exception:
        pass
    cache = _load_offline_cache()
    cache.setdefault("interventions_queue", []).append(payload)
    # Also prepend to local cached interventions list so farmer sees it immediately offline
    dev_sn = payload.get("device_sn", "PEARL-ESP32S3-001")
    offline_entry = dict(payload)
    offline_entry["timestamp"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S (Offline Saved)")
    cache.setdefault("interventions", {}).setdefault(dev_sn, []).insert(0, offline_entry)
    _save_offline_cache(cache)
    _HAS_PENDING_OFFLINE = True
    return True

@st.cache_data(ttl=10, show_spinner=False)
def fetch_farmer_interventions(device_sn, limit=20):
    try:
        res = _SESSION.get(f"{API_BASE_URL}/api/interventions?device_sn={device_sn}&limit={limit}", timeout=4)
        if res.status_code == 200:
            data = res.json()
            cache = _load_offline_cache()
            cache.setdefault("interventions", {})[device_sn] = data
            _save_offline_cache(cache)
            return data
    except Exception:
        pass
    cache = _load_offline_cache()
    return cache.get("interventions", {}).get(device_sn, [])

@st.cache_data(ttl=10, show_spinner=False)
def fetch_iso25010_performance(limit=200):
    try:
        res = _SESSION.get(f"{API_BASE_URL}/api/admin/performance?limit={limit}", timeout=4)
        return res.json() if res.status_code == 200 else []
    except Exception:
        return []
