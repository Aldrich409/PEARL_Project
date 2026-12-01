import streamlit as st
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import requests

from api.forecast_api import fetch_ai_forecast
from api.telemetry_api import fetch_history_data
from utils.i18n import tr, render_friendly_tip

def fetch_7_day_weather():
    lat, lon = 14.5264, 121.1558 
    url = f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max&timezone=Asia%2FManila"
    try:
        response = requests.get(url, timeout=5)
        if response.status_code == 200:
            return response.json().get("daily", {})
    except Exception:
        pass
    return None

def render():
    active_device = st.session_state.get("active_device_sn", None)

    st.markdown(
        f"""
        <div class="pearl-page-header">
            <div>
                <h1>🤖 {tr('7-Day Pond & Breeding Outlook', '7-Araw na Gabay sa Palaisdaan')}</h1>
                <p>{tr('See what your pond water will look like in the next 7 days and how to prepare', 'Alamin ang inaasahang lagay ng tubig at panahon sa susunod na 7 araw')}</p>
            </div>
            <div style="display: flex; gap: 8px; flex-wrap: wrap;">
                <span class="pearl-header-badge">📡 {tr('Pond:', 'Palaisdaan:')} {active_device or 'None'}</span>
                <span class="pearl-header-badge">🔮 {tr('Next 7 Days', 'Susunod na 7 Araw')}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )
    render_friendly_tip(
        "Check the 7-day cards below for simple daily advice—such as when to reduce feeding or prepare for rain.",
        "Tingnan ang mga card sa ibaba para sa araw-araw na payo—tulad ng pagbawas ng pakain o paghahanda sa ulan."
    )

    if not active_device:
        st.warning(tr("Please select a device node from the sidebar.", "Pumili muna ng palaisdaan sa gilid."))
        return

    with st.spinner(tr("Analyzing historical trends and generating 7-day forecast...", "Sinusuri ang datos at gumagawa ng 7-araw na hula...")):
        history = fetch_history_data(active_device, limit=120) 
        forecasts = fetch_ai_forecast(active_device, days=7)
        weather_daily = fetch_7_day_weather()

    if history and forecasts:
        df_hist = pd.DataFrame(history)
        df_hist['timestamp'] = pd.to_datetime(df_hist['timestamp'])

        df_fore = pd.DataFrame(forecasts)
        df_fore['date'] = pd.to_datetime(df_fore['date'])

        # --- CHARTS ROW (Side-by-Side Bordered Cards) ---
        chart_col1, chart_col2 = st.columns(2)

        with chart_col1:
            with st.container(border=True):
                st.markdown(f"<div class='pearl-section-title'>📊 {tr('Historical Water Conditions', 'Nakaraang Kalagayan ng Tubig')}</div>", unsafe_allow_html=True)
                st.markdown(f"<div class='pearl-section-subtitle'>{tr('Past 30 Days (Temp & pH Dual-Axis)', 'Nakaraang 30 Araw (Temperatura at pH)')}</div>", unsafe_allow_html=True)
                fig_hist = make_subplots(specs=[[{"secondary_y": True}]])
                fig_hist.add_trace(go.Scatter(x=df_hist['timestamp'], y=df_hist['temperature'], mode='lines', name=tr('Temp (°C)', 'Temperatura (°C)'), line=dict(color='#EF4444', width=2.5)), secondary_y=False)
                fig_hist.add_trace(go.Scatter(x=df_hist['timestamp'], y=df_hist['ph'], mode='lines', name=tr('pH Level', 'Antas ng pH'), line=dict(color='#0284C7', width=2.5)), secondary_y=True)

                fig_hist.update_layout(
                    margin=dict(l=10, r=10, t=10, b=10), height=240,
                    paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                    hovermode="x unified",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5)
                )
                fig_hist.update_yaxes(title_text=tr("Temp (°C)", "Temperatura (°C)"), secondary_y=False, showgrid=True, gridcolor='#E2E8F0')
                fig_hist.update_yaxes(title_text=tr("pH Level", "Antas ng pH"), secondary_y=True, showgrid=False)
                st.plotly_chart(fig_hist, use_container_width=True, theme="streamlit")

        with chart_col2:
            with st.container(border=True):
                st.markdown(f"<div class='pearl-section-title'>🔮 {tr('Meta Prophet 7-Day Trajectory', '7-Araw na Hula ng AI')}</div>", unsafe_allow_html=True)
                st.markdown(f"<div class='pearl-section-subtitle'>{tr('Forecast Next 7 Days', 'Taya para sa Susunod na 7 Araw')}</div>", unsafe_allow_html=True)
                fig_fore = make_subplots(specs=[[{"secondary_y": True}]])
                fig_fore.add_trace(go.Scatter(x=df_fore['date'], y=df_fore['predicted_temperature'], mode='lines+markers', name=tr('Pred Temp (°C)', 'Hulang Temp (°C)'), line=dict(color='#F59E0B', width=2.5, dash='dash')), secondary_y=False)
                fig_fore.add_trace(go.Scatter(x=df_fore['date'], y=df_fore['predicted_ph'], mode='lines+markers', name=tr('Pred pH', 'Hulang pH'), line=dict(color='#0EA5E9', width=2.5, dash='dash')), secondary_y=True)

                fig_fore.update_layout(
                    margin=dict(l=10, r=10, t=10, b=10), height=240,
                    paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                    hovermode="x unified",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5)
                )
                fig_fore.update_yaxes(title_text=tr("Temp (°C)", "Temperatura (°C)"), secondary_y=False, showgrid=True, gridcolor='#E2E8F0')
                fig_fore.update_yaxes(title_text=tr("pH Level", "Antas ng pH"), secondary_y=True, showgrid=False)
                st.plotly_chart(fig_fore, use_container_width=True, theme="streamlit")

        # --- WEATHER INTEGRATION ---
        if weather_daily and 'time' in weather_daily:
            df_weather = pd.DataFrame(weather_daily)
            weather_col1, weather_col2 = st.columns(2)

            with weather_col1:
                with st.container(border=True):
                    st.markdown(f"<div class='pearl-section-title'>🌤️ {tr('Surface Air Temp & Rainfall Forecast', 'Taya ng Init at Ulan')}</div>", unsafe_allow_html=True)
                    st.markdown(f"<div class='pearl-section-subtitle'>{tr('External weather directly impacts pond temperature and turbidity', 'Nakakaapekto ang panahon sa init at labo ng tubig sa palaisdaan')}</div>", unsafe_allow_html=True)
                    fig_weather = make_subplots(specs=[[{"secondary_y": True}]])
                    fig_weather.add_trace(go.Bar(x=df_weather['time'], y=df_weather['precipitation_sum'], name=tr('Rainfall (mm)', 'Ulan (mm)'), marker_color='#0EA5E9', opacity=0.6), secondary_y=True)
                    fig_weather.add_trace(go.Scatter(x=df_weather['time'], y=df_weather['temperature_2m_max'], mode='lines+markers', name=tr('Max Temp (°C)', 'Pinakamataas na Init (°C)'), line=dict(color='#EF4444', width=2)), secondary_y=False)
                    fig_weather.add_trace(go.Scatter(x=df_weather['time'], y=df_weather['temperature_2m_min'], mode='lines+markers', name=tr('Min Temp (°C)', 'Pinakamababang Init (°C)'), line=dict(color='#F59E0B', width=2)), secondary_y=False)

                    fig_weather.update_layout(
                        margin=dict(l=10, r=10, t=10, b=10), height=230,
                        paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                        hovermode="x unified", legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5)
                    )
                    fig_weather.update_yaxes(title_text=tr("Air Temp (°C)", "Init ng Hangin (°C)"), secondary_y=False, showgrid=True, gridcolor='#E2E8F0')
                    fig_weather.update_yaxes(title_text=tr("Rainfall (mm)", "Ulan (mm)"), secondary_y=True, showgrid=False)
                    st.plotly_chart(fig_weather, use_container_width=True, theme="streamlit")

            with weather_col2:
                with st.container(border=True):
                    st.markdown(f"<div class='pearl-section-title'>🌧️ {tr('7-Day Rain Probability Risk', 'Posibilidad ng Pag-ulan sa 7 Araw')}</div>", unsafe_allow_html=True)
                    st.markdown(f"<div class='pearl-section-subtitle'>{tr('Heavy rain runoff can lower pond pH and increase turbidity', 'Ang malakas na ulan ay maaaring magpababa ng pH at magpalabo ng tubig')}</div>", unsafe_allow_html=True)
                    fig_rain_prob = go.Figure()
                    fig_rain_prob.add_trace(go.Scatter(
                        x=df_weather['time'], 
                        y=df_weather.get('precipitation_probability_max', [0]*len(df_weather['time'])), 
                        mode='lines+markers',
                        name='Chance of Rain (%)', 
                        fill='tozeroy',
                        line=dict(color='#0284C7', width=2.5), 
                        fillcolor='rgba(2, 132, 199, 0.16)',
                        marker=dict(size=5)
                    ))

                    fig_rain_prob.update_layout(
                        margin=dict(l=10, r=10, t=10, b=10), height=230,
                        paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)',
                        yaxis=dict(title="Probability (%)", range=[0, 100], showgrid=True, gridcolor='#E2E8F0'),
                        hovermode="x unified", legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="center", x=0.5)
                    )
                    st.plotly_chart(fig_rain_prob, use_container_width=True, theme="streamlit")

        # --- AI ACTION PLAN CARDS (2-Column Executive Grid) ---
        st.markdown("<div style='margin-top: 8px;'></div>", unsafe_allow_html=True)
        st.markdown(f"<div class='pearl-section-title'>📋 {tr('7-Day Prescriptive Action Plan', 'Plano at Gabay para sa Susunod na 7 Araw')}</div>", unsafe_allow_html=True)
        st.markdown(f"<div class='pearl-section-subtitle'>{tr('Daily water quality predictions paired with farm advisories', 'Araw-araw na hula sa kalidad ng tubig at dapat gawin sa palaisdaan')}</div>", unsafe_allow_html=True)

        grid_cols = st.columns(2)
        for idx, day in enumerate(forecasts):
            status = day['status']
            action = day['action_required']
            action_parts = action.split("\n")
            eng_action = action_parts[0] if len(action_parts) > 0 else ""
            tag_action = action_parts[1] if len(action_parts) > 1 else ""
            
            if "Optimal" in status or "Stable" in status or "Magandang" in status: 
                badge_bg, badge_fg, border_hex = "rgba(16, 185, 129, 0.18)", "#34D399", "#10B981"
            elif "Warning" in status or "Risk" in status or "BABALA" in status: 
                badge_bg, badge_fg, border_hex = "rgba(245, 158, 11, 0.18)", "#FBBF24", "#F59E0B"
            else: 
                badge_bg, badge_fg, border_hex = "rgba(239, 68, 68, 0.18)", "#F87171", "#EF4444"

            with grid_cols[idx % 2]:
                with st.container(border=True):
                    st.markdown(
                        f"""
                        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px; flex-wrap: wrap; gap: 6px;">
                            <span style="font-size: 16px; font-weight: 800;">📅 {tr('Day', 'Araw')} {idx + 1} • {day['date']}</span>
                            <span style="background: {badge_bg}; color: {badge_fg}; border: 1px solid {border_hex}66; padding: 4px 12px; border-radius: 999px; font-size: 12px; font-weight: 700;">
                                {status.split('/')[1].strip() if ('/' in status and tr('en', 'fil') == 'fil') else status.split('/')[0].strip()}
                            </span>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )
                    
                    cA, cB, cC = st.columns(3)
                    cA.metric(tr("🌡️ Pred Temp", "🌡️ Hulang Temp"), f"{day['predicted_temperature']} °C")
                    cB.metric(tr("🧪 Pred pH", "🧪 Hulang pH"), f"{day['predicted_ph']}")
                    cC.metric(tr("🌊 Pred Turbidity", "🌊 Hulang Labo"), f"{day['predicted_turbidity']} NTU")

                    shown_action = tag_action if (tag_action and tr("en", "fil") == "fil") else eng_action
                    st.markdown(
                        f"""
                        <div style="background-color: {badge_bg}; padding: 12px 14px; border-radius: 10px; border-left: 4px solid {border_hex}; margin-top: 8px; font-size: 13px;">
                            <div style="font-weight: 700; margin-bottom: 6px; color: {badge_fg};">{status}</div>
                            <div>{shown_action}</div>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )
                
    else:
        st.info(tr(
            "Insufficient telemetry records for Meta Prophet forecasting.",
            "Kulang pa ang datos mula sa sensor para makagawa ng hula ang AI."
        ))
