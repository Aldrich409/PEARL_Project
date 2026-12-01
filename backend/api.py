from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from prophet import Prophet
import pandas as pd
import sqlite3
import datetime
import time
import math
import hashlib
import os

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pearl_data.db')

app = FastAPI(title="PEARL API Gateway")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =========================================================
# --- DATABASE INITIALIZATION (WITH CLEAN SEEDING)      ---
# =========================================================
def get_db_conn():
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn

def init_db():
    conn = get_db_conn()
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE, password TEXT, role TEXT)''')
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS devices (
        device_sn TEXT PRIMARY KEY, owner_id INTEGER, pond_name TEXT, location TEXT DEFAULT '', 
        length REAL DEFAULT 25.0, width REAL DEFAULT 20.0, depth REAL DEFAULT 1.0, 
        alert_phone TEXT DEFAULT '', alert_level TEXT DEFAULT 'Critical', 
        sleep_interval INTEGER DEFAULT 30, ph_offset REAL DEFAULT 0.0, 
        turb_offset REAL DEFAULT 0.0, fish_count INTEGER DEFAULT 0,
        fish_type TEXT DEFAULT 'Tilapia',
        temp_norm_min REAL DEFAULT 26.0, temp_norm_max REAL DEFAULT 33.0,
        temp_danger_min REAL DEFAULT 24.0, temp_danger_max REAL DEFAULT 35.0,
        ph_norm_min REAL DEFAULT 7.0, ph_norm_max REAL DEFAULT 8.5,
        ph_danger_min REAL DEFAULT 6.5, ph_danger_max REAL DEFAULT 9.0,
        turb_norm_max REAL DEFAULT 80.0, turb_danger_max REAL DEFAULT 100.0)''')
    
    # Auto-migrate: ensure all columns exist in devices table
    existing_cols = [c[1] for c in cursor.execute("PRAGMA table_info(devices)").fetchall()]
    new_cols = [
        ("fish_type", "TEXT DEFAULT 'Tilapia'"),
        ("temp_norm_min", "REAL DEFAULT 26.0"),
        ("temp_norm_max", "REAL DEFAULT 33.0"),
        ("temp_danger_min", "REAL DEFAULT 24.0"),
        ("temp_danger_max", "REAL DEFAULT 35.0"),
        ("ph_norm_min", "REAL DEFAULT 7.0"),
        ("ph_norm_max", "REAL DEFAULT 8.5"),
        ("ph_danger_min", "REAL DEFAULT 6.5"),
        ("ph_danger_max", "REAL DEFAULT 9.0"),
        ("turb_norm_max", "REAL DEFAULT 80.0"),
        ("turb_danger_max", "REAL DEFAULT 100.0"),
    ]
    for col_name, col_def in new_cols:
        if col_name not in existing_cols:
            cursor.execute(f"ALTER TABLE devices ADD COLUMN {col_name} {col_def}")
    
    cursor.execute('''CREATE TABLE IF NOT EXISTS telemetry (
        id INTEGER PRIMARY KEY AUTOINCREMENT, device_sn TEXT, ph REAL, temperature REAL, 
        turbidity REAL, water_level_cm REAL DEFAULT 15.0, timestamp DATETIME)''')

    # NEW TABLE 1: IPO Feedback Loop - Farmer Interventions Log
    cursor.execute('''CREATE TABLE IF NOT EXISTS interventions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        device_sn TEXT,
        username TEXT,
        action_taken TEXT,
        recommended_dosage TEXT,
        ph_at_action REAL,
        temp_at_action REAL,
        turb_at_action REAL,
        timestamp DATETIME
    )''')

    cursor.execute('''CREATE TABLE IF NOT EXISTS fish_profiles (
        id INTEGER PRIMARY KEY AUTOINCREMENT, fish_name TEXT UNIQUE,
        temp_norm_min REAL, temp_norm_max REAL, temp_danger_min REAL, temp_danger_max REAL,
        ph_norm_min REAL, ph_norm_max REAL, ph_danger_min REAL, ph_danger_max REAL,
        turb_norm_max REAL, turb_danger_max REAL, suggestion_text TEXT
    )''')
    
    # NEW TABLE 2: ISO/IEC 25010 Performance Efficiency Telemetry Log
    cursor.execute('''CREATE TABLE IF NOT EXISTS performance_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        endpoint TEXT,
        method TEXT,
        operation_category TEXT,
        execution_time_ms REAL,
        status_code INTEGER,
        timestamp DATETIME
    )''')
    
    # Create ONLY the admin and your specific ESP32 device
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] == 0:
        cursor.execute("INSERT INTO users (username, password, role) VALUES ('admin', 'admin123', 'admin')")
        cursor.execute(
            "INSERT INTO devices (device_sn, owner_id, pond_name, location, length, width, depth, fish_count) VALUES (?, ?, ?, ?, 25.0, 20.0, 1.0, 500)", 
            ("PEARL-ESP32S3-001", 1, "Main Production Pond", "Angono, Rizal")
        )
    conn.commit()
    conn.close()

init_db()

# =========================================================
# --- ISO/IEC 25010 PERFORMANCE EFFICIENCY MIDDLEWARE ---
# =========================================================
@app.middleware("http")
async def log_iso25010_performance(request: Request, call_next):
    start_time = time.perf_counter()
    response = await call_next(request)
    execution_ms = round((time.perf_counter() - start_time) * 1000, 2)
    
    path = request.url.path
    if path.startswith("/api") and path != "/api/admin/performance":
        if "telemetry" in path and request.method == "POST":
            category = "IoT Telemetry Ingestion"
        elif "forecast" in path:
            category = "Prophet AI Prediction"
        elif "bio-audit" in path:
            category = "Virtual Bio & Harvest Audit"
        elif "interventions" in path:
            category = "IPO Feedback Action Log"
        else:
            category = "Dashboard Data Retrieval"
            
        try:
            # Skip writing a DB log on every 2-second polling GET so SQLite stays lock-free for ESP32 ingestion
            if not (request.method == "GET" and path in ["/api/telemetry/latest", "/api/telemetry/history"]):
                conn = get_db_conn()
                cursor = conn.cursor()
                ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                cursor.execute(
                    "INSERT INTO performance_logs (endpoint, method, operation_category, execution_time_ms, status_code, timestamp) VALUES (?, ?, ?, ?, ?, ?)",
                    (path, request.method, category, execution_ms, response.status_code, ts)
                )
                conn.commit()
                conn.close()
        except Exception:
            pass
            
    response.headers["X-Process-Time-Ms"] = str(execution_ms)
    return response

# =========================================================
# --- PYDANTIC SCHEMAS ---
# =========================================================
class LoginData(BaseModel):
    username: str
    password: str

class SensorData(BaseModel):
    device_sn: str
    ph: float
    temperature: float
    turbidity: float
    water_level_cm: float = 15.0
    age_seconds: Optional[int] = 0
    offline_synced: Optional[bool] = False

class DeviceSettings(BaseModel):
    device_sn: str
    pond_name: str
    location: str = ""
    length: float
    width: float
    depth: float
    fish_count: int
    alert_phone: str
    alert_level: str
    sleep_interval: int
    ph_offset: float
    turb_offset: float
    fish_type: str = "Tilapia"
    temp_norm_min: float = 26.0
    temp_norm_max: float = 33.0
    temp_danger_min: float = 24.0
    temp_danger_max: float = 35.0
    ph_norm_min: float = 7.0
    ph_norm_max: float = 8.5
    ph_danger_min: float = 6.5
    ph_danger_max: float = 9.0
    turb_norm_max: float = 80.0
    turb_danger_max: float = 100.0

class FishProfile(BaseModel):
    fish_name: str
    temp_norm_min: float
    temp_norm_max: float
    temp_danger_min: float
    temp_danger_max: float
    ph_norm_min: float
    ph_norm_max: float
    ph_danger_min: float
    ph_danger_max: float
    turb_norm_max: float
    turb_danger_max: float
    suggestion_text: str = ""

# UPDATED ACCOUNT DATA MODEL
class AccountData(BaseModel):
    username: str
    password: str
    role: str = "farmer"
    device_sn: Optional[str] = ""  # <-- ADDED
    pond_name: str = "Main Pond"
    location: str = ""
    length: float = 25.0
    width: float = 20.0
    depth: float = 1.0
    fish_count: int = 500
    alert_phone: str = ""

class InterventionData(BaseModel):
    device_sn: str
    username: str
    action_taken: str
    recommended_dosage: str
    ph_at_action: float
    temp_at_action: float
    turb_at_action: float

# =========================================================
# --- BIOLOGICAL & CHEMICAL ESTIMATION ENGINE ---
# =========================================================
def compute_virtual_bio_indicators(temp_c: float, ph: float, turb_ntu: float, length: float = 25.0, width: float = 20.0, depth: float = 1.0):
    """
    1. Emerson et al. Formula for Un-ionized Ammonia (NH3) Fraction:
       pKa = 0.09018 + (2729.92 / (273.15 + Temp_C))
       nh3_fraction = 1 / (10^(pKa - pH) + 1)
    2. Theoretical Dissolved Oxygen (DO) Saturation & Algal Respiration Stress:
       Approximates freshwater DO saturation (mg/L) from temperature and deducts nocturnal algal demand from high turbidity.
    3. Volumetric Remediation Math (L x W x D).
    """
    temp_k = 273.15 + max(temp_c, 0.0)
    pka = 0.09018 + (2729.92 / temp_k)
    nh3_fraction = 1.0 / (math.pow(10, (pka - ph)) + 1.0)
    nh3_percent = round(nh3_fraction * 100, 2)
    
    estimated_toxic_nh3_mg_l = round(1.5 * nh3_fraction, 3)
    if estimated_toxic_nh3_mg_l >= 0.05 or nh3_percent >= 10.0:
        nh3_status = "Danger (Toxic NH3 Spike)"
    elif estimated_toxic_nh3_mg_l >= 0.02 or nh3_percent >= 3.0:
        nh3_status = "Warning (Elevated NH3 Conversion)"
    else:
        nh3_status = "Safe (Ionized NH4+ Dominant)"

    do_saturation = 14.62 - (0.3898 * temp_c) + (0.006969 * (temp_c ** 2)) - (0.00005897 * (temp_c ** 3))
    turbidity_oxygen_penalty = max(0.0, (turb_ntu - 40.0) * 0.025)
    estimated_do_mg_l = round(max(1.0, do_saturation - turbidity_oxygen_penalty), 2)
    
    if estimated_do_mg_l < 4.0:
        do_status = "Critical Hypoxia Risk (Buksan ang Aerator)"
    elif estimated_do_mg_l < 5.5:
        do_status = "Moderate Oxygen Stress"
    else:
        do_status = "Optimal Oxygen Saturation"

    volume_m3 = round(length * width * depth, 1)
    apog_kg = round(volume_m3 * 0.15, 1) if ph < 6.5 else 0.0
    water_exchange_m3 = round(volume_m3 * 0.20, 1) if (ph < 6.5 or ph > 9.0 or turb_ntu > 80 or temp_c > 33.0) else 0.0

    return {
        "nh3_toxicity_percent": nh3_percent,
        "estimated_nh3_mg_l": estimated_toxic_nh3_mg_l,
        "nh3_status": nh3_status,
        "estimated_do_mg_l": estimated_do_mg_l,
        "do_status": do_status,
        "volume_m3": volume_m3,
        "recommended_apog_kg": apog_kg,
        "recommended_water_exchange_m3": water_exchange_m3
    }

# =========================================================
# --- STANDARD AUTH, TELEMETRY & DEVICE ENDPOINTS ---
# =========================================================
@app.post("/api/login")
async def login(data: LoginData):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, role FROM users WHERE username=? AND password=?", (data.username, data.password))
    user = cursor.fetchone()
    conn.close()
    if user:
        return {"id": user[0], "username": user[1], "role": user[2]}
    raise HTTPException(status_code=401, detail="Invalid credentials")

@app.post("/api/telemetry")
async def receive_data(data: SensorData):
    age_sec = max(0, int(data.age_seconds or 0))
    if data.offline_synced and age_sec < 10:
        age_sec = 60  # Ensure offline-synced records from prior boots never overshadow live readings
    capture_dt = datetime.datetime.now() - datetime.timedelta(seconds=age_sec)
    ts = capture_dt.strftime("%Y-%m-%d %H:%M:%S")
    conn = get_db_conn()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO telemetry (device_sn, ph, temperature, turbidity, water_level_cm, timestamp) VALUES (?, ?, ?, ?, ?, ?)", 
        (data.device_sn, round(float(data.ph), 2), round(float(data.temperature), 1), round(float(data.turbidity), 1), round(float(data.water_level_cm), 1), ts)
    )
    conn.commit()
    conn.close()
    return {"status": "success", "timestamp": ts, "offline_synced": bool(data.offline_synced or age_sec > 0)}

@app.get("/api/devices")
async def get_devices(user_id: int = 1, role: str = "admin"):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    columns = """d.device_sn, d.owner_id, d.pond_name, d.location, d.length, d.width, d.depth, 
                 d.alert_phone, d.alert_level, d.sleep_interval, d.ph_offset, d.turb_offset, 
                 d.fish_count, d.fish_type, d.temp_norm_min, d.temp_norm_max, d.temp_danger_min, 
                 d.temp_danger_max, d.ph_norm_min, d.ph_norm_max, d.ph_danger_min, d.ph_danger_max, 
                 d.turb_norm_max, d.turb_danger_max, COALESCE(u.username, 'Farmer ' || d.owner_id)"""
    
    if role.lower() == 'admin':
        cursor.execute(f"SELECT {columns} FROM devices d LEFT JOIN users u ON d.owner_id = u.id")
    else:
        cursor.execute(f"SELECT {columns} FROM devices d LEFT JOIN users u ON d.owner_id = u.id WHERE d.owner_id=?", (user_id,))
        
    rows = [{
        "device_sn": r[0], "owner_id": r[1], "pond_name": r[2], "location": r[3],
        "length": r[4], "width": r[5], "depth": r[6], "alert_phone": r[7],
        "alert_level": r[8], "sleep_interval": r[9], "ph_offset": r[10],
        "turb_offset": r[11], "fish_count": r[12], "fish_type": r[13],
        "temp_norm_min": r[14], "temp_norm_max": r[15], "temp_danger_min": r[16], "temp_danger_max": r[17],
        "ph_norm_min": r[18], "ph_norm_max": r[19], "ph_danger_min": r[20], "ph_danger_max": r[21],
        "turb_norm_max": r[22], "turb_danger_max": r[23], "username": r[24]
    } for r in cursor.fetchall()]
    conn.close()
    return rows

@app.put("/api/devices/update")
async def update_device(data: DeviceSettings):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        UPDATE devices 
        SET pond_name=?, location=?, length=?, width=?, depth=?, fish_count=?, 
            alert_phone=?, alert_level=?, sleep_interval=?, ph_offset=?, turb_offset=?,
            fish_type=?, temp_norm_min=?, temp_norm_max=?, temp_danger_min=?, temp_danger_max=?,
            ph_norm_min=?, ph_norm_max=?, ph_danger_min=?, ph_danger_max=?, turb_norm_max=?, turb_danger_max=?
        WHERE device_sn=?
    ''', (data.pond_name, data.location, data.length, data.width, data.depth, data.fish_count,
          data.alert_phone, data.alert_level, data.sleep_interval, data.ph_offset, data.turb_offset,
          data.fish_type, data.temp_norm_min, data.temp_norm_max, data.temp_danger_min, data.temp_danger_max,
          data.ph_norm_min, data.ph_norm_max, data.ph_danger_min, data.ph_danger_max, data.turb_norm_max, data.turb_danger_max, 
          data.device_sn))
    conn.commit()
    conn.close()
    return {"status": "success"}

@app.get("/api/admin/accounts")
async def get_all_accounts():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT u.id, u.username, u.role, d.device_sn, d.pond_name, d.location, d.length, d.width, d.depth, d.fish_count, d.alert_phone 
        FROM users u 
        LEFT JOIN devices d ON u.id = d.owner_id
    ''')
    rows = cursor.fetchall()
    conn.close()
    return [{
        "id": r[0], "username": r[1], "role": r[2], "device_sn": r[3],
        "pond_name": r[4], "location": r[5], "length": r[6], "width": r[7],
        "depth": r[8], "fish_count": r[9], "alert_phone": r[10]
    } for r in rows]


# =========================================================
# --- FISH SPECIES LIBRARY ENDPOINTS ---
# =========================================================
@app.get("/api/fish-profiles")
async def get_fish_profiles():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT fish_name, temp_norm_min, temp_norm_max, temp_danger_min, temp_danger_max, ph_norm_min, ph_norm_max, ph_danger_min, ph_danger_max, turb_norm_max, turb_danger_max, suggestion_text FROM fish_profiles")
    rows = cursor.fetchall()
    conn.close()
    return [{
        "fish_name": r[0], "temp_norm_min": r[1], "temp_norm_max": r[2], "temp_danger_min": r[3], "temp_danger_max": r[4],
        "ph_norm_min": r[5], "ph_norm_max": r[6], "ph_danger_min": r[7], "ph_danger_max": r[8],
        "turb_norm_max": r[9], "turb_danger_max": r[10], "suggestion_text": r[11]
    } for r in rows]

@app.post("/api/fish-profiles")
async def save_fish_profile(data: FishProfile):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO fish_profiles (fish_name, temp_norm_min, temp_norm_max, temp_danger_min, temp_danger_max, ph_norm_min, ph_norm_max, ph_danger_min, ph_danger_max, turb_norm_max, turb_danger_max, suggestion_text)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(fish_name) DO UPDATE SET 
            temp_norm_min=excluded.temp_norm_min, temp_norm_max=excluded.temp_norm_max,
            temp_danger_min=excluded.temp_danger_min, temp_danger_max=excluded.temp_danger_max,
            ph_norm_min=excluded.ph_norm_min, ph_norm_max=excluded.ph_norm_max,
            ph_danger_min=excluded.ph_danger_min, ph_danger_max=excluded.ph_danger_max,
            turb_norm_max=excluded.turb_norm_max, turb_danger_max=excluded.turb_danger_max,
            suggestion_text=excluded.suggestion_text
    ''', (data.fish_name, data.temp_norm_min, data.temp_norm_max, data.temp_danger_min, data.temp_danger_max,
          data.ph_norm_min, data.ph_norm_max, data.ph_danger_min, data.ph_danger_max,
          data.turb_norm_max, data.turb_danger_max, data.suggestion_text))
    conn.commit()
    conn.close()
    return {"status": "success"}

# UPDATED ACCOUNT CREATION ENDPOINT
@app.post("/api/admin/accounts/create")
async def create_account(data: AccountData):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    try:
        cursor.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)", (data.username, data.password, data.role))
        user_id = cursor.lastrowid
        
        # Link or create a monitoring node for farmer accounts
        if data.role == "farmer":
            dev_sn = data.device_sn.strip() if data.device_sn and data.device_sn.strip() else f"PEARL-ESP32S3-{user_id:03d}"
            # Check if device already exists in the database
            cursor.execute("SELECT device_sn FROM devices WHERE device_sn = ?", (dev_sn,))
            if cursor.fetchone():
                # Transfer existing device to the new user
                cursor.execute('''
                    UPDATE devices 
                    SET owner_id=?, pond_name=?, location=?, length=?, width=?, depth=?, fish_count=?, alert_phone=?
                    WHERE device_sn=?
                ''', (user_id, data.pond_name, data.location, data.length, data.width, data.depth, data.fish_count, data.alert_phone, dev_sn))
            else:
                # Insert brand new device
                cursor.execute('''
                    INSERT INTO devices (device_sn, owner_id, pond_name, location, length, width, depth, fish_count, alert_phone)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (dev_sn, user_id, data.pond_name, data.location, data.length, data.width, data.depth, data.fish_count, data.alert_phone))
                
        conn.commit()
        return {"status": "success", "user_id": user_id}
    except Exception as e:
        conn.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    finally:
        conn.close()

@app.delete("/api/admin/accounts/{user_id}")
async def delete_account(user_id: int):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM users WHERE id = ?", (user_id,))
    cursor.execute("DELETE FROM devices WHERE owner_id = ?", (user_id,))
    conn.commit()
    conn.close()
    return {"status": "success"}

@app.get("/api/telemetry/latest")
async def get_latest(device_sn: str):
    conn = get_db_conn()
    cursor = conn.cursor()
    cursor.execute("SELECT temperature, ph, turbidity, water_level_cm, timestamp, id FROM telemetry WHERE device_sn = ? ORDER BY timestamp DESC, id DESC LIMIT 1", (device_sn,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return {
            "temperature": round(float(row[0]), 1),
            "ph": round(float(row[1]), 2),
            "turbidity": round(float(row[2]), 1),
            "water_level_cm": round(float(row[3]), 1),
            "timestamp": row[4],
            "id": row[5]
        }
    raise HTTPException(status_code=404, detail="No data found")

@app.get("/api/telemetry/history")
async def get_history(device_sn: str, limit: int = 50):
    conn = get_db_conn()
    cursor = conn.cursor()
    cursor.execute("SELECT temperature, ph, turbidity, water_level_cm, timestamp FROM telemetry WHERE device_sn = ? ORDER BY timestamp DESC, id DESC LIMIT ?", (device_sn, limit))
    rows = cursor.fetchall()
    conn.close()
    rows.reverse()
    return [{
        "temperature": round(float(r[0]), 1),
        "ph": round(float(r[1]), 2),
        "turbidity": round(float(r[2]), 1),
        "water_level_cm": round(float(r[3]), 1),
        "timestamp": r[4]
    } for r in rows]

# =========================================================
# --- NEW ENDPOINT 1: VIRTUAL BIO-ESTIMATOR & LUMOT AUDIT ---
# =========================================================
@app.get("/api/telemetry/bio-audit")
async def get_bio_and_harvest_audit(device_sn: str):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    cursor.execute("SELECT pond_name, location, length, width, depth, fish_count FROM devices WHERE device_sn = ?", (device_sn,))
    dev = cursor.fetchone()
    if not dev:
        conn.close()
        raise HTTPException(status_code=404, detail="Device not found")
    pond_name, location, length, width, depth, fish_count = dev

    cursor.execute("SELECT temperature, ph, turbidity, water_level_cm, timestamp FROM telemetry WHERE device_sn = ? ORDER BY id DESC LIMIT 56", (device_sn,))
    rows = cursor.fetchall()
    conn.close()

    if not rows:
        raise HTTPException(status_code=404, detail="No telemetry records found")

    latest_temp, latest_ph, latest_turb, latest_wl, latest_ts = rows[0]
    bio_metrics = compute_virtual_bio_indicators(latest_temp, latest_ph, latest_turb, length, width, depth)

    total_logs = len(rows)
    clean_turb_logs = sum(1 for r in rows if r[2] <= 80.0)
    stable_ph_logs = sum(1 for r in rows if 6.5 <= r[1] <= 8.8)
    avg_turb = round(sum(r[2] for r in rows) / total_logs, 1)
    avg_ph = round(sum(r[1] for r in rows) / total_logs, 2)
    avg_temp = round(sum(r[0] for r in rows) / total_logs, 1)

    compliance_score = round(((clean_turb_logs * 0.7) + (stable_ph_logs * 0.3)) / total_logs * 100, 1)
    is_harvest_ready = compliance_score >= 85.0 and latest_turb <= 80.0

    audit_date = datetime.datetime.now().strftime("%Y-%m-%d")
    raw_token = f"{device_sn}|{pond_name}|{compliance_score}|{audit_date}"
    cert_id = "PEARL-CERT-" + hashlib.sha256(raw_token.encode()).hexdigest()[:10].upper()

    return {
        "device_sn": device_sn,
        "pond_name": pond_name,
        "location": location or "Angono, Rizal",
        "fish_count": fish_count,
        "latest_timestamp": latest_ts,
        "virtual_bio": bio_metrics,
        "harvest_audit": {
            "records_audited": total_logs,
            "avg_turbidity_ntu": avg_turb,
            "avg_ph": avg_ph,
            "avg_temp_c": avg_temp,
            "compliance_score_pct": compliance_score,
            "is_off_flavor_free": is_harvest_ready,
            "grade": "GRADE A: Off-Flavor (Lumot) Free" if is_harvest_ready else "HOLD HARVEST: Depuration / Water Flushing Needed",
            "certificate_id": cert_id,
            "audit_date": audit_date
        }
    }

# =========================================================
# --- NEW ENDPOINT 2: FARMER INTERVENTION FEEDBACK LOOP ---
# =========================================================
@app.post("/api/interventions")
async def log_farmer_intervention(data: InterventionData):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO interventions (device_sn, username, action_taken, recommended_dosage, ph_at_action, temp_at_action, turb_at_action, timestamp)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (data.device_sn, data.username, data.action_taken, data.recommended_dosage, data.ph_at_action, data.temp_at_action, data.turb_at_action, ts))
    conn.commit()
    conn.close()
    return {"status": "success", "timestamp": ts}

@app.get("/api/interventions")
async def get_farmer_interventions(device_sn: str, limit: int = 20):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, device_sn, username, action_taken, recommended_dosage, ph_at_action, temp_at_action, turb_at_action, timestamp
        FROM interventions
        WHERE device_sn = ?
        ORDER BY id DESC LIMIT ?
    ''', (device_sn, limit))
    rows = cursor.fetchall()
    conn.close()
    return [{
        "id": r[0], "device_sn": r[1], "username": r[2], "action_taken": r[3],
        "recommended_dosage": r[4], "ph_at_action": r[5], "temp_at_action": r[6],
        "turb_at_action": r[7], "timestamp": r[8]
    } for r in rows]

# =========================================================
# --- NEW ENDPOINT 3: ISO/IEC 25010 PERFORMANCE LOGS ---
# =========================================================
@app.get("/api/admin/performance")
async def get_iso25010_performance_logs(limit: int = 200):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT id, endpoint, method, operation_category, execution_time_ms, status_code, timestamp
        FROM performance_logs
        ORDER BY id DESC LIMIT ?
    ''', (limit,))
    rows = cursor.fetchall()
    conn.close()
    return [{
        "id": r[0], "endpoint": r[1], "method": r[2], "operation_category": r[3],
        "execution_time_ms": r[4], "status_code": r[5], "timestamp": r[6]
    } for r in rows]

# =========================================================
# --- PROPHET AI BREEDING FORECAST ENGINE ---
# =========================================================
def evaluate_tilapia_environment(temp: float, ph: float, turb: float):
    if turb > 100:
        return (
            "High Algal Bloom Risk / Panganib ng Mabilis na Pagdami ng Algae",
            "WARNING: Reduce feeding by 50% to cut nutrients. Increase aeration immediately.\n"
            "BABALA: Bawasan ang pakain ng 50% upang mabawasan ang dumi sa tubig. Paganahin agad ang aerator."
        )
    if ph < 6.5 or ph > 9.0 or temp < 24.0 or temp > 35.0:
        return (
            "Critical Water Warning / PANGANIB sa Kalidad ng Tubig",
            "DANGER: Immediate action required! Halt feeding, turn on all aerators, and prepare a 20% water exchange.\n"
            "PANGANIB: Kailangan ng agarang aksyon! Itigil ang pagpapakain, buksan ang lahat ng aerator, at magpalit ng 20% ng tubig."
        )
    if 28 <= temp <= 31 and 6.5 <= ph <= 9.0:
        return (
            "Optimal Breeding / Magandang Panahon sa Pagpaparami",
            "NORMAL: Conditions ideal for spawning. Maintain current feed rate and minimize pond disturbances.\n"
            "NORMAL: Maganda ang kondisyon para sa pangingitlog ng isda. Panatilihin ang dami ng pakain at huwag gaanong istorbohin ang palaisdaan."
        )
    return (
        "System Stable / Maayos ang Kalagayan ng Tubig",
        "NORMAL: Parameters are safe but not triggering breeding. Continue standard operations.\n"
        "NORMAL: Ligtas ang kalidad ng tubig ngunit hindi pa perpekto para sa pagpaparami. Ituloy ang karaniwang alaga."
    )

@app.get("/api/forecast/breeding")
async def get_breeding_forecast(device_sn: str, days_ahead: int = 3):
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(f"SELECT timestamp as ds, temperature, ph, turbidity FROM telemetry WHERE device_sn='{device_sn}'", conn)
    conn.close()
    
    if len(df) < 10:
        raise HTTPException(status_code=400, detail="Insufficient telemetry data.")

    df['ds'] = pd.to_datetime(df['ds'])
    df = df.sort_values('ds').reset_index(drop=True)

    # Filter out extreme hardware disconnect spikes before fitting Prophet
    df['temperature'] = df['temperature'].clip(lower=24.0, upper=35.0)
    df['ph'] = df['ph'].clip(lower=6.0, upper=9.5)
    df['turbidity'] = df['turbidity'].clip(lower=5.0, upper=120.0)

    # Downsample high-frequency 2s telemetry so Prophet fits in <1s instead of timing out
    if len(df) > 250:
        df_hourly = df.set_index('ds')[['temperature', 'ph', 'turbidity']].resample('1h').mean().dropna().reset_index()
        if len(df_hourly) >= 15:
            df = df_hourly
        else:
            df_5min = df.set_index('ds')[['temperature', 'ph', 'turbidity']].resample('5min').mean().dropna().reset_index()
            df = df_5min if len(df_5min) >= 15 else df.tail(250).reset_index(drop=True)

    span_hours = (df['ds'].max() - df['ds'].min()).total_seconds() / 3600.0
    use_daily = span_hours >= 48.0

    # 1. Temperature Forecast (Saturating Logistic Growth bounded to 24.0 - 35.0 °C)
    df_t = df[['ds', 'temperature']].rename(columns={'temperature': 'y'}).copy()
    df_t['floor'] = 24.0
    df_t['cap'] = 35.0
    m_temp = Prophet(growth='logistic', daily_seasonality=use_daily, changepoint_prior_scale=0.01).fit(df_t)
    future_t = m_temp.make_future_dataframe(periods=days_ahead, freq='D')
    future_t['floor'] = 24.0
    future_t['cap'] = 35.0
    forecast_temp = m_temp.predict(future_t)[['ds', 'yhat']].tail(days_ahead)

    # 2. pH Forecast (Saturating Logistic Growth bounded to 6.0 - 9.5 pH)
    df_ph = df[['ds', 'ph']].rename(columns={'ph': 'y'}).copy()
    df_ph['floor'] = 6.0
    df_ph['cap'] = 9.5
    m_ph = Prophet(growth='logistic', daily_seasonality=use_daily, changepoint_prior_scale=0.01).fit(df_ph)
    future_ph = m_ph.make_future_dataframe(periods=days_ahead, freq='D')
    future_ph['floor'] = 6.0
    future_ph['cap'] = 9.5
    forecast_ph = m_ph.predict(future_ph)[['ds', 'yhat']].tail(days_ahead)

    # 3. Turbidity Forecast (Saturating Logistic Growth bounded to 5.0 - 120.0 NTU)
    df_tb = df[['ds', 'turbidity']].rename(columns={'turbidity': 'y'}).copy()
    df_tb['floor'] = 5.0
    df_tb['cap'] = 120.0
    m_turb = Prophet(growth='logistic', daily_seasonality=use_daily, changepoint_prior_scale=0.01).fit(df_tb)
    future_tb = m_turb.make_future_dataframe(periods=days_ahead, freq='D')
    future_tb['floor'] = 5.0
    future_tb['cap'] = 120.0
    forecast_turb = m_turb.predict(future_tb)[['ds', 'yhat']].tail(days_ahead)

    forecast_results = []
    for i in range(days_ahead):
        raw_t = float(forecast_temp.iloc[i]['yhat'])
        raw_ph = float(forecast_ph.iloc[i]['yhat'])
        raw_tb = float(forecast_turb.iloc[i]['yhat'])

        pred_temp = round(max(24.0, min(35.0, raw_t)), 1)
        pred_ph = round(max(6.0, min(9.5, raw_ph)), 2)
        pred_turb = round(max(5.0, min(120.0, raw_tb)), 1)
        date_str = forecast_temp.iloc[i]['ds'].strftime('%Y-%m-%d')
        
        status, action = evaluate_tilapia_environment(pred_temp, pred_ph, pred_turb)
        
        forecast_results.append({
            "date": date_str,
            "predicted_temperature": pred_temp,
            "predicted_ph": pred_ph,
            "predicted_turbidity": pred_turb,
            "status": status,
            "action_required": action
        })

    return {"device_sn": device_sn, "forecast": forecast_results}