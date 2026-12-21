import json
from datetime import datetime, timezone
from urllib.parse import urlencode
import requests
import streamlit as st
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaInMemoryUpload

SCOPES = [
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/drive.file",
]
FOLDER_NAME = "LK_Metalstrom_Controller_Reports"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"


def get_login_url() -> str:
    oauth_cfg = st.secrets["google_oauth"]
    params = {
        "client_id": oauth_cfg["client_id"],
        "redirect_uri": oauth_cfg["redirect_uri"],
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "include_granted_scopes": "true",
        "prompt": "consent",
    }
    return f"{AUTH_URL}?{urlencode(params)}"


def handle_oauth_callback() -> bool:
    code = st.query_params.get("code")
    if not code or "google_creds" in st.session_state:
        return False

    oauth_cfg = st.secrets["google_oauth"]
    resp = requests.post(
        TOKEN_URL,
        data={
            "code": code,
            "client_id": oauth_cfg["client_id"],
            "client_secret": oauth_cfg["client_secret"],
            "redirect_uri": oauth_cfg["redirect_uri"],
            "grant_type": "authorization_code",
        },
        timeout=15,
    )
    if not resp.ok:
        st.query_params.clear()
        raise RuntimeError(f"Token exchange failed ({resp.status_code}): {resp.text}")

    tok = resp.json()
    creds = Credentials(
        token=tok["access_token"],
        refresh_token=tok.get("refresh_token"),
        token_uri=TOKEN_URL,
        client_id=oauth_cfg["client_id"],
        client_secret=oauth_cfg["client_secret"],
        scopes=SCOPES,
    )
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
