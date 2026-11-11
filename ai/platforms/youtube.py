"""YouTube agent — uploads approved Shorts with Google OAuth written from scratch (no Google SDK).

    python -m ai.platforms.youtube login                 # once per channel: opens Google, you click Allow
    python -m ai.platforms.youtube upload <short_dir>    # uploads one APPROVED Short (private / scheduled)
    python -m ai.platforms.youtube whoami                # which channel is connected

How "Sign in with Google" works (OAuth 2.0 for installed apps, with PKCE):
  1. We make a random secret (code_verifier) and send only its SHA-256 hash (code_challenge) to Google.
  2. Your browser opens Google's consent page; you log in as the CHANNEL owner and click Allow.
  3. Google redirects to a tiny server on 127.0.0.1 here with a one-time "code".
  4. We swap code + the original verifier for tokens. The verifier proves we started the flow —
     a stolen code alone is useless (that's PKCE).
  5. access_token (~1 h) is used for API calls; refresh_token (long-lived) gets new access tokens.
Upload = "resumable upload": first POST the metadata → Google returns an upload URL → PUT the file in
chunks (a dropped connection can continue instead of restarting).

Secrets: client_secret.json (project root) and data/secrets/token_youtube_<channel>.json are
git-ignored; tokens are never printed. Scopes: upload + force-ssl (needed for captions).
Google rule: projects not yet audited can only upload PRIVATE videos — apply for the YouTube API
audit before going public (see docs/learn/PHASE5_PUBLISHING.md).
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import sys
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import requests

ROOT = Path(__file__).resolve().parents[2]
CLIENT = ROOT / "client_secret.json"
TOKENS = ROOT / "data" / "secrets"
SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.force-ssl"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3"
CHUNK = 8 * 1024 * 1024
CATEGORY_FILM_ANIMATION = "1"


def client() -> dict:
    if not CLIENT.exists():
        raise SystemExit("client_secret.json missing — create an OAuth 'Desktop app' client in Google Cloud and "
                         "save it in the project root (see HANDOFF.md, Phase 5).")
    c = json.loads(CLIENT.read_text(encoding="utf-8"))
    return c.get("installed") or c.get("web")


def token_path(channel: str) -> Path:
    return TOKENS / f"token_youtube_{channel}.json"


# ---------- OAuth: login once, refresh forever ----------

def login(channel: str = "hi_mythology") -> None:
    c = client()
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    got: dict = {}

    class Catch(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            got.update({k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write("<h2>Connected ✅ — you can close this tab.</h2>".encode())

    srv = HTTPServer(("127.0.0.1", 0), Catch)  # port 0 = any free port
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = AUTH_URL + "?" + urlencode({
        "client_id": c["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": SCOPES,
        "code_challenge": challenge, "code_challenge_method": "S256", "state": state,
        "access_type": "offline", "prompt": "consent"})
    print("[youtube] Opening Google. Log in with the CHANNEL account (MythoLogic) and pick the MythoLogic "
          "channel if Google asks, then click Allow.\n          If no browser opens, paste this link:\n" + url)
    webbrowser.open(url)
    while "code" not in got and "error" not in got:
        srv.handle_request()
    srv.server_close()
    if got.get("state") != state:
        raise SystemExit("OAuth state mismatch — aborted (possible tampering).")
    if "error" in got:
        raise SystemExit(f"Google returned: {got['error']}")
    r = requests.post(TOKEN_URL, data={
        "code": got["code"], "client_id": c["client_id"], "client_secret": c.get("client_secret", ""),
        "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier}, timeout=30)
    if r.status_code != 200:
        raise SystemExit(f"token exchange failed: {r.json().get('error_description', r.status_code)}")
    tok = r.json()
    tok["expires_at"] = time.time() + tok.get("expires_in", 3600) - 60
    TOKENS.mkdir(parents=True, exist_ok=True)
    token_path(channel).write_text(json.dumps(tok), encoding="utf-8")
    print(f"[youtube] connected ✅ — token saved for channel '{channel}' (git-ignored).")
    whoami(channel)


def access_token(channel: str) -> str:
    p = token_path(channel)
    if not p.exists():
        raise SystemExit(f"not connected — run: python -m ai.platforms.youtube login")
    tok = json.loads(p.read_text(encoding="utf-8"))
    if time.time() < tok.get("expires_at", 0):
        return tok["access_token"]
    c = client()
    r = requests.post(TOKEN_URL, data={"client_id": c["client_id"], "client_secret": c.get("client_secret", ""),
                                       "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"},
                      timeout=30)
    if r.status_code != 200:
        raise SystemExit("token refresh failed — run login again (in 'Testing' mode Google expires "
                         "refresh tokens after 7 days; publish the consent screen to avoid that).")
    new = r.json()
    tok.update(access_token=new["access_token"], expires_at=time.time() + new.get("expires_in", 3600) - 60)
    p.write_text(json.dumps(tok), encoding="utf-8")
    return tok["access_token"]


def _auth(channel: str) -> dict:
    return {"Authorization": f"Bearer {access_token(channel)}"}


def _check(r: requests.Response, what: str) -> dict:
    if r.status_code >= 300:
        msg = r.json().get("error", {}).get("message", r.text[:300]) if r.text else r.status_code
        raise SystemExit(f"YouTube {what} failed ({r.status_code}): {msg}")
    return r.json() if r.text else {}


def whoami(channel: str = "hi_mythology") -> dict:
    d = _check(requests.get(f"{API}/channels", params={"part": "snippet", "mine": "true"},
                            headers=_auth(channel), timeout=30), "channels.list")
    for it in d.get("items", []):
        print(f"[youtube] connected channel: {it['snippet']['title']} ({it['id']})")
    return d


# ---------- upload ----------

def upload(short_dir: Path, channel: str = "hi_mythology", publish_at: datetime | None = None) -> str:
    post_file = short_dir / "post.json"
    post = json.loads(post_file.read_text(encoding="utf-8"))
    if post.get("status") != "approved":
        raise SystemExit(f"{short_dir.name}: status is '{post.get('status')}' — only APPROVED Shorts are uploaded.")
    if post.get("youtube", {}).get("video_id"):
        raise SystemExit(f"already uploaded: https://youtu.be/{post['youtube']['video_id']}")
    yt = post["seo"]["youtube_short"]
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": False}
    if publish_at:  # scheduled: stays private until publishAt, then YouTube makes it public
        status["publishAt"] = publish_at.astimezone().isoformat()
    meta = {"snippet": {"title": yt["title"][:100], "description": yt["description"][:5000],
                        "tags": yt["tags"], "categoryId": CATEGORY_FILM_ANIMATION,
                        "defaultLanguage": "hi", "defaultAudioLanguage": "hi"},
            "status": status}
    video = short_dir / post["video"]
    size = video.stat().st_size
    # 1) start a resumable session with the metadata
    r = requests.post(f"{UPLOAD}/videos", params={"uploadType": "resumable", "part": "snippet,status"},
                      headers=_auth(channel) | {"Content-Type": "application/json; charset=UTF-8",
                                                "X-Upload-Content-Type": "video/mp4",
                                                "X-Upload-Content-Length": str(size)},
                      data=json.dumps(meta), timeout=60)
    _check(r, "upload start") if r.status_code >= 300 else None
    session = r.headers["Location"]
    # 2) send the file in chunks; 308 = "keep going", 200/201 = done
    sent, result = 0, None
    with open(video, "rb") as fh:
        while sent < size:
            chunk = fh.read(CHUNK)
            end = sent + len(chunk) - 1
            r = requests.put(session, data=chunk, timeout=300,
                             headers=_auth(channel) | {"Content-Range": f"bytes {sent}-{end}/{size}"})
            if r.status_code in (200, 201):
                result = r.json()
                break
            if r.status_code != 308:
                _check(r, "upload chunk")
            sent = end + 1
            print(f"[youtube] uploaded {sent * 100 // size}%", flush=True)
    vid = result["id"]
    # 3) Hindi captions (helps search + accessibility)
    srt = short_dir / post.get("captions", "captions.srt")
    if srt.exists():
        boundary = "mythologic" + secrets.token_hex(8)
        body = (f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n"
                + json.dumps({"snippet": {"videoId": vid, "language": "hi", "name": "हिन्दी"}})
                + f"\r\n--{boundary}\r\nContent-Type: application/octet-stream\r\n\r\n").encode() \
            + srt.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
        r = requests.post(f"{UPLOAD}/captions", params={"uploadType": "multipart", "part": "snippet"},
                          headers=_auth(channel) | {"Content-Type": f"multipart/related; boundary={boundary}"},
                          data=body, timeout=60)
        if r.status_code >= 300:
            print(f"[youtube] captions not uploaded ({r.status_code}) — video is fine", flush=True)
    post["youtube"] = {"video_id": vid, "uploaded_at": datetime.now().isoformat(timespec="seconds"),
                       "privacy": result.get("status", {}).get("privacyStatus"),
                       "publish_at": status.get("publishAt")}
    post["status"] = "posted" if not publish_at else "scheduled"
    post_file.write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[youtube] ✅ https://youtu.be/{vid}  ({post['youtube']['privacy']}"
          f"{', goes public ' + status['publishAt'] if publish_at else ''})")
    return vid


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "whoami"
    if cmd == "login":
        login()
    elif cmd == "whoami":
        whoami()
    elif cmd == "upload":
        upload(Path(sys.argv[2]))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
