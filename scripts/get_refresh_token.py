"""Run ONCE on your own computer to authorize the bot for your YouTube channel.

1. Download the OAuth client file from Google Cloud (Desktop app) and save it as client_secret.json here.
2. pip install google-auth-oauthlib
3. python scripts/get_refresh_token.py
4. Sign in with the Google account that owns the GAMOV Shop channel and pick that channel.
5. Copy the three printed values into GitHub → Settings → Secrets and variables → Actions.
"""
import json
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]

secret = Path(__file__).resolve().parent / "client_secret.json"
if not secret.exists():
    secret = Path("client_secret.json")
flow = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES)
creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
info = json.loads(secret.read_text())
client = info.get("installed") or info.get("web")
print("\nAdd these as GitHub Actions secrets:\n")
print("YT_CLIENT_ID =", client["client_id"])
print("YT_CLIENT_SECRET =", client["client_secret"])
print("YT_REFRESH_TOKEN =", creds.refresh_token)
