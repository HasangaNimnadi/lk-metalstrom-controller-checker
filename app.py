import json
from pathlib import Path
import streamlit as st
import streamlit.components.v1 as components

from aircraft_data import AIRCRAFT_PROFILES
from ai_coach import analyze_controller_telemetry
from google_drive_auth import (
    get_login_url,
    handle_oauth_callback,
    save_report_to_drive,
    list_drive_reports,
)

st.set_page_config(
    page_title="LK Metalstrom Controller checker by KALUM",
    page_icon="✈️",
    layout="wide",
)

# Handle Google OAuth redirect if returning from sign-in
if "google_oauth" in st.secrets:
    try:
        handle_oauth_callback()
    except Exception as e:
        st.warning(f"Google login could not be completed: {e}")

# Header
st.markdown(
    """
    <h1 style="margin-bottom:0;color:#00F5FF;">✈️ LK Metalstrom Controller checker by KALUM</h1>
    <p style="color:#8AA4C8;margin-top:4px;">
      Pro-grade PC Controller Telemetry, Circularity, Curves, Haptics, AI Tuning & Metalstorm Training Ground
    </p>
    """,
    unsafe_allow_html=True,
)

# Sidebar: Aircraft Selector & Google Account Login
with st.sidebar:
    st.header("🛩️ Select Metalstorm Aircraft")
    selected_jet = st.selectbox("Active Jet Profile", list(AIRCRAFT_PROFILES.keys()))
    jet_info = AIRCRAFT_PROFILES[selected_jet]

    st.metric("Role", jet_info["role"])
    col_a, col_b = st.columns(2)
    col_a.metric("Agility", f"{jet_info['agility']}/100")
    col_b.metric("Turn Rate", f"{jet_info['turn_rate']}°/s")
    st.caption(f"💡 {jet_info['notes']}")

    st.markdown("### 🔐 Google Account & Drive")
    if "google_oauth" not in st.secrets:
        st.info("Add `[google_oauth]` in Streamlit Secrets to enable Google Drive sync.")
    elif "google_user" not in st.session_state:
        login_url = get_login_url()
        st.link_button("Sign in with Google", login_url, use_container_width=True)
    else:
        user = st.session_state["google_user"]
        st.success(f"Signed in as **{user['name']}**")
        st.caption(user["email"])
        if st.button("Sign Out", use_container_width=True):
            st.session_state.pop("google_creds", None)
            st.session_state.pop("google_user", None)
            st.rerun()

# Load & inject aircraft data into the live browser HUD
hud_path = Path(__file__).parent / "controller_hud.html"
hud_html = hud_path.read_text(encoding="utf-8")
aircraft_payload = {"name": selected_jet, **jet_info}
hud_html = hud_html.replace("__AIRCRAFT_JSON__", json.dumps(aircraft_payload))

components.html(hud_html, height=960, scrolling=True)

# AI Coach & Google Drive Cloud Save Section
st.markdown("## 🤖 AI Controller Coach & Google Drive Cloud Save")
telemetry_text = st.text_area(
    "Paste Telemetry JSON here (click 'Copy Telemetry JSON' at the top of the HUD above):",
    height=150,
    placeholder='{"controller_name": "Xbox Wireless Controller", "polling_rate_hz": 125, ...}',
)

col1, col2 = st.columns(2)

with col1:
    if st.button("✨ Run Gemini AI Analysis & Tuning", type="primary", use_container_width=True):
        if "GEMINI_API_KEY" not in st.secrets:
            st.error("Missing `GEMINI_API_KEY` in Streamlit Secrets.")
        elif not telemetry_text.strip():
            st.warning("Click 'Copy Telemetry JSON' in the HUD and paste it above first.")
        else:
            try:
                telemetry_dict = json.loads(telemetry_text)
                with st.spinner("Analyzing controller telemetry with Gemini AI..."):
                    advice = analyze_controller_telemetry(
                        st.secrets["GEMINI_API_KEY"],
                        telemetry_dict,
                        selected_jet,
                        jet_info,
                    )
                st.session_state["last_ai_advice"] = advice
            except json.JSONDecodeError:
                st.error("Invalid JSON. Please copy the full JSON text from the HUD box.")
            except Exception as e:
                st.error(f"AI Coach error: {e}")

with col2:
    if st.button("☁️ Save Report to My Google Drive", use_container_width=True):
        if "google_user" not in st.session_state:
            st.warning("Please sign in with Google in the left sidebar first.")
        elif not telemetry_text.strip():
            st.warning("Paste your Telemetry JSON above before saving.")
        else:
            try:
                telemetry_dict = json.loads(telemetry_text)
                report = {
                    "app": "LK Metalstrom Controller checker by KALUM",
                    "telemetry": telemetry_dict,
                    "ai_coaching": st.session_state.get("last_ai_advice", ""),
                }
                link = save_report_to_drive(report, selected_jet)
                st.success(f"Saved to your Google Drive! [Open Report]({link})")
            except Exception as e:
                st.error(f"Drive save failed: {e}")

if "last_ai_advice" in st.session_state:
    st.markdown("### 🧠 Gemini AI Tuning Report")
    st.markdown(st.session_state["last_ai_advice"])

if "google_user" in st.session_state:
    with st.expander("📁 My Saved Reports in Google Drive"):
        try:
            files = list_drive_reports()
            if not files:
                st.caption("No reports saved yet.")
            else:
                for f in files:
                    st.markdown(f"- [{f['name']}]({f.get('webViewLink', '#')}) — `{f.get('createdTime', '')}`")
        except Exception as e:
            st.error(f"Could not list Drive reports: {e}")
