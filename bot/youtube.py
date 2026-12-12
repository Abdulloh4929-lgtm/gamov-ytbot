"""YouTube Data API v3 (upload, thumbnails) and YouTube Analytics API v2 (performance)."""
from datetime import date, timedelta

from .util import env

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


def credentials():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request

    creds = Credentials(
        token=None,
        refresh_token=env("YT_REFRESH_TOKEN"),
        client_id=env("YT_CLIENT_ID"),
        client_secret=env("YT_CLIENT_SECRET"),
        token_uri="https://oauth2.googleapis.com/token",
        scopes=SCOPES,
    )
    creds.refresh(Request())
    return creds


def _yt():
    from googleapiclient.discovery import build

    return build("youtube", "v3", credentials=credentials(), cache_discovery=False)


def _yta():
    from googleapiclient.discovery import build

    return build("youtubeAnalytics", "v2", credentials=credentials(), cache_discovery=False)


def upload(video_path, title, description, tags, cfg, thumbnail=None, publish_at=None):
    from googleapiclient.http import MediaFileUpload

    yt = _yt()
    status = {"privacyStatus": cfg.get("privacy", "public"), "selfDeclaredMadeForKids": cfg.get("made_for_kids", False)}
    if publish_at:
        status = {"privacyStatus": "private", "publishAt": publish_at, "selfDeclaredMadeForKids": cfg.get("made_for_kids", False)}
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": tags,
            "categoryId": cfg.get("category_id", "26"),
            "defaultLanguage": cfg.get("language", "en"),
            "defaultAudioLanguage": cfg.get("language", "en"),
        },
        "status": status,
    }
    media = MediaFileUpload(str(video_path), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    vid = resp["id"]
    thumb_ok = None
    if thumbnail:
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumbnail), mimetype="image/jpeg")).execute()
            thumb_ok = True
        except Exception as e:  # custom thumbnails need a phone-verified channel
            thumb_ok = f"thumbnail not set: {str(e)[:160]}"
    return {"id": vid, "privacy": resp.get("status", {}).get("privacyStatus"), "thumbnail": thumb_ok}


def channel_stats():
    yt = _yt()
    r = yt.channels().list(part="snippet,statistics,status", mine=True).execute()
    item = (r.get("items") or [{}])[0]
    return {
        "title": item.get("snippet", {}).get("title"),
        "subscribers": int(item.get("statistics", {}).get("subscriberCount", 0)),
        "views": int(item.get("statistics", {}).get("viewCount", 0)),
        "videos": int(item.get("statistics", {}).get("videoCount", 0)),
    }


def video_status(ids):
    """Detect videos locked private or rejected (e.g. unverified API project)."""
    if not ids:
        return {}
    yt = _yt()
    out = {}
    for i in range(0, len(ids), 50):
        r = yt.videos().list(part="status,statistics", id=",".join(ids[i:i + 50])).execute()
        for it in r.get("items", []):
            st = it.get("status", {})
            out[it["id"]] = {
                "privacy": st.get("privacyStatus"),
                "upload_status": st.get("uploadStatus"),
                "rejection": st.get("rejectionReason") or st.get("failureReason"),
                "views": int(it.get("statistics", {}).get("viewCount", 0)),
                "likes": int(it.get("statistics", {}).get("likeCount", 0)),
                "comments": int(it.get("statistics", {}).get("commentCount", 0)),
            }
    return out


def video_analytics(days=28):
    yta = _yta()
    end = date.today()
    start = end - timedelta(days=days)
    r = yta.reports().query(
        ids="channel==MINE",
        startDate=start.isoformat(),
        endDate=end.isoformat(),
        metrics="views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,likes,subscribersGained",
        dimensions="video",
        sort="-views",
        maxResults=200,
    ).execute()
    cols = [c["name"] for c in r.get("columnHeaders", [])]
    return [dict(zip(cols, row)) for row in r.get("rows", [])]


def daily_totals(days=7):
    yta = _yta()
    end = date.today()
    start = end - timedelta(days=days)
    r = yta.reports().query(
        ids="channel==MINE", startDate=start.isoformat(), endDate=end.isoformat(),
        metrics="views,estimatedMinutesWatched,subscribersGained,subscribersLost", dimensions="day", sort="day",
    ).execute()
    cols = [c["name"] for c in r.get("columnHeaders", [])]
    return [dict(zip(cols, row)) for row in r.get("rows", [])]
