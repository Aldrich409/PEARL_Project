import streamlit as st
import os

try:
    from components import node_selector
except ImportError:
    import node_selector

from utils.i18n import tr, render_language_toggle

def render(set_page_callback, logout_callback):
    """Renders the executive sidebar navigation for the PEARL System."""
    
    current_page = st.session_state.get("current_page", "Live Telemetry")
    
    def get_btn_type(page_name):
        return "primary" if current_page == page_name else "secondary"

    # --- CUSTOM CSS FOR SIDEBAR NAVIGATION (100% NATIVE DARK/LIGHT MODE COMPATIBLE) ---
    st.sidebar.markdown(
        """
        <style>
        [data-testid="stSidebar"] button[kind="primary"] {
            background: linear-gradient(135deg, #0284C7 0%, #0EA5E9 100%) !important;
            color: #FFFFFF !important;
            border: none !important;
            font-weight: 700 !important;
            border-radius: 10px !important;
            box-shadow: 0 4px 12px rgba(2, 132, 199, 0.30) !important;
        }
        [data-testid="stSidebar"] button[kind="secondary"] {
            background-color: rgba(14, 165, 233, 0.06) !important;
            color: var(--text-color) !important;
            border: 1px solid rgba(14, 165, 233, 0.24) !important;
            font-weight: 600 !important;
            border-radius: 10px !important;
            transition: all 0.15s ease !important;
        }
        [data-testid="stSidebar"] button[kind="secondary"]:hover {
            background-color: rgba(14, 165, 233, 0.16) !important;
            border-color: #38BDF8 !important;
            color: #38BDF8 !important;
        }
        .sidebar-group-label {
            font-size: 11px;
            font-weight: 800;
            color: #38BDF8;
            letter-spacing: 0.9px;
            text-transform: uppercase;
            margin: 14px 0 6px 4px;
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    # 1. Brand Header Card with Logo & User Badge
    logo_col1, logo_col2, logo_col3 = st.sidebar.columns([0.6, 2.2, 0.6])
    with logo_col2:
        current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        logo_candidates = [
            os.path.join(current_dir, "assets", "pearl_logo(1).png"),
            os.path.join("assets", "pearl_logo(1).png"),
            os.path.join("assets", "pearl_logo.png"),
        ]
        loaded_logo = next((p for p in logo_candidates if os.path.exists(p)), None)
        if loaded_logo:
            st.image(loaded_logo, use_container_width=True)
        else:
            st.markdown("<h1 style='text-align: center; margin: 0;'>🐟</h1>", unsafe_allow_html=True)

    role_label = st.session_state.get("role", "farmer").upper()
    username_label = st.session_state.get("username", "User")
    role_bg = "rgba(59, 130, 246, 0.18)" if role_label == "ADMIN" else "rgba(34, 197, 94, 0.18)"
    role_fg = "#38BDF8" if role_label == "ADMIN" else "#4ADE80"

    st.sidebar.markdown(
        f"""
        <div style='text-align: center; background: rgba(14, 165, 233, 0.06); border: 1px solid rgba(14, 165, 233, 0.25); border-radius: 12px; padding: 10px 12px; margin-bottom: 10px;'>
            <div style='font-size: 16px; font-weight: 800; letter-spacing: 0.3px; color: var(--text-color);'>P.E.A.R.L. System</div>
            <div style='font-size: 11.5px; color: #38BDF8; margin-bottom: 6px;'>Aquaculture Monitoring Suite</div>
            <span style='background: {role_bg}; color: {role_fg}; border: 1px solid {role_fg}55; padding: 3px 10px; border-radius: 999px; font-size: 11.5px; font-weight: 700;'>
                👤 {username_label} • {role_label}
            </span>
        </div>
        """, 
        unsafe_allow_html=True
    )

    # 1.5 Language Toggle (English / Filipino)
    with st.sidebar:
        st.markdown(f"<div class='sidebar-group-label'>🌐 {tr('Language / Wika', 'Wika / Language')}</div>", unsafe_allow_html=True)
        render_language_toggle("sidebar")

    # 2. Prominent Active Monitoring Node Selector
    node_selector.render()

    # 3. Main Navigation
    st.sidebar.markdown(f"<div class='sidebar-group-label'>📡 {tr('Monitoring & AI', 'Pagsubaybay at AI')}</div>", unsafe_allow_html=True)
    st.sidebar.button(tr("📊 Live Telemetry", "📊 Kasalukuyang Sukat"), on_click=set_page_callback, args=("Live Telemetry",), use_container_width=True, type=get_btn_type("Live Telemetry"))
    st.sidebar.button(tr("🤖 Breeding Forecast", "🤖 Hula sa Pagpaparami"), on_click=set_page_callback, args=("Breeding Forecast",), use_container_width=True, type=get_btn_type("Breeding Forecast"))
    st.sidebar.button(tr("🐟 Fish Species & Thresholds", "🐟 Uri ng Isda at Limitasyon"), on_click=set_page_callback, args=("Fish Species & Thresholds",), use_container_width=True, type=get_btn_type("Fish Species & Thresholds"))

    if st.session_state.role == "admin":
        st.sidebar.markdown(f"<div class='sidebar-group-label'>🌐 {tr('Fleet & Analytics', 'Pangkalahatan at Talaan')}</div>", unsafe_allow_html=True)
        st.sidebar.button(tr("🌐 Network Overview", "🌐 Lahat ng Palaisdaan"), on_click=set_page_callback, args=("Network Overview",), use_container_width=True, type=get_btn_type("Network Overview"))
        st.sidebar.button(tr("📂 Telemetry Records", "📂 Mga Talaan ng Tubig"), on_click=set_page_callback, args=("Telemetry Records",), use_container_width=True, type=get_btn_type("Telemetry Records"))
    else:
        st.sidebar.button(tr("📂 Telemetry Records", "📂 Mga Talaan ng Tubig"), on_click=set_page_callback, args=("Telemetry Records",), use_container_width=True, type=get_btn_type("Telemetry Records"))

    # 4. System Administration & Settings
    st.sidebar.markdown(f"<div class='sidebar-group-label'>⚙️ {tr('Administration', 'Pamamahala')}</div>", unsafe_allow_html=True)
    st.sidebar.button(tr("👥 Account Management", "👥 Pamamahala ng Account"), on_click=set_page_callback, args=("Account Management",), use_container_width=True, type=get_btn_type("Account Management"))
    st.sidebar.button(tr("⚙️ System Settings", "⚙️ Mga Setting ng Sistema"), on_click=set_page_callback, args=("System Settings",), use_container_width=True, type=get_btn_type("System Settings"))
    
    st.sidebar.markdown("<div style='margin-top: 12px;'></div>", unsafe_allow_html=True)
    st.sidebar.button(tr("🚪 Sign Out", "🚪 Mag-log Out"), on_click=logout_callback, use_container_width=True, type="secondary")
