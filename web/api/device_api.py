import os
import json
import requests
import streamlit as st

API_BASE_URL = "http://127.0.0.1:8000"
DEVICE_CACHE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".device_cache.json")
_SESSION = requests.Session()

def _load_device_cache():
    if os.path.exists(DEVICE_CACHE_FILE):
        try:
            with open(DEVICE_CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"devices": {}, "pending_updates": []}

def _save_device_cache(data):
    try:
        with open(DEVICE_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f)
    except Exception:
        pass

@st.cache_data(ttl=20, show_spinner=False)
def fetch_devices(user_id, role):
    key = f"{user_id}_{role}"
    try:
        res = _SESSION.get(f"{API_BASE_URL}/api/devices?user_id={user_id}&role={role}", timeout=3)
        if res.status_code == 200:
            devices = res.json()
            cache = _load_device_cache()
            cache.setdefault("devices", {})[key] = devices
            # Flush any pending offline settings updates
            pending = cache.get("pending_updates", [])
            if pending:
                rem = []
                for p in pending:
                    try:
                        r = _SESSION.put(f"{API_BASE_URL}/api/devices/update", json=p, timeout=3)
                        if r.status_code != 200:
                            rem.append(p)
                    except Exception:
                        rem.append(p)
                cache["pending_updates"] = rem
            _save_device_cache(cache)
            return devices
    except Exception:
        pass
    cache = _load_device_cache()
    return cache.get("devices", {}).get(key, [])

def update_device_settings(payload):
    fetch_devices.clear()
    try:
        res = _SESSION.put(f"{API_BASE_URL}/api/devices/update", json=payload, timeout=3)
        if res.status_code == 200:
            return True
    except Exception:
        pass
    cache = _load_device_cache()
    cache.setdefault("pending_updates", []).append(payload)
    _save_device_cache(cache)
    return True

def fetch_fish_profiles():
    # Returns built-in Nile Tilapia aquaculture parameters for settings presets
    return [
        {"fish_type": "Nile Tilapia (Standard)", "temp_min": 26.0, "temp_max": 30.0, "ph_min": 6.5, "ph_max": 8.5, "turb_max": 80.0},
        {"fish_type": "Nile Tilapia (Fingerlings)", "temp_min": 28.0, "temp_max": 32.0, "ph_min": 7.0, "ph_max": 8.0, "turb_max": 50.0}
    ]

def fetch_fish_suggestion(fish_name):
    # Simulates fetching an AI suggestion or matching a library preset
    fish_name_lower = fish_name.lower()
    
    if 'tilapia' in fish_name_lower:
        return {
            'fish_name': fish_name,
            'temp_norm_min': 26.0, 'temp_norm_max': 33.0, 'temp_danger_min': 24.0, 'temp_danger_max': 35.0,
            'ph_norm_min': 7.0, 'ph_norm_max': 8.5, 'ph_danger_min': 6.5, 'ph_danger_max': 9.0,
            'turb_norm_max': 80.0, 'turb_danger_max': 100.0,
            'suggestion_text': f'📘 BFAR/FAO Guide ({fish_name}): Optimal spawning and growth at 26–33°C, pH 7.0–8.5, and turbidity ≤80 NTU.'
        }
    elif 'bangus' in fish_name_lower or 'milkfish' in fish_name_lower:
        return {
            'fish_name': fish_name,
            'temp_norm_min': 25.0, 'temp_norm_max': 32.0, 'temp_danger_min': 22.0, 'temp_danger_max': 35.0,
            'ph_norm_min': 7.0, 'ph_norm_max': 8.5, 'ph_danger_min': 6.5, 'ph_danger_max': 9.0,
            'turb_norm_max': 85.0, 'turb_danger_max': 110.0,
            'suggestion_text': f'📘 BFAR/SEAFDEC Guide ({fish_name}): Thrives at 25–32°C and pH 7.0–8.5. Highly sensitive to DO drops when turbidity >110 NTU.'
        }
    elif 'catfish' in fish_name_lower or 'hito' in fish_name_lower:
        return {
            'fish_name': fish_name,
            'temp_norm_min': 26.0, 'temp_norm_max': 32.0, 'temp_danger_min': 22.0, 'temp_danger_max': 36.0,
            'ph_norm_min': 6.5, 'ph_norm_max': 8.0, 'ph_danger_min': 5.5, 'ph_danger_max': 9.0,
            'turb_norm_max': 100.0, 'turb_danger_max': 140.0,
            'suggestion_text': f'📘 BFAR Guide ({fish_name}): Tolerates murky water up to 100 NTU and pH 6.5–8.0. Extreme pH harms scaleless skin.'
        }
    elif 'carp' in fish_name_lower or 'karpa' in fish_name_lower:
        return {
            'fish_name': fish_name,
            'temp_norm_min': 24.0, 'temp_norm_max': 30.0, 'temp_danger_min': 20.0, 'temp_danger_max': 34.0,
            'ph_norm_min': 7.0, 'ph_norm_max': 8.5, 'ph_danger_min': 6.0, 'ph_danger_max': 9.0,
            'turb_norm_max': 90.0, 'turb_danger_max': 120.0,
            'suggestion_text': f'📘 FAO Guide ({fish_name}): Prefers 24–30°C and pH 7.0–8.5. Bottom feeding naturally stirs sediment.'
        }
    elif 'prawn' in fish_name_lower or 'ulang' in fish_name_lower:
        return {
            'fish_name': fish_name,
            'temp_norm_min': 28.0, 'temp_norm_max': 31.0, 'temp_danger_min': 24.0, 'temp_danger_max': 34.0,
            'ph_norm_min': 7.0, 'ph_norm_max': 8.5, 'ph_danger_min': 6.5, 'ph_danger_max': 9.0,
            'turb_norm_max': 60.0, 'turb_danger_max': 85.0,
            'suggestion_text': f'📘 BFAR Guide ({fish_name}): Needs clear water (≤60 NTU) and pH 7.0–8.5 for healthy shell molting.'
        }
    
    return {
        'fish_name': fish_name,
        'temp_norm_min': 26.0, 'temp_norm_max': 32.0, 'temp_danger_min': 23.0, 'temp_danger_max': 35.0,
        'ph_norm_min': 6.8, 'ph_norm_max': 8.5, 'ph_danger_min': 6.0, 'ph_danger_max': 9.0,
        'turb_norm_max': 80.0, 'turb_danger_max': 110.0,
        'suggestion_text': f'🤖 AI Guide ({fish_name}): Recommended tropical freshwater range is 26–32°C, pH 6.8–8.5, and turbidity ≤80 NTU.'
    }

def save_fish_profile(payload):
    try:
        res = requests.post(f"{API_BASE_URL}/api/fish-profiles", json=payload)
        return res.status_code == 200
    except:
        return False