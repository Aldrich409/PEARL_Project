import sys
import os
import base64
import datetime
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

import streamlit as st
from PIL import Image

# Using the API modules and separated components/views
from api import auth_api, device_api 
from api.telemetry_api import fetch_latest_data
from components import sidebar
from utils.i18n import tr, render_language_toggle
from views import (
    view_telemetry, 
    view_forecast, 
    view_records, 
    view_settings, 
    view_admin_overview, 
    view_account_management,
    view_system_health
)

# --- PAGE CONFIGURATION ---
st.set_page_config(
    page_title="PEARL Aquaculture Intelligence", 
    page_icon="🐟",  
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- LOAD GLOBAL CSS THEME ---
def load_css():
    css_path = os.path.join(os.path.dirname(__file__), "assets", "theme.css")
    if os.path.exists(css_path):
        with open(css_path, encoding="utf-8") as f:
            st.markdown(f'<style>{f.read()}</style>', unsafe_allow_html=True)
    else:
        st.markdown("""
        <style>
        .stApp { background-color: #F8FAFC; }
        div[data-testid="stMetric"] {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0;
            padding: 16px 20px;
            border-radius: 12px;
            box-shadow: 0px 4px 10px rgba(0, 0, 0, 0.05);
        }
        .tagalog-subtext {
            color: #64748B;
            font-size: 13px;
            font-style: italic;
            margin-top: -15px;
            margin-bottom: 20px;
        }
        </style>
        """, unsafe_allow_html=True)

load_css()

# --- SESSION STATE INITIALIZATION ---
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
    st.session_state.active_device_sn = None

if "current_page" not in st.session_state:
    st.session_state.current_page = "Live Telemetry"

def set_page(page_name):
    st.session_state.current_page = page_name

def handle_login(username, password):
    try:
        user_data = auth_api.authenticate_user(username, password) 
    except Exception as e:
        st.error(f"Error connecting to backend: {e}")
        return

    if user_data:
        st.session_state.logged_in = True
        st.session_state.user_id = user_data["id"]
        st.session_state.username = user_data["username"]
        st.session_state.role = user_data["role"]
        st.session_state.current_page = "Live Telemetry"

        try:
            devices = device_api.fetch_devices(user_data["id"], user_data["role"]) 
            if devices and len(devices) > 0:
                st.session_state.active_device_sn = devices[0]["device_sn"]
            else:
                st.session_state.active_device_sn = None
        except Exception as e:
            st.error(f"Could not load devices: {e}")
            st.session_state.active_device_sn = None

        st.rerun()
    else:
        st.error(tr(
            "Invalid credentials or backend offline. Please try again.",
            "Mali ang username o password, o hindi maabot ang server. Pakisubukan muli."
        ))

def handle_logout():
    lang = st.session_state.get("app_lang", "en")
    st.session_state.clear()
    st.session_state.app_lang = lang
    st.rerun()

# Helper function to load local images safely in Streamlit via Base64
def get_base64_image(image_path):
    try:
        with open(image_path, "rb") as img_file:
            return base64.b64encode(img_file.read()).decode()
    except Exception:
        return ""

# ==========================================
# UI ROUTING - LOGIN & DASHBOARD
# ==========================================

# --- LOGIN SCREEN ---
if not st.session_state.logged_in:
    
    current_dir = os.path.dirname(os.path.abspath(__file__))
    bg_path = os.path.join(current_dir, "assets", "Pearl_BG.jpg")
    logo_path = os.path.join(current_dir, "assets", "pearl_logo(1).png")
    
    bg_base64 = get_base64_image(bg_path)
    logo_base64 = get_base64_image(logo_path)
    
    bg_url = f"data:image/jpeg;base64,{bg_base64}" if bg_base64 else ""
    logo_url = f"data:image/png;base64,{logo_base64}" if logo_base64 else ""

    css_style = """
        <style>
        .stApp {
            background-image: linear-gradient(135deg, rgba(15, 23, 42, 0.65), rgba(2, 132, 199, 0.45)), url('BG_URL_PLACEHOLDER');
            background-size: cover;
            background-position: center;
            background-attachment: fixed;
        }
        header { visibility: hidden; }

        div[data-testid="stForm"] {
            background: rgba(15, 23, 42, 0.88) !important;
            backdrop-filter: blur(18px) !important;
            -webkit-backdrop-filter: blur(18px) !important;
            border: 1.5px solid rgba(56, 189, 248, 0.55) !important;
            border-radius: 20px !important;
            padding: 32px 28px !important;
            box-shadow: 0 20px 50px rgba(0, 0, 0, 0.60) !important;
            margin-top: 14px;
        }

        div[data-testid="stForm"] label p {
            color: #F8FAFC !important;
            font-weight: 700 !important;
            font-size: 13.5px !important;
        }

        div.stTextInput > div > div {
            background-color: #1E293B !important;
            border-radius: 12px !important;
            border: 1px solid rgba(56, 189, 248, 0.45) !important;
        }

        div.stTextInput > div > div > input {
            background-color: #1E293B !important;
            border-radius: 12px !important;
            padding: 12px 16px !important;
            color: #FFFFFF !important;
            -webkit-text-fill-color: #FFFFFF !important;
            caret-color: #38BDF8 !important;
            font-weight: 600 !important;
            font-size: 15px !important;
        }

        div.stTextInput > div > div > input::placeholder {
            color: #CBD5E1 !important;
            -webkit-text-fill-color: #CBD5E1 !important;
            opacity: 1 !important;
            font-weight: 500 !important;
        }
        
        div[data-testid="stFormSubmitButton"] > button {
            border-radius: 12px !important;
            background: linear-gradient(135deg, #0284C7 0%, #0EA5E9 100%) !important;
            color: #FFFFFF !important;
            border: none !important;
            font-weight: 700 !important;
            font-size: 15px !important;
            padding: 11px 20px !important;
            margin-top: 12px;
            box-shadow: 0 6px 18px rgba(14, 165, 233, 0.40) !important;
        }
        div[data-testid="stFormSubmitButton"] > button:hover {
            background: linear-gradient(135deg, #0369A1 0%, #0284C7 100%) !important;
            color: white !important;
        }

        .custom-form-header {
            border-bottom: 1px solid rgba(148, 163, 184, 0.25);
            padding-bottom: 14px;
            margin-bottom: 18px;
            text-align: center;
        }
        </style>
    """
    
    css_style = css_style.replace("BG_URL_PLACEHOLDER", bg_url)
    st.markdown(css_style, unsafe_allow_html=True)
    
    col1, col2, col3 = st.columns([1.1, 1.4, 1.1])
    
    with col2:
        header_html = f"""
        <div style="text-align: center; margin-top: 3vh; margin-bottom: 10px;">
            <img src="{logo_url}" width="200" style="filter: drop-shadow(0px 8px 18px rgba(0,0,0,0.65)); margin-bottom: 10px;">
            <div style="background: rgba(15, 23, 42, 0.78); border: 1px solid rgba(56, 189, 248, 0.4); display: inline-block; padding: 6px 16px; border-radius: 999px; color: #E0F2FE; font-size: 11.5px; font-weight: 700; letter-spacing: 1.1px; text-transform: uppercase; box-shadow: 0 4px 12px rgba(0,0,0,0.3);">
                Predictive Environmental Analytics for Real-Time Logging
            </div>
        </div>
        """
        st.markdown(header_html, unsafe_allow_html=True)
        
        with st.form("login_form"):
            st.markdown(f"""
                <div class="custom-form-header">
                    <div style="color: #FFFFFF; font-weight: 800; font-size: 26px; letter-spacing: 0.3px;">{tr("Sign In to P.E.A.R.L.", "Mag-sign In sa P.E.A.R.L.")}</div>
                    <div style="color: #E2E8F0; font-size: 13.5px; font-weight: 500; margin-top: 4px;">{tr("Enter your operator or farmer credentials", "Ilagay ang iyong username at password")}</div>
                </div>
            """, unsafe_allow_html=True)
            
            user_input = st.text_input(tr("👤 Username", "👤 Pangalan ng Gumagamit (Username)"), placeholder=tr("Enter your username", "Ilagay ang username"))
            pass_input = st.text_input(tr("🔒 Password", "🔒 Password (Kontrasenyas)"), type="password", placeholder=tr("Enter your password", "Ilagay ang password"))
            
            if st.form_submit_button(tr("Sign In to Command Center →", "Pumasok sa Dashboard →"), use_container_width=True):
                handle_login(user_input, pass_input)

        st.markdown("<div style='margin-top: 8px;'></div>", unsafe_allow_html=True)
        render_language_toggle("login")

# --- MAIN SECURE DASHBOARD ---
else:
    # ==========================================
    # EXECUTIVE TOP STATUS BAR
    # ==========================================
    now_str = datetime.datetime.now().strftime("%b %d, %Y • %I:%M:%S %p")
    active_device_sn = st.session_state.get("active_device_sn")
    role_badge = st.session_state.get("role", "farmer").upper()
    user_label = st.session_state.get("username", "operator")
    
    st.markdown(f"""
        <div class="pearl-topbar">
            <div style="display: flex; align-items: center; gap: 12px;">
                <span style="background: rgba(14, 165, 233, 0.16); color: #38BDF8; border: 1px solid rgba(56, 189, 248, 0.35); padding: 4px 10px; border-radius: 8px; font-size: 12px; font-weight: 700;">
                    🐟 P.E.A.R.L. v2.0
                </span>
                <span style="font-size: 13.5px; font-weight: 600; opacity: 0.9;">
                    📅 {now_str}
                </span>
            </div>
            <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                <span style="background: rgba(14, 165, 233, 0.12); color: #38BDF8; border: 1px solid rgba(56, 189, 248, 0.25); padding: 4px 12px; border-radius: 999px; font-size: 12.5px; font-weight: 600;">
                    📡 Node: <b>{active_device_sn or 'Unassigned'}</b>
                </span>
                <span style="background: rgba(34, 197, 94, 0.18); color: #4ADE80; border: 1px solid rgba(74, 222, 128, 0.35); padding: 4px 12px; border-radius: 999px; font-size: 12.5px; font-weight: 700;">
                    🔋 Battery: 94% (Stable)
                </span>
                <span style="background: linear-gradient(135deg, #0284C7, #0EA5E9); color: #FFFFFF; padding: 4px 12px; border-radius: 999px; font-size: 12px; font-weight: 700;">
                    👤 {user_label} ({role_badge})
                </span>
            </div>
        </div>
    """, unsafe_allow_html=True)

    # --- HEADER SMS NOTIFICATION SIMULATOR ---
    if active_device_sn:
        try:
            latest_data = fetch_latest_data(active_device_sn)
            if latest_data:
                temp = latest_data.get('temperature', 0)
                ph = latest_data.get('ph', 0)
                turb = latest_data.get('turbidity', 0)
                
                alert_messages = []
                if temp > 33 or temp < 26: alert_messages.append(tr(f"Temperature ({temp}°C)", f"Temperatura ({temp}°C)"))
                if ph > 9.0 or ph < 6.5: alert_messages.append(tr(f"pH Level ({ph})", f"Antas ng pH ({ph})"))
                if turb > 100: alert_messages.append(tr(f"Turbidity ({turb} NTU)", f"Labo ng Tubig ({turb} NTU)"))
                
                if alert_messages:
                    st.error(tr(
                        f"📱 **SMS ALERT TRIGGERED:** Critical conditions detected in {', '.join(alert_messages)}! Please intervene immediately.",
                        f"📱 **BABALA SA SMS:** May kritikal na pagbabago sa {', '.join(alert_messages)}! Kumilos agad upang maprotektahan ang mga isda."
                    ), icon="🚨")
        except Exception as e:
            st.error(f"Could not load latest telemetry data: {e}")

    # Render the separated sidebar component
    sidebar.render(set_page_callback=set_page, logout_callback=handle_logout)

    # Route the current page to the correct view
    page = st.session_state.current_page

    if page == "Live Telemetry": 
        view_telemetry.render()
    elif page in ["Breeding Forecast", "AI Breeding Forecast"]: 
        view_forecast.render()
    elif page == "Fish Species & Thresholds":
        view_settings.render_fish_species()
    elif page == "Network Overview": 
        view_admin_overview.render()
    elif page == "System Health":
        view_system_health.render()
    elif page == "Account Management": 
        view_account_management.render()
    elif page == "Telemetry Records": 
        view_records.render()
    elif page == "System Settings": 
        view_settings.render()
