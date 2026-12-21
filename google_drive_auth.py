import json
from datetime import datetime, timezone
import streamlit as st
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaInMemoryUpload

SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/drive.file",
]
FOLDER_NAME = "LK_Metalstrom_Controller_Reports"


def _build_flow() -> Flow:
    oauth_cfg = st.secrets["google_oauth"]
    client_config = {
        "web": {
            "client_id": oauth_cfg["client_id"],
            "client_secret": oauth_cfg["client_secret"],
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [oauth_cfg["redirect_uri"]],
        }
    }
    return Flow.from_client_config(
        client_config=client_config,
        scopes=SCOPES,
        redirect_uri=oauth_cfg["redirect_uri"],
        autogenerate_code_verifier=False,
    )
    )


def get_login_url() -> str:
    flow = _build_flow()
    auth_url, state = flow.authorization_url(
        access_type="offline",
        include_granted_scopes="true",
        prompt="consent",
    )
    st.session_state["oauth_state"] = state
    return auth_url


def handle_oauth_callback() -> bool:
    code = st.query_params.get("code")
    if not code or "google_creds" in st.session_state:
        return False

    flow = _build_flow()
    flow.fetch_token(code=code)
    creds = flow.credentials
    st.session_state["google_creds"] = json.loads(creds.to_json())

    # Fetch basic Google profile info
    oauth2_service = build("oauth2", "v2", credentials=creds)
    user_info = oauth2_service.userinfo().get().execute()
    st.session_state["google_user"] = {
        "name": user_info.get("name", "Pilot"),
        "email": user_info.get("email", ""),
        "picture": user_info.get("picture", ""),
    }

    st.query_params.clear()
    return True


def _get_drive_service():
    creds_dict = st.session_state.get("google_creds")
    if not creds_dict:
        return None
    creds = Credentials.from_authorized_user_info(creds_dict, SCOPES)
    return build("drive", "v3", credentials=creds)


def _get_or_create_folder(service) -> str:
    query = (
        f"name='{FOLDER_NAME}' and mimeType='application/vnd.google-apps.folder' "
        "and trashed=false"
    )
    res = service.files().list(q=query, spaces="drive", fields="files(id, name)").execute()
    files = res.get("files", [])
    if files:
        return files[0]["id"]

    folder_meta = {
        "name": FOLDER_NAME,
        "mimeType": "application/vnd.google-apps.folder",
    }
    folder = service.files().create(body=folder_meta, fields="id").execute()
    return folder["id"]


def save_report_to_drive(report_data: dict, aircraft_name: str) -> str:
    service = _get_drive_service()
    if not service:
        raise RuntimeError("Please sign in with Google first.")

    folder_id = _get_or_create_folder(service)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    safe_jet = aircraft_name.replace(" ", "_")
    filename = f"Metalstrom_Check_{safe_jet}_{ts}.json"

    media = MediaInMemoryUpload(
        json.dumps(report_data, indent=2).encode("utf-8"),
        mimetype="application/json",
        resumable=False,
    )
    file_meta = {"name": filename, "parents": [folder_id]}
    created = service.files().create(body=file_meta, media_body=media, fields="id, webViewLink").execute()
    return created.get("webViewLink", "")


def list_drive_reports(limit: int = 10) -> list:
    service = _get_drive_service()
    if not service:
        return []
    folder_id = _get_or_create_folder(service)
    query = f"'{folder_id}' in parents and trashed=false"
    res = (
        service.files()
        .list(
            q=query,
            pageSize=limit,
            orderBy="createdTime desc",
            fields="files(id, name, createdTime, webViewLink)",
        )
        .execute()
    )
    return res.get("files", [])
