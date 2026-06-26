#!/usr/bin/env python3
"""
youtube_upload.py — upload a finished video to YOUR YouTube channel via the
YouTube Data API v3. Uses the Google OAuth "installed app" flow (one-time
browser sign-in), then caches the token for future runs.

What you need ONCE (free):
  1. Google Cloud Console -> create/pick a project.
  2. Enable "YouTube Data API v3".
  3. Create an OAuth client ID of type "Desktop app".
  4. Download it as client_secret.json into this folder.
  (Add yourself as a Test User on the OAuth consent screen if it's in "Testing".)

Then run:
  python3 youtube_upload.py \
    --video "why-do-you-have-an-appendix.FINAL.mp4" \
    --title "Why Do You Have an Appendix? The 150-Year Mistake" \
    --description-file "youtube-metadata-description.txt" \
    --tags "appendix,evolution,microbiome,science" \
    --privacy unlisted

NOTE: Apps that haven't been verified by Google can only upload videos as
PRIVATE — you then flip them to Unlisted/Public in YouTube Studio. Once your
project is verified, --privacy unlisted/public works directly.

Requires: google-api-python-client, google-auth-oauthlib (already installed here).
"""
from __future__ import annotations

import argparse
import os
import sys

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def get_credentials(client_secret: str, token_path: str):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    creds = None
    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(client_secret):
                sys.exit(
                    f"Missing OAuth client secret: {client_secret}\n"
                    "Create a 'Desktop app' OAuth client in Google Cloud Console "
                    "(with YouTube Data API v3 enabled) and download it here."
                )
            flow = InstalledAppFlow.from_client_secrets_file(client_secret, SCOPES)
            creds = flow.run_local_server(port=0)  # opens a browser for consent
        with open(token_path, "w") as f:
            f.write(creds.to_json())
        os.chmod(token_path, 0o600)
    return creds


def main():
    ap = argparse.ArgumentParser(description="Upload a video to your YouTube channel.")
    ap.add_argument("--video", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--description", default="")
    ap.add_argument("--description-file", help="read description text from this file (overrides --description)")
    ap.add_argument("--tags", default="", help="comma-separated")
    ap.add_argument("--category", default="27", help="YouTube category id (27=Education)")
    ap.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    ap.add_argument("--made-for-kids", action="store_true")
    ap.add_argument("--client-secret", default="client_secret.json")
    ap.add_argument("--token", default="youtube_token.json")
    args = ap.parse_args()

    if not os.path.isfile(args.video):
        sys.exit(f"Video not found: {args.video}")
    description = args.description
    if args.description_file:
        with open(args.description_file, encoding="utf-8") as f:
            description = f.read()

    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from googleapiclient.errors import HttpError

    creds = get_credentials(args.client_secret, args.token)
    youtube = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": args.title,
            "description": description,
            "tags": [t.strip() for t in args.tags.split(",") if t.strip()],
            "categoryId": args.category,
        },
        "status": {
            "privacyStatus": args.privacy,
            "selfDeclaredMadeForKids": args.made_for_kids,
        },
    }

    media = MediaFileUpload(args.video, chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    print(f"Uploading {args.video} ({os.path.getsize(args.video)/1e6:.1f} MB) as '{args.privacy}' ...")
    response = None
    try:
        while response is None:
            status, response = request.next_chunk()
            if status:
                print(f"  {int(status.progress() * 100)}%", flush=True)
    except HttpError as e:
        sys.exit(f"YouTube API error: {e}")

    vid = response["id"]
    print("\n✓ Uploaded.")
    print(f"  Video ID: {vid}")
    print(f"  URL: https://youtu.be/{vid}")
    print(f"  Studio: https://studio.youtube.com/video/{vid}/edit")
    if args.privacy != "private":
        print("  (If it shows as Private anyway, your API project isn't verified yet — "
              "flip it to Unlisted/Public in YouTube Studio.)")


if __name__ == "__main__":
    main()
