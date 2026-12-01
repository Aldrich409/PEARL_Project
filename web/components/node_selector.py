import streamlit as st
from api import device_api

def render():
    user_id = st.session_state.get("user_id", 1)
    role = st.session_state.get("role", "admin")
    
    try:
        devices = device_api.fetch_devices(user_id, role)
    except Exception as e:
        if role == "admin":
            st.sidebar.error(f"Error fetching devices: {e}")
        devices = []
    
    if devices and len(devices) > 0:
        # For farmers: automatically bind their assigned pond node without showing the selector UI
        if role != "admin":
            farmer_device_sns = [dev["device_sn"] for dev in devices]
            if st.session_state.get("active_device_sn") not in farmer_device_sns:
                st.session_state.active_device_sn = devices[0]["device_sn"]
            return

        # ADMIN ONLY: Render Active Monitoring Node selector in sidebar
        st.sidebar.markdown(
            "<div style='font-size: 11px; font-weight: 800; color: #0284C7; letter-spacing: 0.8px; text-transform: uppercase; margin: 6px 0 4px 4px;'>📡 Active Monitoring Node</div>",
            unsafe_allow_html=True
        )
        device_options = {}
        for dev in devices:
            owner = dev.get("username") or f"Farmer {dev.get('owner_id')}"
            label = f"{owner} • {dev.get('pond_name')} ({dev.get('device_sn')})"
            device_options[label] = dev["device_sn"]
            
        active_sn = st.session_state.get("active_device_sn")
        if active_sn not in device_options.values():
            active_sn = devices[0]['device_sn']
            st.session_state.active_device_sn = active_sn

        active_index = list(device_options.values()).index(active_sn)
        
        selected_label = st.sidebar.selectbox(
            "Select Pond Node (Pumili ng Palaisdaan):",
            list(device_options.keys()),
            index=active_index,
            key="node_selectbox",
            label_visibility="collapsed"
        )
        
        if st.session_state.active_device_sn != device_options[selected_label]:
            st.session_state.active_device_sn = device_options[selected_label]
            st.rerun()
    elif role == "admin":
        st.sidebar.warning("No devices found.")
