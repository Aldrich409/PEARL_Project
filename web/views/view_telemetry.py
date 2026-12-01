import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import base64
import os
import requests
import datetime
import random

from api.telemetry_api import (
    fetch_latest_data,
    fetch_history_data,
    fetch_bio_audit,
    post_farmer_intervention,
    fetch_farmer_interventions,
    post_telemetry_data,
    _load_offline_cache,
    _save_offline_cache,
)
from api.device_api import fetch_devices
from utils.i18n import tr, render_friendly_tip

# =========================================================
# HELPER FUNCTIONS
# =========================================================
@st.cache_data(ttl=300, show_spinner=False)
def _fetch_raw_open_meteo():
    """Fetches raw current & 48-hour forecast data from Open-Meteo (cached 5 mins)."""
    url = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=14.5264&longitude=121.1558"
        "&current=temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m,precipitation"
        "&hourly=precipitation_probability,precipitation"
        "&forecast_days=3&timezone=Asia%2FManila"
    )
    res = requests.get(url, timeout=4)
    if res.status_code == 200:
        return res.json()
    return None

def fetch_current_weather():
    """Builds real-time weather + exact 24-hour rolling timeline starting from current local time (with offline cache fallback)."""
    now_dt = datetime.datetime.now()
    try:
        data = _fetch_raw_open_meteo()
        if data:
            current = dict(data.get("current", {}))
            hourly = data.get("hourly", {})
            probs = hourly.get("precipitation_probability", [])
            precips = hourly.get("precipitation", [])

            start_idx = now_dt.hour
            # Include current time (e.g. 2:48 PM) + the next 24 full hourly steps up to (now + 24h, e.g. 3:00 PM tomorrow)
            steps = 26 if now_dt.minute > 0 else 25
            end_idx = min(start_idx + steps, len(probs), len(precips))

            next_24_times = []
            next_24_probs = []
            next_24_precips = []
            base_hour_dt = now_dt.replace(minute=0, second=0, microsecond=0)

            for offset, idx in enumerate(range(start_idx, end_idx)):
                if offset == 0:
                    pt_dt = now_dt.replace(second=0, microsecond=0)
                else:
                    pt_dt = base_hour_dt + datetime.timedelta(hours=offset)
                next_24_times.append(pt_dt.isoformat())
                next_24_probs.append(int(probs[idx] or 0))
                next_24_precips.append(float(precips[idx] or 0.0))

            rain_24h_mm = round(sum(next_24_precips[:24]), 1)
            max_rain_prob = max(next_24_probs[:24]) if next_24_probs else 0

            peak_hour_label = "Next 24h"
            if next_24_probs:
                peak_i = next_24_probs.index(max(next_24_probs))
                if peak_i < len(next_24_times):
                    try:
                        dt_peak = datetime.datetime.fromisoformat(next_24_times[peak_i])
                        peak_hour_label = dt_peak.strftime("%I:%M %p")
                    except Exception:
                        peak_hour_label = next_24_times[peak_i]

            current["rain_24h_mm"] = rain_24h_mm
            current["max_rain_prob"] = max_rain_prob
            current["peak_hour_label"] = peak_hour_label
            current["window_start_label"] = now_dt.strftime("%I:%M %p")
            current["window_end_label"] = (
                datetime.datetime.fromisoformat(next_24_times[-1]).strftime("%I:%M %p (%b %d)")
                if next_24_times else "Tomorrow"
            )
            current["hourly_24h"] = {
                "time": next_24_times,
                "probability": next_24_probs,
                "precipitation_mm": next_24_precips,
            }
            cache = _load_offline_cache()
            cache["weather"] = current
            _save_offline_cache(cache)
            return current
    except Exception as e:
        print(f"Weather fetch error: {e}")
    cache = _load_offline_cache()
    return cache.get("weather")

def evaluate_rainfall_runoff_risk(weather, volume_m3):
    """Evaluates 24-hour rainfall & dike acid-runoff risk and calculates pre-emptive CaCO3 (Apog) buffer dosage."""
    if not weather:
        return None
    rain_mm = float(weather.get("rain_24h_mm", 0.0))
    rain_prob = int(weather.get("max_rain_prob", 0))
    peak_hr = weather.get("peak_hour_label", "Next 24h")

    if rain_mm >= 15.0 or rain_prob >= 75:
        lime_kg = round(volume_m3 * 0.10, 1)
        return {
            "level": "error",
            "badge": tr("HIGH RUNOFF RISK", "MATAAS NA PANGANIB SA ULAN"),
            "title": tr(
                f"🌧️ 24-HOUR HEAVY RAIN & ACID-RUNOFF WARNING (Peak around {peak_hr})",
                f"🌧️ BABALA SA MALAKAS NA ULAN AT ASIDO (Pinakamalakas bandang {peak_hr})"
            ),
            "summary": tr(
                f"Forecast: **{rain_mm:.1f} mm** cumulative rainfall (**{rain_prob}%** max probability) over Angono / Laguna de Bay. "
                f"Heavy rain washes acidic soil runoff into the pond, causing sudden pH drops and thermal turnover (*duong*).",
                f"Taya ng Panahon: **{rain_mm:.1f} mm** na ulan (**{rain_prob}%** posibilidad) sa Angono / Laguna de Bay. "
                f"Ang malakas na ulan ay maaaring magdala ng asido mula sa lupa at magpababa ng pH ng tubig."
            ),
            "action": tr(
                f"**Pre-Emptive Protocol:** Broadcast **{lime_kg} kg of Agricultural Lime (Apog / CaCO₃)** along pond dikes "
                f"for your **{volume_m3:.1f} m³** pond before peak rain ({peak_hr}), check overflow nets, and run paddlewheel aerators.",
                f"**Maagang Pag-iingat:** Maglagay ng **{lime_kg} kg na Apog (Agricultural Lime)** sa paligid ng pilapil "
                f"para sa **{volume_m3:.1f} m³** na palaisdaan bago bumuhos ang ulan ({peak_hr}), suriin ang mga lambat, at paandarin ang aerator."
            ),
            "lime_kg": lime_kg,
        }
    elif rain_mm >= 5.0 or rain_prob >= 45:
        lime_kg = round(volume_m3 * 0.05, 1)
        return {
            "level": "warning",
            "badge": tr("MODERATE RAIN WATCH", "KATAMTAMANG ULAN"),
            "title": tr(
                f"🌦️ 24-HOUR MODERATE RAINFALL & pH BUFFER WATCH (Peak around {peak_hr})",
                f"🌦️ PAALALA SA KATAMTAMANG ULAN AT pH NG TUBIG (Bandang {peak_hr})"
            ),
            "summary": tr(
                f"Forecast: **{rain_mm:.1f} mm** rainfall (**{rain_prob}%** max probability) expected in the next 24 hours. "
                f"Moderate surface runoff and cloud cover may slightly lower pond pH and afternoon Dissolved Oxygen.",
                f"Taya ng Panahon: **{rain_mm:.1f} mm** na ulan (**{rain_prob}%** posibilidad) sa susunod na 24 oras. "
                f"Maaaring bahagyang bumaba ang pH at oxygen sa hapon."
            ),
            "action": tr(
                f"**Pre-Emptive Protocol:** Prepare **{lime_kg} kg of Agricultural Lime (Apog)** as a standby pH buffer "
                f"for your **{volume_m3:.1f} m³** pond and reduce feeding by 25% during heavy rain showers.",
                f"**Maagang Pag-iingat:** Maghanda ng **{lime_kg} kg na Apog** bilang reserba para sa **{volume_m3:.1f} m³** na palaisdaan at bawasan ng 25% ang pakain habang umuulan."
            ),
            "lime_kg": lime_kg,
        }
    else:
        return {
            "level": "success",
            "badge": tr("LOW RUNOFF RISK", "MABABANG PANGANIB"),
            "title": tr(
                "☀️ 24-HOUR RAINFALL & ACID-RUNOFF OUTLOOK: CLEAR / STABLE",
                "☀️ TAYA NG ULAN SA 24 ORAS: MAAYOS AT LIGTAS ANG PANAHON"
            ),
            "summary": tr(
                f"Forecast: **{rain_mm:.1f} mm** cumulative rainfall (**{rain_prob}%** max probability) over the next 24 hours in Angono / Laguna de Bay.",
                f"Taya ng Panahon: **{rain_mm:.1f} mm** na ulan (**{rain_prob}%** posibilidad) sa susunod na 24 oras."
            ),
            "action": tr(
                "**Pre-Emptive Protocol:** Minimal acid-rain runoff or overflow risk. Maintain standard feeding and aeration schedule.",
                "**Maagang Pag-iingat:** Mababa ang panganib ng ulan. Ituloy ang karaniwang pagpapakain at paggamit ng aerator."
            ),
            "lime_kg": 0.0,
        }

def evaluate_environment(temp, ph, turb):
    if turb > 100:
        return "error", tr(
            "High Algal Bloom Risk — Water is very murky",
            "PANGANIB: Sobrang labo ng tubig (Mataas ang panganib ng lumot)"
        )
    if ph < 6.5 or ph > 9.0:
        return "error", tr(
            "Critical Water Warning — Unsafe pH level",
            "PANGANIB: Kritikal na antas ng asido o alkalina (pH) sa tubig"
        )
    if temp < 24 or temp > 35:
        return "error", tr(
            "Extreme Water Temperature — Fish are under stress",
            "PANGANIB: Sobrang init o lamig ng tubig para sa mga isda"
        )
    if turb > 80:
        return "warning", tr(
            "Approaching High Turbidity — Water starting to get murky",
            "BABALA: Nagsisimulang lumabo ang tubig"
        )
    if ph < 7.0 or ph > 8.5:
        return "warning", tr(
            "pH Level Imbalance — Monitor closely",
            "BABALA: Bahagyang hindi balanse ang antas ng pH"
        )
    if temp < 26 or temp > 33:
        return "warning", tr(
            "Temperature Stress — Outside ideal range",
            "BABALA: Hindi mainam ang temperatura ng tubig"
        )
    if 28 <= temp <= 31 and 7.0 <= ph <= 8.5 and turb <= 80:
        return "success", tr(
            "Optimal Breeding Environment — Great conditions for spawning",
            "MAAYOS: Maganda ang kondisyon ng tubig para sa pagpaparami ng isda"
        )
    return "info", tr(
        "System Stable — Water conditions are safe",
        "LIGTAS: Maayos at matatag ang kalagayan ng tubig"
    )

def calculate_risk_score(temp, ph, turb):
    score = 0
    if temp < 26 or temp > 33: score += 40
    elif temp < 28 or temp > 31: score += 20
    if ph < 6.5 or ph > 9.0: score += 50
    elif ph < 7.0 or ph > 8.5: score += 20
    if turb > 100: score += 40
    elif turb > 80: score += 20
    return min(score, 100)

def generate_harvest_certificate_html(audit_data):
    ha = audit_data["harvest_audit"]
    qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=140x140&data={ha['certificate_id']}-{audit_data['device_sn']}-Score:{ha['compliance_score_pct']}pct"
    
    logo_b64 = ""
    current_dir = os.path.dirname(os.path.abspath(__file__))
    parent_dir = os.path.dirname(current_dir)
    
    search_paths = [
        os.path.join(parent_dir, "assets", "pearl_logo(1).png"),
        "web/assets/pearl_logo(1).png",
        "assets/pearl_logo(1).png",
        "pearl_logo(1).png"
    ]
    
    for path in search_paths:
        if os.path.exists(path):
            with open(path, "rb") as f:
                logo_b64 = base64.b64encode(f.read()).decode("utf-8")
            break
            
    logo_tag = f'<img src="data:image/png;base64,{logo_b64}" style="height: 80px; vertical-align: middle; margin-right: 12px;" />' if logo_b64 else ''

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <title>PEARL Clean Water Harvest Certificate - {ha['certificate_id']}</title>
        <style>
            body {{ font-family: 'Segoe UI', Arial, sans-serif; background: #f1f5f9; padding: 30px; }}
            .cert-box {{ max-width: 750px; margin: auto; background: white; padding: 40px; border: 6px double #0284c7; border-radius: 12px; box-shadow: 0 10px 25px rgba(0,0,0,0.1); }}
            .header {{ text-align: center; border-bottom: 2px solid #e2e8f0; padding-bottom: 20px; }}
            .badge {{ display: inline-block; background: #10b981; color: white; padding: 6px 16px; border-radius: 20px; font-weight: bold; margin-top: 8px; }}
            .grid {{ display: flex; justify-content: space-between; align-items: stretch; margin-top: 25px; }}
            .metrics {{ width: 66%; }}
            .metrics table {{ width: 100%; border-collapse: collapse; }}
            .metrics td {{ padding: 8px 4px; border-bottom: 1px solid #f1f5f9; font-size: 14px; }}
            .qr-panel {{ width: 28%; text-align: center; border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px; display: flex; flex-direction: column; justify-content: center; align-items: center; }}
            .qr-panel img {{ max-width: 140px; height: auto; display: block; margin: 0 auto; }}
            .footer {{ margin-top: 30px; font-size: 12px; color: #64748b; text-align: center; }}
        </style>
    </head>
    <body>
        <div class="cert-box">
            <div class="header">
                <h1 style="margin:0; color:#0f172a; display: flex; align-items: center; justify-content: center;">
                    {logo_tag} P.E.A.R.L. AQUACULTURE QUALITY AUDIT
                </h1>
                <p style="margin:4px 0; color:#475569;">Predictive Environmental Analytics for Real-Time Logging</p>
                <div class="badge">{ha['grade']}</div>
            </div>
            <div class="grid">
                <div class="metrics">
                    <table>
                        <tr><td><b>Certificate ID:</b></td><td>{ha['certificate_id']}</td></tr>
                        <tr><td><b>Pond Name & Node:</b></td><td>{audit_data['pond_name']} ({audit_data['device_sn']})</td></tr>
                        <tr><td><b>Location:</b></td><td>{audit_data['location']}</td></tr>
                        <tr><td><b>Audit Date:</b></td><td>{ha['audit_date']} ({ha['records_audited']} Telemetry Cycles Verified)</td></tr>
                        <tr><td><b>14-Day Avg Turbidity:</b></td><td>{ha['avg_turbidity_ntu']} NTU (Threshold: &le; 80.0 NTU)</td></tr>
                        <tr><td><b>14-Day Avg pH & Temp:</b></td><td>pH {ha['avg_ph']} | {ha['avg_temp_c']} &deg;C</td></tr>
                        <tr><td><b>Clean-Water Compliance:</b></td><td><b>{ha['compliance_score_pct']}% Verified Off-Flavor Free</b></td></tr>
                    </table>
                </div>
                <div class="qr-panel">
                    <img src="{qr_url}" alt="Verification QR" />
                    <p style="font-size:11px; color:#334155; margin:8px 0 0 0;"><b>Scan to Verify</b><br>{ha['certificate_id']}</p>
                </div>
            </div>
            <div class="footer">
                Certified by the P.E.A.R.L. Automated Water-Quality & Algal Bloom Prevention Engine.<br>
                This document verifies that cultured Nile Tilapia were raised in low-turbidity water free from geosmin/MIB algal blooms (<i>lasang lumot</i>).
            </div>
        </div>
    </body>
    </html>
    """

# =========================================================
# REAL-TIME 2-SECOND STREAMING FRAGMENT
# =========================================================
def fragment_live(run_every=2):
    """Decorator supporting Streamlit fragment auto-refresh every 2 seconds."""
    if hasattr(st, "fragment"):
        return st.fragment(run_every=run_every)
    elif hasattr(st, "experimental_fragment"):
        return st.experimental_fragment(run_every=run_every)
    def identity(fn):
        return fn
    return identity

@fragment_live(run_every=2)
def render_live_telemetry_stream(active_device_sn, interventions=None):
    """
    Renders live sensor telemetry with automatic 2-second streaming updates.
    Re-executes independently without reloading the rest of the page.
    Strictly displays real hardware values stored from the ESP32-S3 node.
    """
    latest = fetch_latest_data(active_device_sn)
    history = fetch_history_data(active_device_sn, limit=50)
    now_str = datetime.datetime.now().strftime("%I:%M:%S %p")
    packet_ts = latest.get("timestamp", "No packet yet") if latest else "No packet yet"
    packet_id = f"#{latest.get('id')}" if latest and latest.get("id") else ""

    with st.container(border=True):
        # Header with 2-Second Live Status Indicator
        lh1, lh2 = st.columns([2.3, 1.7])
        with lh1:
            st.markdown(f"<div class='pearl-section-title'>🌊 {tr('Real-Time Sensor Telemetry Stream', 'Kasalukuyang Daloy ng Sukat ng Tubig')}</div>", unsafe_allow_html=True)
            st.markdown(f"<div class='pearl-section-subtitle'>{tr('ESP32-S3 Wireless Node Feed • Last Hardware Packet', 'Datos mula sa Sensor • Huling Kuha')} {packet_id}: <b>{packet_ts}</b></div>", unsafe_allow_html=True)
        with lh2:
            st.markdown(
                f"""
                <div style='text-align: right; margin-top: 4px;'>
                    <span style='background-color: #DCFCE7; color: #166534; border: 1px solid #86EFAC; padding: 6px 14px; border-radius: 9999px; font-size: 12.5px; font-weight: 700; display: inline-flex; align-items: center; gap: 8px;'>
                        <span style='height: 9px; width: 9px; background-color: #22C55E; border-radius: 50%; box-shadow: 0 0 6px #22C55E; display: inline-block;'></span>
                        {tr('2s LIVE STREAMING', 'LIVE NA PAGBABASA (2s)')} • {now_str}
                    </span>
                </div>
                """,
                unsafe_allow_html=True
            )

        if not latest:
            st.info(tr(
                f"⏳ Waiting for telemetry packets from node **{active_device_sn}**... Make sure the ESP32-S3 node is powered on and connected to Wi-Fi.",
                f"⏳ Naghihintay ng datos mula sa sensor **{active_device_sn}**... Siguraduhing nakabukas at nakakonekta sa Wi-Fi ang device."
            ))
            return

        t_val = latest.get('temperature', 0.0)
        ph_val = latest.get('ph', 0.0)
        turb_val = latest.get('turbidity', 0.0)
        wl_val = latest.get('water_level_cm', 0.0)

        # Real-Time AI Diagnostic Banner
        status_type, msg = evaluate_environment(t_val, ph_val, turb_val)
        diag_label = tr("LIVE SENSOR DIAGNOSTIC:", "PAGSUSURI NG TUBIG:")
        if status_type == "error":
            st.error(f"🚨 **{diag_label}** {msg}")
        elif status_type == "warning":
            st.warning(f"⚠️ **{diag_label}** {msg}")
        elif status_type == "success":
            st.success(f"✅ **{diag_label}** {msg}")
        else:
            st.info(f"ℹ️ **{diag_label}** {msg}")

        # Compute live deltas from previous read if available
        delta_t, delta_ph, delta_turb, delta_wl = None, None, None, None
        if history and len(history) >= 2:
            prev = history[-2]
            delta_t = round(t_val - prev.get('temperature', t_val), 1)
            delta_ph = round(ph_val - prev.get('ph', ph_val), 2)
            delta_turb = round(turb_val - prev.get('turbidity', turb_val), 1)
            delta_wl = round(wl_val - prev.get('water_level_cm', wl_val), 1)

        # 4 Live Metric KPI Cards (Temperature, pH, Water Level, Turbidity)
        stable_lbl = tr("Stable", "Matatag")
        mc1, mc2, mc3, mc4 = st.columns(4)
        with mc1:
            st.metric(
                tr("🌡️ Water Temp", "🌡️ Temperatura ng Tubig"),
                f"{t_val:.1f} °C",
                delta=f"{delta_t:+.1f} °C" if delta_t is not None and delta_t != 0 else stable_lbl,
                delta_color="normal" if 26 <= t_val <= 33 else "inverse"
            )
            st.caption(tr("Target Range: 26.0 – 33.0 °C", "Tamang Sukat: 26.0 – 33.0 °C"))

        with mc2:
            st.metric(
                tr("🧪 pH Level", "🧪 Antas ng pH"),
                f"{ph_val:.2f}",
                delta=f"{delta_ph:+.2f}" if delta_ph is not None and delta_ph != 0 else stable_lbl,
                delta_color="normal" if 7.0 <= ph_val <= 8.5 else "inverse"
            )
            st.caption(tr("Target Range: 7.0 – 8.5", "Tamang Sukat: 7.0 – 8.5"))

        with mc3:
            st.metric(
                tr("📏 Water Level", "📏 Lalim ng Tubig"),
                f"{wl_val:.1f} cm",
                delta=f"{delta_wl:+.1f} cm" if delta_wl is not None and delta_wl != 0 else stable_lbl
            )
            st.caption(tr("Ultrasonic Depth Transducer", "Sukat ng Lalim ng Tubig"))

        with mc4:
            st.metric(
                tr("🌊 Turbidity", "🌊 Labo ng Tubig"),
                f"{turb_val:.1f} NTU",
                delta=f"{delta_turb:+.1f} NTU" if delta_turb is not None and delta_turb != 0 else stable_lbl,
                delta_color="inverse" if turb_val > 80 else "normal"
            )
            st.caption(tr("Algal Threshold: ≤ 80 NTU", "Ligtas na Sukat: ≤ 80 NTU"))

        st.markdown("<div style='margin-bottom: 6px;'></div>", unsafe_allow_html=True)

        # Real-Time Charts with 5 Interactive Views
        if history:
            df = pd.DataFrame(history)
            df['timestamp'] = pd.to_datetime(df['timestamp'])
            df['risk_score'] = df.apply(lambda r: calculate_risk_score(r['temperature'], r['ph'], r['turbidity']), axis=1)

            tab1, tab2, tab3, tab4, tab5 = st.tabs([
                tr("📊 4-in-1 Live Sensor Grid", "📊 4-in-1 Sukat ng Sensor"),
                tr("🌡️ Temp & pH (Dual-Axis)", "🌡️ Temperatura at pH"),
                tr("📏 Water Level Depth (cm)", "📏 Lalim ng Tubig (cm)"),
                tr("🌊 Turbidity Murkiness (NTU)", "🌊 Labo ng Tubig (NTU)"),
                tr("🚨 Water Quality Risk Trend", "🚨 Antas ng Panganib sa Tubig")
            ])

            # TAB 1: 4-in-1 Synchronized Multi-Panel Grid
            with tab1:
                fig_grid = make_subplots(
                    rows=2, cols=2,
                    subplot_titles=(
                        "🌡️ Temperature (°C) [Red]",
                        "🧪 pH Level [Sky Blue]",
                        "📏 Water Level (cm) [Emerald Green]",
                        "🌊 Turbidity (NTU) [Amber]"
                    ),
                    vertical_spacing=0.18,
                    horizontal_spacing=0.08
                )

                fig_grid.add_trace(go.Scatter(
                    x=df['timestamp'], y=df['temperature'],
                    mode='lines+markers',
                    line=dict(color='#EF4444', width=2.5, shape='spline'),
                    marker=dict(size=4),
                    name='Temp (°C)'
                ), row=1, col=1)

                fig_grid.add_trace(go.Scatter(
                    x=df['timestamp'], y=df['ph'],
                    mode='lines+markers',
                    line=dict(color='#0EA5E9', width=2.5, shape='spline'),
                    marker=dict(size=4),
                    name='pH Level'
                ), row=1, col=2)

                fig_grid.add_trace(go.Scatter(
                    x=df['timestamp'], y=df['water_level_cm'],
                    mode='lines+markers',
                    line=dict(color='#10B981', width=2.5, shape='spline'),
                    marker=dict(size=4),
                    fill='tozeroy',
                    fillcolor='rgba(16, 185, 129, 0.12)',
                    name='Water Level (cm)'
                ), row=2, col=1)

                fig_grid.add_trace(go.Scatter(
                    x=df['timestamp'], y=df['turbidity'],
                    mode='lines+markers',
                    line=dict(color='#F59E0B', width=2.5, shape='spline'),
                    marker=dict(size=4),
                    name='Turbidity (NTU)'
                ), row=2, col=2)

                fig_grid.add_hline(
                    y=80, line_dash="dash", line_color="#EF4444",
                    annotation_text="80 NTU Lumot Alert",
                    annotation_position="top left",
                    row=2, col=2
                )

                fig_grid.update_layout(
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)',
                    height=370,
                    margin=dict(l=10, r=10, t=30, b=10),
                    showlegend=False,
                    hovermode="x unified"
                )
                fig_grid.update_xaxes(showgrid=True, gridcolor='rgba(148, 163, 184, 0.2)')
                fig_grid.update_yaxes(showgrid=True, gridcolor='rgba(148, 163, 184, 0.2)')
                st.plotly_chart(fig_grid, use_container_width=True, theme="streamlit", key=f"grid_{active_device_sn}")

            # TAB 2: Temp & pH Dual-Axis
            with tab2:
                fig_wq = make_subplots(specs=[[{"secondary_y": True}]])
                fig_wq.add_trace(go.Scatter(
                    x=df['timestamp'], y=df['temperature'],
                    name='Temperature (°C)',
                    mode='lines+markers',
                    line=dict(color='#EF4444', width=2.5, shape='spline'),
                    marker=dict(size=5)
                ), secondary_y=False)

                fig_wq.add_trace(go.Scatter(
                    x=df['timestamp'], y=df['ph'],
                    name='pH Level',
                    mode='lines+markers',
                    line=dict(color='#0EA5E9', width=2.5, shape='spline'),
                    marker=dict(size=5)
                ), secondary_y=True)

                if interventions:
                    for act in interventions:
                        act_ts = pd.to_datetime(act.get("timestamp"))
                        if act_ts >= df['timestamp'].min() and act_ts <= df['timestamp'].max():
                            fig_wq.add_vline(x=act_ts.timestamp() * 1000, line_width=1.5, line_dash="dash", line_color="#A855F7")

                fig_wq.update_layout(
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)',
                    margin=dict(l=10, r=10, t=10, b=10),
                    height=310,
                    hovermode="x unified",
                    xaxis=dict(showgrid=True, gridcolor='rgba(148, 163, 184, 0.2)'),
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5)
                )
                fig_wq.update_yaxes(title_text="Temperature (°C)", secondary_y=False, showgrid=True, gridcolor="rgba(148, 163, 184, 0.2)")
                fig_wq.update_yaxes(title_text="pH Level", secondary_y=True, showgrid=False)
                st.plotly_chart(fig_wq, use_container_width=True, theme="streamlit", key=f"wq_{active_device_sn}")

            # TAB 3: Water Level Depth (cm)
            with tab3:
                fig_wl = go.Figure()
                fig_wl.add_trace(go.Scatter(
                    x=df['timestamp'], y=df['water_level_cm'],
                    mode='lines+markers',
                    line=dict(color='#10B981', width=3, shape='spline'),
                    marker=dict(size=5),
                    fill='tozeroy',
                    fillcolor='rgba(16, 185, 129, 0.15)',
                    name='Water Level (cm)'
                ))
                fig_wl.update_layout(
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)',
                    margin=dict(l=10, r=10, t=10, b=10),
                    height=310,
                    hovermode="x unified",
                    xaxis=dict(showgrid=True, gridcolor='rgba(148, 163, 184, 0.2)'),
                    yaxis=dict(title="Depth (cm)", showgrid=True, gridcolor='rgba(148, 163, 184, 0.2)')
                )
                st.plotly_chart(fig_wl, use_container_width=True, theme="streamlit", key=f"wl_{active_device_sn}")

            # TAB 4: Turbidity Murkiness (NTU)
            with tab4:
                colors = ['#EF4444' if v > 100 else '#F59E0B' if v > 80 else '#38BDF8' for v in df['turbidity']]
                fig_turb = go.Figure(data=[
                    go.Bar(
                        x=df['timestamp'], y=df['turbidity'],
                        marker_color=colors,
                        name="Turbidity (NTU)"
                    )
                ])
                fig_turb.add_hline(
                    y=80, line_dash="dash", line_color="#EF4444",
                    annotation_text="80 NTU Algal Warning Threshold",
                    annotation_position="top left"
                )
                fig_turb.update_layout(
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)',
                    margin=dict(l=10, r=10, t=10, b=10),
                    height=310,
                    xaxis=dict(showgrid=False, title=""),
                    yaxis=dict(title="Turbidity (NTU)", showgrid=True, gridcolor='rgba(148, 163, 184, 0.2)')
                )
                st.plotly_chart(fig_turb, use_container_width=True, theme="streamlit", key=f"turb_{active_device_sn}")

            # TAB 5: Water Quality Risk Trend
            with tab5:
                fig_area = go.Figure()
                fig_area.add_hrect(y0=0, y1=20, fillcolor="#10B981", opacity=0.15, line_width=0, annotation_text="Optimal (<20)", annotation_position="top left", annotation_font_color="#10B981")
                fig_area.add_hrect(y0=20, y1=50, fillcolor="#F59E0B", opacity=0.15, line_width=0, annotation_text="Warning (20-50)", annotation_position="top left", annotation_font_color="#F59E0B")
                fig_area.add_hrect(y0=50, y1=100, fillcolor="#EF4444", opacity=0.15, line_width=0, annotation_text="Critical (>50)", annotation_position="top left", annotation_font_color="#EF4444")
                fig_area.add_trace(go.Scatter(
                    x=df['timestamp'], y=df['risk_score'],
                    mode='lines+markers',
                    line=dict(color='#38BDF8', width=2.5, shape='spline'),
                    marker=dict(size=5),
                    name="Risk Score"
                ))
                fig_area.update_layout(
                    paper_bgcolor='rgba(0,0,0,0)',
                    plot_bgcolor='rgba(0,0,0,0)',
                    margin=dict(l=10, r=10, t=10, b=10),
                    height=310,
                    xaxis=dict(showgrid=False, title=""),
                    yaxis=dict(showgrid=True, gridcolor='rgba(148, 163, 184, 0.2)', title="Risk Score (0-100)", range=[0, 100])
                )
                st.plotly_chart(fig_area, use_container_width=True, theme="streamlit", key=f"area_{active_device_sn}")

# =========================================================
# MAIN RENDER
# =========================================================
def render():
    active_device_sn = st.session_state.get("active_device_sn", None)
    
    if not active_device_sn:
        st.warning("No active node selected in the sidebar.")
        return

    devices = fetch_devices(st.session_state.user_id, st.session_state.role)
    active_device = next((d for d in devices if d['device_sn'] == active_device_sn), None)
    
    if not active_device:
        st.error("Device configuration not found.")
        return

    latest = fetch_latest_data(active_device_sn)
    bio_audit = fetch_bio_audit(active_device_sn)
    interventions = fetch_farmer_interventions(active_device_sn, limit=10)

    pond_name = active_device.get("pond_name", "Main Pond")
    location = active_device.get("location", "Angono, Rizal")
    fish_type = active_device.get("fish_type", "Tilapia")
    length, width, depth = float(active_device['length']), float(active_device['width']), float(active_device['depth'])
    volume = length * width * depth

    # =========================================================
    # EXECUTIVE PAGE HEADER + MICROCLIMATE STRIP
    # =========================================================
    st.markdown(
        f"""
        <div class="pearl-page-header">
            <div>
                <h1>📡 {tr('Live Pond Status', 'Kasalukuyang Kalagayan ng Palaisdaan')}</h1>
                <p>{tr('Easy real-time check of your pond water temperature, pH, depth, and clarity', 'Madaling pagsusuri ng init, pH, lalim, at linaw ng tubig sa palaisdaan')}</p>
            </div>
            <div style="display: flex; gap: 8px; flex-wrap: wrap;">
                <span class="pearl-header-badge">🏡 {pond_name}</span>
                <span class="pearl-header-badge">🐟 {fish_type}</span>
                <span class="pearl-header-badge">📍 {location}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )
    render_friendly_tip(
        "Green means your pond water is safe. Yellow means watch closely. Red means take action right away.",
        "Berde = Ligtas ang tubig. Dilaw = Bantayan ang palaisdaan. Pula = Kumilos agad para sa mga isda."
    )

    weather = fetch_current_weather()
    rain_risk = evaluate_rainfall_runoff_risk(weather, volume) if weather else None
    if weather:
        rain_24h = weather.get("rain_24h_mm", 0.0)
        rain_prob = weather.get("max_rain_prob", 0)
        wc1, wc2, wc3, wc4 = st.columns(4)
        with wc1:
            st.metric(f"🌤️ {tr('Surface Air Temp', 'Init ng Panahon')} ({location})", f"{weather.get('temperature_2m', '--')} °C")
        with wc2:
            st.metric(tr("💧 Relative Humidity", "💧 Halumigmig (Humidity)"), f"{weather.get('relative_humidity_2m', '--')} %")
        with wc3:
            st.metric(tr("🌬️ Surface Wind Speed", "🌬️ Bilis ng Hangin"), f"{weather.get('wind_speed_10m', '--')} km/h")
        with wc4:
            st.metric(
                tr("🌧️ 24h Rain & Runoff", "🌧️ Ulan sa 24 Oras"),
                f"{rain_24h:.1f} mm ({rain_prob}%)",
                delta=rain_risk["badge"] if rain_risk else tr("Stable", "Matatag"),
                delta_color="inverse" if rain_risk and rain_risk["level"] in ["error", "warning"] else "normal"
            )

        if rain_risk:
            banner_msg = f"**{rain_risk['title']}** — {rain_risk['summary']}\n\n🛡️ {rain_risk['action']}"
            if rain_risk["level"] == "error":
                st.error(banner_msg)
            elif rain_risk["level"] == "warning":
                st.warning(banner_msg)
            else:
                st.info(banner_msg)

            hourly_24h = weather.get("hourly_24h", {})
            if hourly_24h and hourly_24h.get("time"):
                win_start = weather.get("window_start_label", "Now")
                win_end = weather.get("window_end_label", "+24 Hours")
                with st.expander(
                    f"🌧️ View 24-Hour Hourly Rainfall & Acid-Runoff Forecast Timeline ({win_start} Today → {win_end} • Angono / Laguna de Bay)",
                    expanded=(rain_risk["level"] in ["error", "warning"]),
                ):
                    df_rain = pd.DataFrame({
                        "Hour": pd.to_datetime(hourly_24h["time"]),
                        "Rainfall (mm)": hourly_24h["precipitation_mm"],
                        "Rain Probability (%)": hourly_24h["probability"],
                    })
                    fig_rain = make_subplots(specs=[[{"secondary_y": True}]])
                    fig_rain.add_trace(
                        go.Bar(
                            x=df_rain["Hour"],
                            y=df_rain["Rainfall (mm)"],
                            name="Rainfall (mm/hr)",
                            marker_color="#0EA5E9",
                            opacity=0.75,
                        ),
                        secondary_y=False,
                    )
                    fig_rain.add_trace(
                        go.Scatter(
                            x=df_rain["Hour"],
                            y=df_rain["Rain Probability (%)"],
                            name="Rain Probability (%)",
                            mode="lines+markers",
                            line=dict(color="#F59E0B", width=2.5),
                        ),
                        secondary_y=True,
                    )
                    fig_rain.update_layout(
                        height=260,
                        margin=dict(l=10, r=10, t=28, b=10),
                        paper_bgcolor="rgba(0,0,0,0)",
                        plot_bgcolor="rgba(0,0,0,0)",
                        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
                        hovermode="x unified",
                    )
                    fig_rain.update_xaxes(
                        tickformat="%I:%M %p\n%b %d",
                        hoverformat="%b %d, %Y • %I:%M %p",
                    )
                    fig_rain.update_yaxes(title_text="Rainfall (mm)", rangemode="tozero", secondary_y=False)
                    fig_rain.update_yaxes(title_text="Probability (%)", range=[0, 105], secondary_y=True)
                    st.plotly_chart(fig_rain, use_container_width=True, theme="streamlit")

    # =========================================================
    # 1. REAL-TIME 2-SECOND STREAMING SECTION (FRAGMENT)
    # =========================================================
    render_live_telemetry_stream(active_device_sn, interventions)

    # Values for downstream static calculations and actions
    t_val = latest.get('temperature', 0.0) if latest else 0.0
    ph_val = latest.get('ph', 7.0) if latest else 7.0
    turb_val = latest.get('turbidity', 0.0) if latest else 0.0
    wl_val = latest.get('water_level_cm', 15.0) if latest else 15.0
    status_type, msg = evaluate_environment(t_val, ph_val, turb_val)

    # =========================================================
    # 2. TWO-COLUMN OPERATIONAL INTELLIGENCE WORKSPACE
    # =========================================================
    op_col_left, op_col_right = st.columns([1.35, 1.0])

    # LEFT COLUMN: Pond Specifications, Bio-Chemical Indicators & Remediation Action Log
    with op_col_left:
        with st.container(border=True):
            st.markdown(f"<div class='pearl-section-title'>📏 {tr('Pond Specifications & Volumetric Capacity', 'Sukat ng Palaisdaan at Dami ng Isda')}</div>", unsafe_allow_html=True)
            st.markdown(f"<div class='pearl-section-subtitle'>{tr('Registered pond dimensions and livestock count', 'Detalye ng palaisdaan at bilang ng alagang isda')}</div>", unsafe_allow_html=True)

            def custom_metric_box(label, value):
                return f"""
                <div class="pearl-spec-box">
                    <div class="pearl-spec-label">{label}</div>
                    <div class="pearl-spec-value">{value}</div>
                </div>
                """

            c1, c2, c3, c4, c5, c6 = st.columns(6)
            with c1: st.markdown(custom_metric_box(tr("Species", "Uri ng Isda"), fish_type), unsafe_allow_html=True)
            with c2: st.markdown(custom_metric_box(tr("Length", "Haba"), f"{length} m"), unsafe_allow_html=True)
            with c3: st.markdown(custom_metric_box(tr("Width", "Lapad"), f"{width} m"), unsafe_allow_html=True)
            with c4: st.markdown(custom_metric_box(tr("Depth", "Lalim"), f"{depth} m"), unsafe_allow_html=True)
            with c5: st.markdown(custom_metric_box(tr("Volume", "Laki (m³)"), f"{volume:.1f} m³"), unsafe_allow_html=True)
            with c6: st.markdown(custom_metric_box(tr("Stock", "Bilang ng Isda"), f"{active_device['fish_count']:,}"), unsafe_allow_html=True)

            if latest and bio_audit and "virtual_bio" in bio_audit:
                vb = bio_audit["virtual_bio"]
                st.markdown("<div style='margin-top: 16px;'></div>", unsafe_allow_html=True)
                st.markdown(f"<div class='pearl-section-title'>🧪 {tr('Derived Chemical & Oxygen Stress Indicators', 'Tinatayang Kemikal at Oxygen sa Tubig')}</div>", unsafe_allow_html=True)
                st.markdown(f"<div class='pearl-section-subtitle'>{tr('Computed via Emerson pKa Equilibrium & Henry\'s Law Solubility', 'Awtomatikong pagtaya ng lason na amonya (NH₃) at natunaw na oxygen')}</div>", unsafe_allow_html=True)
                bc1, bc2, bc3 = st.columns(3)
                bc1.metric(
                    tr("Un-ionized NH₃", "Nakakalasong NH₃"),
                    f"{vb['nh3_toxicity_percent']}% ({vb['estimated_nh3_mg_l']} mg/L)",
                    delta=vb['nh3_status'],
                    delta_color="inverse" if "Danger" in vb['nh3_status'] or "Warning" in vb['nh3_status'] else "normal"
                )
                bc2.metric(
                    tr("Est. Dissolved O₂", "Tinatayang Oxygen (O₂)"),
                    f"{vb['estimated_do_mg_l']} mg/L",
                    delta=vb['do_status'],
                    delta_color="inverse" if "Critical" in vb['do_status'] or "Stress" in vb['do_status'] else "normal"
                )
                dosage_summary = (
                    f"{vb['recommended_apog_kg']} kg {tr('Apog', 'Apog')}" if vb['recommended_apog_kg'] > 0
                    else f"{vb['recommended_water_exchange_m3']} m³ {tr('Flush', 'Palit-Tubig')}" if vb['recommended_water_exchange_m3'] > 0
                    else tr("No Dosage Needed", "Hindi Kailangan ng Lunas")
                )
                bc3.metric(
                    tr("Remediation Dosage", "Inirerekomendang Lunas"),
                    dosage_summary,
                    delta=f"{tr('Volume:', 'Sukat:')} {vb['volume_m3']} m³"
                )

        if latest:
            with st.expander(tr("🛠️ IPO Feedback Loop: Log Farmer Remediation Action", "🛠️ Magtala ng Ginawang Aksyon sa Palaisdaan"), expanded=(status_type in ["error", "warning"])):
                vb_data = bio_audit["virtual_bio"] if bio_audit else {"recommended_apog_kg": 75.0, "recommended_water_exchange_m3": 100.0, "volume_m3": volume}
                st.caption(tr(
                    f"Based on your **{vb_data['volume_m3']} m³** pond volume, logging an intervention records the exact timestamp of your remediation and tracks water recovery on the telemetry chart.",
                    f"Batay sa sukat ng iyong palaisdaan (**{vb_data['volume_m3']} m³**), maitatala dito ang oras ng iyong ginawang aksyon upang masubaybayan ang paggaling ng tubig."
                ))
                with st.form(f"intervention_form_{active_device_sn}"):
                    ic1, ic2 = st.columns(2)
                    action_options = [
                        tr(f"Applied Agricultural Lime / Apog ({vb_data['recommended_apog_kg'] or round(volume*0.15, 1)} kg)", f"Naglagay ng Apog / Agricultural Lime ({vb_data['recommended_apog_kg'] or round(volume*0.15, 1)} kg)"),
                        tr(f"Pre-Emptive Acid-Rain Runoff Buffer: Applied Dike Lime ({round(volume*0.10, 1)} kg)", f"Pag-iwas sa Asido ng Ulan: Naglagay ng Apog sa Pilapil ({round(volume*0.10, 1)} kg)"),
                        tr(f"Performed 20% Fresh Water Exchange ({vb_data['recommended_water_exchange_m3'] or round(volume*0.20, 1)} m³)", f"Nagpalit ng 20% na Sariwang Tubig ({vb_data['recommended_water_exchange_m3'] or round(volume*0.20, 1)} m³)"),
                        tr("Reduced Fish Feeding Rate by 50% (Algal Bloom Control)", "Binawasan ng 50% ang Pakain (Kontrol sa Lumot)"),
                        tr("Activated Emergency Paddlewheel / Aerators", "Binuksan ang Aerator / Panghalo ng Tubig"),
                        tr("Installed Breeding Hapas / Spawning Nets", "Naglagay ng Lambat / Hapa para sa Pangingitlog")
                    ]
                    chosen_action = ic1.selectbox(tr("Select Intervention Performed", "Piliin ang Ginawang Aksyon"), action_options)
                    custom_notes = ic2.text_input(tr("Exact Dosage / Notes", "Dami o Tala"), value=f"{volume:.1f} m³")
                    
                    if st.form_submit_button(tr("✅ Log Action Taken", "✅ I-save ang Ginawang Aksyon"), type="primary", use_container_width=True):
                        payload = {
                            "device_sn": active_device_sn,
                            "username": st.session_state.get("username", "farmer"),
                            "action_taken": chosen_action,
                            "recommended_dosage": custom_notes,
                            "ph_at_action": float(ph_val),
                            "temp_at_action": float(t_val),
                            "turb_at_action": float(turb_val)
                        }
                        if post_farmer_intervention(payload):
                            st.success(tr("Intervention logged! Vertical marker added to the telemetry chart.", "Naitala na ang iyong aksyon!"))
                            st.rerun()
                        else:
                            st.error(tr("Failed to log intervention.", "Hindi nai-save ang aksyon."))

    # RIGHT COLUMN: AI Diagnostic Summary & Off-Flavor (Lumot) Harvest Quality Audit Certificate
    with op_col_right:
        if latest:
            with st.container(border=True):
                st.markdown(f"<div class='pearl-section-title'>🤖 {tr('Meta Prophet AI Diagnostic Status', 'Pagsusuri ng AI sa Kalidad ng Tubig')}</div>", unsafe_allow_html=True)
                st.markdown(f"<div class='pearl-section-subtitle'>{tr('Real-Time Environmental Classification', 'Kasalukuyang kalagayan ng palaisdaan')}</div>", unsafe_allow_html=True)
                if status_type == "error": st.error(f"🚨 **{msg}**")
                elif status_type == "warning": st.warning(f"⚠️ **{msg}**")
                elif status_type == "success": st.success(f"✅ **{msg}**")
                else: st.info(f"ℹ️ **{msg}**")

        if bio_audit and "harvest_audit" in bio_audit:
            ha = bio_audit["harvest_audit"]
            with st.container(border=True):
                st.markdown(f"<div class='pearl-section-title'>🏆 {tr('Off-Flavor (Lumot) Free Harvest Audit', 'Sertipiko sa Malinis na Ani (Walang Lasang Lumot)')}</div>", unsafe_allow_html=True)
                st.markdown(f"<div class='pearl-section-subtitle'>{tr('14-Day Water Clarity Verification & Buyer Certificate', '14-araw na beripikasyon ng linaw ng tubig bago mag-ani')}</div>", unsafe_allow_html=True)

                if ha["is_off_flavor_free"]:
                    st.success(f"✅ **{ha['grade']}** — {tr('Certificate ID:', 'ID ng Sertipiko:')} `{ha['certificate_id']}`")
                else:
                    st.warning(f"⚠️ **{ha['grade']}** — {tr('Audit ID:', 'ID ng Pagsusuri:')} `{ha['certificate_id']}`")

                hc1, hc2 = st.columns([2.2, 1])
                with hc1:
                    st.markdown(
                        f"**{tr('14-Day Clarity Compliance:', '14-Araw na Pagsunod sa Linaw:')}** `{ha['compliance_score_pct']}%`\n\n"
                        f"- **{tr('Audited Cycles:', 'Sinuring Tala:')}** {ha['records_audited']}\n"
                        f"- **{tr('Avg Turbidity:', 'Karaniwang Labo:')}** {ha['avg_turbidity_ntu']} NTU (≤80 NTU)\n"
                        f"- **{tr('Avg pH Level:', 'Karaniwang pH:')}** {ha['avg_ph']}"
                    )
                    st.caption(tr(
                        "Proves your cultured fish were maintained below the 80 NTU algal threshold prior to harvest to prevent muddy off-flavor (*lasang lumot*).",
                        "Patunay na napanatiling malinis (≤80 NTU) ang tubig ng isda bago anihin upang maiwasan ang *lasang lumot*."
                    ))
                with hc2:
                    qr_img_url = f"https://api.qrserver.com/v1/create-qr-code/?size=140x140&data={ha['certificate_id']}-{active_device_sn}-Score:{ha['compliance_score_pct']}pct"
                    st.image(qr_img_url, caption=ha['certificate_id'], width=120)

                cert_html = generate_harvest_certificate_html(bio_audit)
                st.download_button(
                    label=tr("📜 Download Printable Clean-Water Harvest Certificate", "📜 I-download ang Sertipiko ng Malinis na Ani"),
                    data=cert_html.encode("utf-8"),
                    file_name=f"{ha['certificate_id']}_{active_device_sn}.html",
                    mime="text/html",
                    type="primary",
                    use_container_width=True
                )

    # =========================================================
    # 2B. FULL-WIDTH RECENT REMEDIATION FEEDBACK LOGS CARD
    # =========================================================
    if latest and interventions:
        with st.container(border=True):
            st.markdown(f"<div class='pearl-section-title'>📋 {tr('Recent Remediation Feedback Logs', 'Mga Huling Ginawang Aksyon sa Palaisdaan')}</div>", unsafe_allow_html=True)
            st.markdown(f"<div class='pearl-section-subtitle'>{tr('Historical audit trail of farmer interventions and water parameters at the time of action', 'Talaan ng mga ginawang lunas at sukat ng tubig nang isagawa ito')}</div>", unsafe_allow_html=True)
            df_int = pd.DataFrame(interventions)[["timestamp", "username", "action_taken", "recommended_dosage", "ph_at_action", "temp_at_action", "turb_at_action"]]
            df_int.columns = ["Timestamp", "User", "Action Taken", "Dosage / Notes", "pH", "Temp (°C)", "Turbidity (NTU)"]
            st.dataframe(df_int, use_container_width=True, hide_index=True)

    # =========================================================
    # 3. ADMIN NETWORK PRIORITY: FARMER RISK RANKINGS
    # =========================================================
    if st.session_state.role == "admin":
        with st.container(border=True):
            st.markdown("<div class='pearl-section-title'>🚨 Network Priority: Farmer Risk Rankings</div>", unsafe_allow_html=True)
            st.markdown("<div class='pearl-section-subtitle'>Real-time composite environmental risk across all monitored ponds</div>", unsafe_allow_html=True)
            farmer_risks = []
            for dev in devices:
                dev_latest = fetch_latest_data(dev['device_sn'])
                if dev_latest:
                    risk = calculate_risk_score(dev_latest.get('temperature', 0), dev_latest.get('ph', 0), dev_latest.get('turbidity', 0))
                    farmer_name = dev.get('username') or f"Farmer {dev.get('owner_id')}"
                    farmer_risks.append({
                        "Farmer": f"{farmer_name} ({dev['pond_name']})",
                        "Risk Score": risk,
                        "Status": "Danger" if risk >= 50 else "Warning" if risk >= 20 else "Stable"
                    })
            if farmer_risks:
                df_risk = pd.DataFrame(farmer_risks).sort_values(by="Risk Score", ascending=True)
                fig_risk = px.bar(
                    df_risk, x="Risk Score", y="Farmer", color="Status",
                    color_discrete_map={"Danger": "#EF4444", "Warning": "#F59E0B", "Stable": "#10B981"},
                    orientation='h', text="Risk Score"
                )
                fig_risk.update_layout(margin=dict(l=0, r=0, t=10, b=0), height=max(220, len(farmer_risks) * 38))
                st.plotly_chart(fig_risk, use_container_width=True, theme="streamlit", key="admin_farmer_risk_rank_bottom")
