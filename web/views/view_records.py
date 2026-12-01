import streamlit as st
import pandas as pd
import plotly.express as px
import datetime

from api.telemetry_api import fetch_history_data, fetch_latest_data, fetch_iso25010_performance
from api.device_api import fetch_devices
from utils.i18n import tr, render_friendly_tip

def calculate_risk_score(temp, ph, turb):
    score = 0
    if temp < 26 or temp > 33: score += 40
    elif temp < 28 or temp > 31: score += 20
    if ph < 6.5 or ph > 9.0: score += 50
    elif ph < 7.0 or ph > 8.5: score += 20
    if turb > 100: score += 40
    elif turb > 80: score += 20
    return min(score, 100)

def render():
    st.markdown(
        f"""
        <div class="pearl-page-header">
            <div>
                <h1>📂 {tr('Daily Pond History & Reports', 'Mga Nakaraang Talaan ng Palaisdaan')}</h1>
                <p>{tr('Look up past daily water readings by date and download a copy for your records', 'Tingnan ang mga nakaraang sukat ng tubig ayon sa petsa at mag-download ng kopya')}</p>
            </div>
            <div style="display: flex; gap: 8px; flex-wrap: wrap;">
                <span class="pearl-header-badge">📅 {tr('Daily Summary', 'Araw-araw na Buod')}</span>
                <span class="pearl-header-badge">📥 {tr('Downloadable Report', 'I-download bilang CSV')}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )
    render_friendly_tip(
        "Pick a Start Date and End Date below to view past daily averages, or click Download to save a spreadsheet copy.",
        "Pumili ng Simulang Petsa at Huling Petsa sa ibaba upang makita ang mga nakaraang tala, o pindutin ang I-download."
    )
    
    if st.session_state.role == "admin":
        tab_telemetry, tab_iso = st.tabs([
            tr("📊 Pond Telemetry Masterlist", "📊 Talaan ng Palaisdaan"),
            tr("⚡ ISO/IEC 25010 Performance Efficiency Logs", "⚡ Bilis at Kalidad ng Sistema")
        ])
    else:
        tab_telemetry = st.container()
        tab_iso = None

    with tab_telemetry:
        # --- COMMON DATE FILTER TOOLBAR CARD ---
        with st.container(border=True):
            st.markdown(f"<div class='pearl-section-title'>📅 {tr('Filter Daily Masterlist by Date Range', 'Salain ang Talaan ayon sa Petsa')}</div>", unsafe_allow_html=True)
            st.markdown(f"<div class='pearl-section-subtitle'>{tr('Select start and end dates to filter the daily aggregated water quality records', 'Piliin ang simula at huling petsa ng mga talaang nais makita')}</div>", unsafe_allow_html=True)
            col_date1, col_date2 = st.columns(2)
            start_date = col_date1.date_input(tr("Start Date", "Simulang Petsa"), datetime.date.today() - datetime.timedelta(days=7))
            end_date = col_date2.date_input(tr("End Date", "Huling Petsa"), datetime.date.today())
            
            start_str = start_date.strftime("%Y-%m-%d")
            end_str = end_date.strftime("%Y-%m-%d")

        if st.session_state.role == "admin":
            devices = fetch_devices(st.session_state.user_id, st.session_state.role)
            
            with st.container(border=True):
                st.markdown(f"<div class='pearl-section-title'>🚨 {tr('Farmer Risk Ranking (Danger to Normal)', 'Antas ng Panganib ng Bawat Palaisdaan')}</div>", unsafe_allow_html=True)
                st.markdown(f"<div class='pearl-section-subtitle'>{tr('Comparative risk assessment across all registered aquaculture ponds', 'Paghahambing ng kalagayan ng lahat ng nakarehistrong palaisdaan')}</div>", unsafe_allow_html=True)
                
                farmer_risks = []
                for dev in devices:
                    latest = fetch_latest_data(dev['device_sn'])
                    if latest:
                        risk = calculate_risk_score(latest.get('temperature', 0), latest.get('ph', 0), latest.get('turbidity', 0))
                        farmer_name = dev.get('username') or f"Farmer {dev['owner_id']}"
                        farmer_risks.append({
                            "Farmer": f"{farmer_name} ({dev['pond_name']})",
                            "Risk Score": risk,
                            "Status": "Danger" if risk >= 50 else "Warning" if risk >= 20 else "Normal"
                        })
                
                if farmer_risks:
                    df_risk = pd.DataFrame(farmer_risks).sort_values(by="Risk Score", ascending=True)
                    fig_risk = px.bar(
                        df_risk, x="Risk Score", y="Farmer", color="Status",
                        color_discrete_map={"Danger": "#EF4444", "Warning": "#F59E0B", "Normal": "#10B981"},
                        orientation='h', text="Status"
                    )
                    fig_risk.update_layout(paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)', margin=dict(l=0, r=0, t=10, b=0), height=max(240, len(farmer_risks) * 40))
                    st.plotly_chart(fig_risk, use_container_width=True, key="records_risk_chart")
            
            with st.container(border=True):
                st.markdown(f"<div class='pearl-section-title'>📋 {tr('Raw Masterlist Exporter (Daily Summary)', 'Talaan ng Araw-araw na Buod')}</div>", unsafe_allow_html=True)
                st.markdown(f"<div class='pearl-section-subtitle'>{tr('Summarizes high-frequency 2-second sensor streams into clean daily averages per pond', 'Pinagsama-samang araw-araw na karaniwang sukat ng tubig bawat palaisdaan')}</div>", unsafe_allow_html=True)
                all_history = []
                
                with st.spinner(tr("Compiling daily masterlist records...", "Inihahanda ang araw-araw na talaan...")):
                    for dev in devices:
                        history = fetch_history_data(dev['device_sn'], limit=50000)
                        if history:
                            owner_label = dev.get('username') or f"Farmer {dev['owner_id']}"
                            for record in history:
                                record['Owner'] = owner_label
                                record['Pond Name'] = dev['pond_name']
                                all_history.append(record)
                            
                if all_history:
                    df = pd.DataFrame(all_history)
                    df['Date'] = pd.to_datetime(df['timestamp']).dt.strftime('%Y-%m-%d')
                    
                    # Aggregate 2-second stream into 1 Daily Record per Pond per Day
                    daily_df = (
                        df.groupby(["Date", "Owner", "Pond Name"], as_index=False)
                        .agg(
                            temperature=("temperature", lambda s: round(s.mean(), 1)),
                            ph=("ph", lambda s: round(s.mean(), 2)),
                            turbidity=("turbidity", lambda s: round(s.mean(), 1)),
                            water_level_cm=("water_level_cm", lambda s: round(s.mean(), 1)),
                        )
                        .sort_values(by=["Date", "Owner"], ascending=[False, True])
                    )
                    
                    mask = (daily_df['Date'] >= start_str) & (daily_df['Date'] <= end_str)
                    filtered_df = daily_df.loc[mask]

                    if not filtered_df.empty:
                        csv = filtered_df.to_csv(index=False).encode('utf-8')
                        st.download_button(
                            label=tr("📥 Download Daily Masterlist (CSV)", "📥 I-download ang Araw-araw na Talaan (CSV)"),
                            data=csv,
                            file_name=f'pearl_daily_masterlist_{start_date}_to_{end_date}.csv',
                            mime='text/csv',
                            type="primary"
                        )
                        st.dataframe(filtered_df, use_container_width=True, hide_index=True)
                    else:
                        st.info(tr("No daily records found in the selected date range.", "Walang nakitang talaan sa napiling petsa."))
                    
        else:
            active_device = st.session_state.get("active_device_sn", "PEARL-ESP32S3-001")
            with st.container(border=True):
                st.markdown(f"<div class='pearl-section-title'>📋 {tr('Daily Telemetry Summary for Node:', 'Araw-araw na Buod para sa Sensor:')} {active_device}</div>", unsafe_allow_html=True)
                st.markdown(f"<div class='pearl-section-subtitle'>{tr('Daily averaged water temperature, pH, turbidity, and water level records', 'Karaniwang temperatura, pH, labo, at lalim ng tubig bawat araw')}</div>", unsafe_allow_html=True)
                history = fetch_history_data(active_device, limit=50000)
                
                if history:
                    df = pd.DataFrame(history)
                    df['Date'] = pd.to_datetime(df['timestamp']).dt.strftime('%Y-%m-%d')
                    
                    daily_df = (
                        df.groupby("Date", as_index=False)
                        .agg(
                            temperature=("temperature", lambda s: round(s.mean(), 1)),
                            ph=("ph", lambda s: round(s.mean(), 2)),
                            turbidity=("turbidity", lambda s: round(s.mean(), 1)),
                            water_level_cm=("water_level_cm", lambda s: round(s.mean(), 1)),
                        )
                        .sort_values(by="Date", ascending=False)
                    )
                    
                    mask = (daily_df['Date'] >= start_str) & (daily_df['Date'] <= end_str)
                    filtered_df = daily_df.loc[mask]

                    if not filtered_df.empty:
                        csv = filtered_df.to_csv(index=False).encode('utf-8')
                        st.download_button(
                            label=tr("📥 Export Daily Data (CSV)", "📥 I-download ang Datos (CSV)"),
                            data=csv,
                            file_name=f'{active_device}_daily_telemetry_{start_date}_to_{end_date}.csv',
                            mime='text/csv',
                            type="primary"
                        )
                        st.dataframe(filtered_df, use_container_width=True, hide_index=True)
                    else:
                        st.info(tr("No daily records found in the selected date range.", "Walang nakitang talaan sa napiling petsa."))

    # =========================================================
    # ADMIN TAB 2: ISO/IEC 25010 PERFORMANCE EFFICIENCY LOGS
    # =========================================================
    if tab_iso is not None:
        with tab_iso:
            with st.container(border=True):
                st.markdown("<div class='pearl-section-title'>⚡ ISO/IEC 25010 Performance Efficiency Empirical Logs</div>", unsafe_allow_html=True)
                st.markdown(
                    "<div class='pearl-section-subtitle'>Automatically captures real-time millisecond (ms) response latency across IoT ingestion, "
                    "Prophet AI forecasting, Virtual Bio-Audits, and Dashboard queries for Chapter 4 statistical evaluation.</div>",
                    unsafe_allow_html=True
                )
                perf_logs = fetch_iso25010_performance(limit=300)
                if perf_logs:
                    df_perf = pd.DataFrame(perf_logs)
                    
                    avg_overall = df_perf["execution_time_ms"].mean()
                    df_ingest = df_perf[df_perf["operation_category"] == "IoT Telemetry Ingestion"]
                    df_ai = df_perf[df_perf["operation_category"] == "Prophet AI Prediction"]
                    df_dash = df_perf[df_perf["operation_category"] == "Dashboard Data Retrieval"]

                    m1, m2, m3, m4 = st.columns(4)
                    m1.metric("⏱️ Overall Mean Response", f"{avg_overall:.2f} ms")
                    m2.metric("📊 Dashboard Query Latency", f"{df_dash['execution_time_ms'].mean():.2f} ms" if not df_dash.empty else "N/A")
                    m3.metric("📡 IoT Ingestion Latency", f"{df_ingest['execution_time_ms'].mean():.2f} ms" if not df_ingest.empty else "N/A")
                    m4.metric("🤖 Prophet AI Forecast Latency", f"{df_ai['execution_time_ms'].mean():.2f} ms" if not df_ai.empty else "N/A")

                    csv_perf = df_perf.to_csv(index=False).encode("utf-8")
                    st.download_button(
                        label="📥 Export ISO/IEC 25010 Performance Benchmark Table (CSV)",
                        data=csv_perf,
                        file_name="iso25010_performance_efficiency_logs.csv",
                        mime="text/csv",
                        type="primary"
                    )
                    st.dataframe(df_perf, use_container_width=True, hide_index=True)
                else:
                    st.info("Performance logs will populate automatically as you navigate the dashboard.")
