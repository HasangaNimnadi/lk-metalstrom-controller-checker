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

# Trim extra Streamlit top/bottom padding so everything fits in one screen
st.markdown(
    """
    <style>
      .block-container { padding-top: 1.2rem; padding-bottom: 0.5rem; max-width: 1320px; }
      header[data-testid="stHeader"] { background: transparent; }
      .app-header {
        display: flex; justify-content: space-between; align-items: center;
        margin-bottom: 0.4rem;
      }
      .app-title { font-size: 1.45rem; font-weight: 800; color: #0F172A; margin: 0; }
      .app-sub { font-size: 0.85rem; color: #64748B; margin: 0; }
    </style>
    """,
    unsafe_allow_html=True,
)

# Handle Google OAuth redirect
if "google_oauth" in st.secrets:
    try:
        handle_oauth_callback()
    except Exception as e:
        st.warning(f"Google login could not be completed: {e}")

# Sidebar: Aircraft & Google Account
with st.sidebar:
    st.markdown("### ✈️ Aircraft Profile")
    selected_jet = st.selectbox("Choose your Metalstorm jet", list(AIRCRAFT_PROFILES.keys()))
    jet_info = AIRCRAFT_PROFILES[selected_jet]

    c1, c2 = st.columns(2)
    c1.metric("Agility", f"{jet_info['agility']}")
    c2.metric("Turn", f"{jet_info['turn_rate']}°/s")
    st.caption(f"**{jet_info['role']}** — {jet_info['notes']}")

    st.markdown("### 🔐 Google Account")
    if "google_oauth" not in st.secrets:
        st.info("Configure `[google_oauth]` in Secrets to enable Google Drive.")
    elif "google_user" not in st.session_state:
        st.link_button("Sign in with Google", get_login_url(), use_container_width=True, type="primary")
    else:
        user = st.session_state["google_user"]
        st.success(f"Signed in as **{user['name']}**")
        st.caption(user["email"])
        if st.button("Sign Out", use_container_width=True):
            st.session_state.pop("google_creds", None)
            st.session_state.pop("google_user", None)
            st.rerun()

# Compact Header
st.markdown(
    """
    <div class="app-header">
      <div>
        <div class="app-title">LK Metalstrom Controller checker by KALUM</div>
        <div class="app-sub">Live Controller Diagnostics, Metalstorm Training Ground & AI Tuning Coach</div>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# Clean Top-Level Tabs (Zero Scrolling!)
tab_lab, tab_ai, tab_drive = st.tabs([
    "🎮 Live Controller Lab",
    "✨ AI Coach & Tuning",
    "☁️ Google Drive Reports",
])

with tab_lab:
    hud_path = Path(__file__).parent / "controller_hud.html"
    hud_html = hud_path.read_text(encoding="utf-8")
    hud_html = hud_html.replace("__AIRCRAFT_JSON__", json.dumps({"name": selected_jet, **jet_info}))
    components.html(hud_html, height=585, scrolling=False)

with tab_ai:
    col_left, col_right = st.columns([1, 1.3], gap="large")
    with col_left:
        st.markdown("#### 1. Paste Your Controller Snapshot")
        st.caption("In the **Live Controller Lab** tab, click **Copy Snapshot for AI & Drive**, then paste below.")
        telemetry_text = st.text_area(
            "Telemetry JSON",
            height=220,
            label_visibility="collapsed",
            placeholder='Press Ctrl+V here after clicking "Copy Snapshot for AI & Drive"...',
        )
        b1, b2 = st.columns(2)
        run_ai = b1.button("✨ Analyze with Gemini", type="primary", use_container_width=True)
        save_drive = b2.button("☁️ Save to Drive", use_container_width=True)

        if run_ai:
            if "GEMINI_API_KEY" not in st.secrets:
                st.error("Missing `GEMINI_API_KEY` in Streamlit Secrets.")
            elif not telemetry_text.strip():
                st.warning("Paste your telemetry snapshot above first.")
            else:
                try:
                    t_data = json.loads(telemetry_text)
                    with st.spinner("Gemini is analyzing your controller..."):
                        st.session_state["last_ai_advice"] = analyze_controller_telemetry(
                            st.secrets["GEMINI_API_KEY"], t_data, selected_jet, jet_info
                        )
                except json.JSONDecodeError:
                    st.error("Invalid JSON—please copy the snapshot again from the Live Controller Lab.")
                except Exception as e:
                    st.error(f"AI Coach error: {e}")

        if save_drive:
            if "google_user" not in st.session_state:
                st.warning("Sign in with Google in the left sidebar first.")
            elif not telemetry_text.strip():
                st.warning("Paste your telemetry snapshot above before saving.")
            else:
                try:
                    report = {
                        "app": "LK Metalstrom Controller checker by KALUM",
                        "telemetry": json.loads(telemetry_text),
                        "ai_coaching": st.session_state.get("last_ai_advice", ""),
                    }
                    link = save_report_to_drive(report, selected_jet)
                    st.success(f"Saved! [Open in Google Drive]({link})")
                except Exception as e:
                    st.error(f"Could not save to Drive: {e}")

    with col_right:
        st.markdown("#### 2. Personalized Tuning & Drills")
        if "last_ai_advice" in st.session_state:
            with st.container(border=True):
                st.markdown(st.session_state["last_ai_advice"])
        else:
            st.info("Your Gemini AI report will appear right here—complete with recommended Metalstorm deadzones, curve settings, and practice drills.")

with tab_drive:
    st.markdown("#### Your Saved Google Drive Reports")
    if "google_user" not in st.session_state:
        st.info("Sign in with Google in the left sidebar to view and manage your saved controller reports.")
    else:
        try:
            files = list_drive_reports()
            if not files:
                st.caption("No reports saved yet. Run a check and click **Save to Drive** in the AI Coach tab.")
            else:
                for f in files:
                    with st.container(border=True):
                        c_name, c_link = st.columns([3, 1])
                        c_name.markdown(f"**{f['name']}**  \n`{f.get('createdTime', '')}`")
                        c_link.link_button("Open in Drive", f.get("webViewLink", "#"), use_container_width=True)
        except Exception as e:
            st.error(f"Could not load Drive reports: {e}")
