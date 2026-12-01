import streamlit as st
from api.auth_api import fetch_all_accounts, admin_create_account, admin_delete_account
from api.device_api import update_device_settings
from utils.i18n import tr, render_friendly_tip

try:
    from api.auth_api import admin_update_password
except ImportError:
    admin_update_password = None

def render():
    user_role = st.session_state.get('role', 'farmer')
    current_user_id = st.session_state.get('user_id')

    st.markdown(
        f"""
        <div class="pearl-page-header">
            <div>
                <h1>👥 {tr('Account & Pond Profile Management', 'Pamamahala ng Account at Palaisdaan')}</h1>
                <p>{tr('Manage user credentials, security, and pond dimensions', 'Pamahalaan ang mga detalye ng account, seguridad, at sukat ng palaisdaan')}</p>
            </div>
            <div style="display: flex; gap: 8px; flex-wrap: wrap;">
                <span class="pearl-header-badge">🔐 {tr('Role:', 'Tungkulin:')} {user_role.upper()}</span>
                <span class="pearl-header-badge">🏡 {tr('Pond & Node Provisioning', 'Profile ng Palaisdaan')}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True
    )
    render_friendly_tip(
        "Update your password, pond size, number of fish, or alert phone number here.",
        "Maaari mong baguhin dito ang iyong password, sukat ng palaisdaan, bilang ng isda, o numero ng cellphone."
    )

    # ==========================================
    # ADMIN VIEW: Full Access (Create, Edit, Delete)
    # ==========================================
    if user_role == 'admin':
        tab1, tab2 = st.tabs([
            tr("➕ Register New Account & Pond", "➕ Magdagdag ng Bagong Account"),
            tr("📋 Manage Existing Accounts", "📋 Pamahalaan ang mga Account")
        ])
        
        # --- TAB 1: CREATE ACCOUNT & POND PROFILE ---
        with tab1:
            with st.container(border=True):
                st.markdown("<div class='pearl-section-title'>📝 New Operator / Farmer Registration</div>", unsafe_allow_html=True)
                st.markdown("<div class='pearl-section-subtitle'>Create a new user login and automatically bind a dedicated ESP32-S3 pond monitoring profile</div>", unsafe_allow_html=True)
                with st.form("form_create_account_detailed"):
                    st.markdown("##### 👤 Step 1: Account Credentials & Role")
                    c1, c2, c3 = st.columns(3)
                    username = c1.text_input("Username")
                    password = c2.text_input("Password", type="password")
                    confirm_password = c3.text_input("Confirm Password", type="password")
                    
                    c4, c5 = st.columns(2)
                    role = c4.selectbox("Account Role", ["farmer", "admin"])
                    device_sn = c5.text_input("Device Serial Number (Optional — Auto-assigned if blank)", placeholder="e.g., PEARL-ESP32S3-001")
                    
                    st.markdown("---")
                    st.markdown("##### 🏡 Step 2: Pond Specifications & Alert Contact")
                    
                    p1, p2 = st.columns(2)
                    pond_name = p1.text_input("Pond Name (Pangalan ng Palaisdaan)", value="My Fish Pond")
                    location = p2.text_input("Pond Location (Lokasyon)", value="Angono, Rizal")
                    
                    d1, d2, d3, d4, d5 = st.columns(5)
                    length = d1.number_input("Length (m)", value=25.0, step=1.0)
                    width = d2.number_input("Width (m)", value=20.0, step=1.0)
                    depth = d3.number_input("Depth (m)", value=1.0, step=0.1)
                    fish_count = d4.number_input("Fish Count", value=500, step=50)
                    alert_phone = d5.text_input("Alert Phone (+639...)", value="")
                    
                    if st.form_submit_button("✅ Register Account & Pond Profile", type="primary", use_container_width=True):
                        if username and password and confirm_password:
                            if password != confirm_password:
                                st.error("❌ Passwords do not match. Please type them carefully.")
                            else:
                                payload = {
                                    "username": username, "password": password, "role": role,
                                    "device_sn": device_sn.strip() if device_sn else "",
                                    "pond_name": pond_name, "location": location,
                                    "length": length, "width": width, "depth": depth,
                                    "fish_count": fish_count, "alert_phone": alert_phone
                                }
                                if admin_create_account(payload):
                                    st.success(f"✅ Successfully created account for **{username}** with pond location **{location}**!")
                                    st.rerun()
                                else:
                                    st.error("❌ Failed to create account. Username might already exist.")
                        else:
                            st.warning("⚠️ Please provide a username, password, and confirm password.")

        # --- TAB 2: MANAGE ALL ACCOUNTS ---
        with tab2:
            with st.container(border=True):
                st.markdown("<div class='pearl-section-title'>🗂️ System Users & Connected Ponds</div>", unsafe_allow_html=True)
                st.markdown("<div class='pearl-section-subtitle'>Expand any user profile below to update credentials, pond dimensions, or species thresholds</div>", unsafe_allow_html=True)
                accounts = fetch_all_accounts()
                if accounts:
                    render_account_editor(accounts, is_admin=True)
                else:
                    st.info("No accounts found.")

    # ==========================================
    # FARMER VIEW: Edit Own Profile Only
    # ==========================================
    else:
        with st.container(border=True):
            st.markdown("<div class='pearl-section-title'>📝 Edit My Profile & Pond Details</div>", unsafe_allow_html=True)
            st.markdown("<div class='pearl-section-subtitle'>Update your password, pond geometry, stocking count, and SMS alert phone number</div>", unsafe_allow_html=True)
            accounts = fetch_all_accounts()
            my_account = [acc for acc in accounts if str(acc['id']) == str(current_user_id)]
            
            if my_account:
                render_account_editor(my_account, is_admin=False)
            else:
                st.error("Account details not found.")

def render_account_editor(accounts, is_admin):
    """Reusable UI component that dynamically adjusts buttons based on role."""
    for acc in accounts:
        role_tag = acc['role'].upper()
        pond_tag = acc['pond_name'] or "No Pond Assigned"
        sn_tag = acc['device_sn'] or "None (Admin)"
        with st.expander(f"👤 {acc['username']}  •  [{role_tag}]  •  🏡 {pond_tag} ({sn_tag})", expanded=not is_admin):
            st.markdown(
                f"""
                <div style="display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 12px;">
                    <span style="background: rgba(148, 163, 184, 0.16); color: var(--text-color); border: 1px solid rgba(148, 163, 184, 0.3); padding: 4px 12px; border-radius: 999px; font-size: 12px; font-weight: 700;">🆔 User ID: {acc['id']}</span>
                    <span style="background: rgba(14, 165, 233, 0.16); color: #38BDF8; border: 1px solid rgba(56, 189, 248, 0.35); padding: 4px 12px; border-radius: 999px; font-size: 12px; font-weight: 700;">📡 Node SN: {sn_tag}</span>
                    <span style="background: rgba(34, 197, 94, 0.16); color: #4ADE80; border: 1px solid rgba(74, 222, 128, 0.35); padding: 4px 12px; border-radius: 999px; font-size: 12px; font-weight: 700;">📍 {acc.get('location') or 'Unspecified'}</span>
                </div>
                """,
                unsafe_allow_html=True
            )
            with st.form(f"edit_acc_{acc['id']}"):
                st.markdown("##### 🔐 Update Account Password")
                pw1, pw2 = st.columns(2)
                new_password = pw1.text_input("New Password (Leave blank to keep current)", type="password", key=f"npw_{acc['id']}")
                confirm_new_password = pw2.text_input("Confirm New Password", type="password", key=f"cpw_{acc['id']}")
                
                st.markdown("##### 🏡 Update Pond Details")
                e1, e2 = st.columns(2)
                p_name = e1.text_input("Pond Name", value=acc.get('pond_name') or "", key=f"pn_{acc['id']}")
                p_loc = e2.text_input("Location", value=acc.get('location') or "", key=f"loc_{acc['id']}")
                
                v1, v2, v3, v4, v5 = st.columns(5)
                p_len = v1.number_input("Length (m)", value=float(acc.get('length') or 25.0), key=f"len_{acc['id']}")
                p_wid = v2.number_input("Width (m)", value=float(acc.get('width') or 20.0), key=f"wid_{acc['id']}")
                p_dep = v3.number_input("Depth (m)", value=float(acc.get('depth') or 1.0), key=f"dep_{acc['id']}")
                p_fish = v4.number_input("Fish Count", value=int(acc.get('fish_count') or 500), key=f"fc_{acc['id']}")
                p_phone = v5.text_input("Alert Phone", value=acc.get('alert_phone') or "", key=f"ph_{acc['id']}")
                
                with st.expander("🐟 Fish Type & Threshold Settings", expanded=False):
                    f1, f2 = st.columns(2)
                    p_fish_type = f1.text_input("Active Fish Species", value=acc.get('fish_type') or "Tilapia", key=f"ft_{acc['id']}")
                    p_turb = f2.number_input("Max Turbidity (NTU)", value=float(acc.get('turb_norm_max') or 80.0), key=f"tmax_{acc['id']}")

                    t1, t2, ph1, ph2 = st.columns(4)
                    p_tmin = t1.number_input("Temp Min (°C)", value=float(acc.get('temp_norm_min') or 26.0), key=f"tmin_{acc['id']}")
                    p_tmax = t2.number_input("Temp Max (°C)", value=float(acc.get('temp_norm_max') or 33.0), key=f"tmx_{acc['id']}")
                    p_pmin = ph1.number_input("pH Min", value=float(acc.get('ph_norm_min') or 7.0), key=f"pmin_{acc['id']}")
                    p_pmax = ph2.number_input("pH Max", value=float(acc.get('ph_norm_max') or 8.5), key=f"pmx_{acc['id']}")
                
                if is_admin:
                    col_save, col_del = st.columns([3, 1])
                else:
                    col_save = st.columns(1)[0]
                    col_del = None
                
                if col_save.form_submit_button("💾 Save Changes", type="primary", use_container_width=True):
                    if new_password or confirm_new_password:
                        if new_password != confirm_new_password:
                            st.error("❌ New passwords do not match! Details were not saved.")
                            st.stop() 
                        else:
                            if admin_update_password:
                                admin_update_password(acc['id'], new_password)
                            st.success("✅ Password validated and updated!")

                    if acc.get('device_sn'):
                        updated_device = {
                            "device_sn": acc['device_sn'], "pond_name": p_name, "location": p_loc,
                            "length": p_len, "width": p_wid, "depth": p_dep, "fish_count": p_fish,
                            "alert_phone": p_phone, 
                            "fish_type": p_fish_type, 
                            "temp_norm_min": p_tmin, "temp_norm_max": p_tmax, 
                            "ph_norm_min": p_pmin, "ph_norm_max": p_pmax,
                            "turb_norm_max": p_turb,
                            "alert_level": "Critical", "sleep_interval": 30, "ph_offset": 0.0, "turb_offset": 0.0
                        }
                        if update_device_settings(updated_device):
                            st.success("✅ Account & Pond details updated successfully!")
                            st.rerun()
                        else:
                            st.error("❌ Failed to update database.")
                    else:
                        if not (new_password and new_password == confirm_new_password):
                            st.warning("⚠️ Admin accounts do not have associated pond nodes. Only password can be updated.")
                        else:
                            st.rerun()
                            
                if is_admin and col_del and acc['id'] != 1:  
                    if col_del.form_submit_button("🗑️ Delete Account", type="secondary", use_container_width=True):
                        if admin_delete_account(acc['id']):
                            st.success(f"✅ Deleted user {acc['username']}.")
                            st.rerun()
                        else:
                            st.error("❌ Failed to delete account.")
