#!/usr/bin/env python3
"""
elevenlabs_tts.py — Stage 1.5 of the faceless-video skill (optional).

Turn the Stage 1 voiceover script into a finished narration MP3 using an
ElevenLabs *Instant Voice Clone* of the creator's own voice — instead of the
human recording it themselves. The generated MP3 is dropped into the project
folder and becomes the "recording" that Stage 2 (transcribe.py) timestamps, so
everything downstream (images, stitch) is unchanged.

No third-party packages required: uses only the Python standard library
(urllib). ffmpeg/ffprobe must be on PATH (used to concatenate audio chunks).

Typical use
-----------
First run (clone the voice from sample(s), then synthesize the whole script):

    python3 elevenlabs_tts.py \
        --script        "/path/why-do-you-have-an-appendix.txt" \
        --voice-samples "/path/my voice" \
        --voice-name    "My narration"

Later runs reuse the cached voice_id automatically (see --voice-id / cache).

API key resolution order:
    1. --api-key
    2. $ELEVENLABS_API_KEY
    3. $XI_API_KEY
    4. key file: --api-key-file, else ~/.config/faceless-video/elevenlabs_key

Voice id resolution order:
    1. --voice-id
    2. cache file (.elevenlabs_voice.json next to the script) keyed by voice name
    3. clone a new IVC voice from --voice-samples and cache it
"""

import argparse
import json
import mimetypes
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

API_BASE = "https://api.elevenlabs.io"
DEFAULT_KEY_FILE = os.path.expanduser("~/.config/faceless-video/elevenlabs_key")
AUDIO_EXTS = (".mp3", ".wav", ".m4a", ".flac", ".ogg", ".webm", ".aac", ".mp4")


# ----------------------------------------------------------------------------- key / voice resolution
def resolve_api_key(args):
    if args.api_key:
        return args.api_key.strip()
    for env in ("ELEVENLABS_API_KEY", "XI_API_KEY"):
        if os.environ.get(env):
            return os.environ[env].strip()
    path = args.api_key_file or DEFAULT_KEY_FILE
    if os.path.isfile(path):
        with open(path) as f:
            return f.read().strip()
    sys.exit(
        "No ElevenLabs API key found. Pass --api-key, set $ELEVENLABS_API_KEY, "
        f"or write the key to {DEFAULT_KEY_FILE}"
    )


def cache_path(script_path):
    return os.path.join(os.path.dirname(os.path.abspath(script_path)), ".elevenlabs_voice.json")


def load_cache(script_path):
    p = cache_path(script_path)
    if os.path.isfile(p):
        try:
            return json.load(open(p))
        except Exception:
            return {}
    return {}


def save_cache(script_path, cache):
    p = cache_path(script_path)
    try:
        with open(p, "w") as f:
            json.dump(cache, f, indent=2)
        os.chmod(p, 0o600)
    except Exception as e:
        print(f"  (warning: could not write voice cache: {e})", file=sys.stderr)


def find_samples(path):
    """A folder -> all audio files inside; a single file -> just that file."""
    if os.path.isdir(path):
        files = [
            os.path.join(path, f)
            for f in sorted(os.listdir(path))
            if f.lower().endswith(AUDIO_EXTS) and not f.startswith(".")
        ]
        if not files:
            sys.exit(f"No audio samples found in {path}")
        return files
    if os.path.isfile(path):
        return [path]
    sys.exit(f"Voice sample path not found: {path}")


# ----------------------------------------------------------------------------- HTTP helpers
def _multipart(fields, files):
    boundary = "----FacelessVideo" + uuid.uuid4().hex
    out = bytearray()
    for name, value in fields:
        out += f"--{boundary}\r\n".encode()
        out += f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
        out += f"{value}\r\n".encode()
    for name, filepath in files:
        fname = os.path.basename(filepath)
        ctype = mimetypes.guess_type(filepath)[0] or "application/octet-stream"
        with open(filepath, "rb") as f:
            data = f.read()
        out += f"--{boundary}\r\n".encode()
        out += (
            f'Content-Disposition: form-data; name="{name}"; filename="{fname}"\r\n'
        ).encode()
        out += f"Content-Type: {ctype}\r\n\r\n".encode()
        out += data
        out += b"\r\n"
    out += f"--{boundary}--\r\n".encode()
    return boundary, bytes(out)


def clone_voice(api_key, name, sample_paths, remove_noise=False):
    """POST /v1/voices/add — create an Instant Voice Clone. Returns voice_id."""
    fields = [("name", name)]
    if remove_noise:
        fields.append(("remove_background_noise", "true"))
    files = [("files", p) for p in sample_paths]
    boundary, body = _multipart(fields, files)
    req = urllib.request.Request(
        f"{API_BASE}/v1/voices/add",
        data=body,
        method="POST",
        headers={
            "xi-api-key": api_key,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            payload = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        _die_http("voice clone (/v1/voices/add)", e)
    vid = payload.get("voice_id")
    if not vid:
        sys.exit(f"Voice clone returned no voice_id: {payload}")
    return vid


def tts_chunk(api_key, voice_id, text, model, settings, prev_ids, prev_text, next_text,
              out_path, output_format="mp3_44100_128"):
    """POST /v1/text-to-speech/{voice_id}. Returns the request-id header (for stitching)."""
    body = {
        "text": text,
        "model_id": model,
        "voice_settings": settings,
    }
    if prev_ids:
        body["previous_request_ids"] = prev_ids[-3:]
    elif prev_text:
        body["previous_text"] = prev_text
    if next_text:
        body["next_text"] = next_text

    url = f"{API_BASE}/v1/text-to-speech/{voice_id}?output_format={output_format}"
    data = json.dumps(body).encode()
    for attempt in range(5):
        req = urllib.request.Request(
            url, data=data, method="POST",
            headers={
                "xi-api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                audio = resp.read()
                req_id = resp.headers.get("request-id") or resp.headers.get("x-request-id")
            with open(out_path, "wb") as f:
                f.write(audio)
            return req_id
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 4:  # rate limited -> back off
                wait = 5 * (attempt + 1)
                print(f"    rate limited, retrying in {wait}s ...", file=sys.stderr)
                time.sleep(wait)
                continue
            _die_http(f"text-to-speech (chunk -> {os.path.basename(out_path)})", e)


def _die_http(what, e):
    try:
        detail = e.read().decode()
    except Exception:
        detail = ""
    msg = f"ElevenLabs API error during {what}: HTTP {e.code} {e.reason}\n{detail}"
    if e.code in (401, 403):
        msg += (
            "\n\nHint: a 401/403 usually means the API key is wrong, or your plan "
            "doesn't allow this. Instant Voice Cloning requires a paid plan (Starter+)."
        )
    sys.exit(msg)


# ----------------------------------------------------------------------------- text chunking
def split_text(text, max_chars=2400):
    """Group whole paragraphs into chunks under max_chars; split giant paragraphs by sentence."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, cur = [], ""
    for para in paras:
        if len(para) > max_chars:  # rare: split a huge paragraph on sentence boundaries
            if cur:
                chunks.append(cur)
                cur = ""
            for sent in re.split(r"(?<=[.!?])\s+", para):
                if len(cur) + len(sent) + 1 > max_chars and cur:
                    chunks.append(cur)
                    cur = ""
                cur = f"{cur} {sent}".strip()
            continue
        if len(cur) + len(para) + 2 > max_chars and cur:
            chunks.append(cur)
            cur = ""
        cur = f"{cur}\n\n{para}".strip()
    if cur:
        chunks.append(cur)
    return chunks


# ----------------------------------------------------------------------------- audio concat
def concat_audio(chunk_paths, out_path):
    if len(chunk_paths) == 1:
        # single chunk: just re-encode to a clean final mp3
        cmd = ["ffmpeg", "-y", "-i", chunk_paths[0], "-c:a", "libmp3lame", "-q:a", "2", out_path]
    else:
        listfile = out_path + ".concat.txt"
        with open(listfile, "w") as f:
            for p in chunk_paths:
                f.write(f"file '{os.path.abspath(p)}'\n")
        cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", listfile,
               "-c:a", "libmp3lame", "-q:a", "2", out_path]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        sys.exit(f"ffmpeg concat failed:\n{res.stderr[-1500:]}")
    if len(chunk_paths) > 1:
        try:
            os.remove(out_path + ".concat.txt")
        except OSError:
            pass


def audio_duration(path):
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=noprint_wrappers=1:nokey=1", path],
            capture_output=True, text=True,
        )
        return float(out.stdout.strip())
    except Exception:
        return None


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="Synthesize the Stage 1 script with an ElevenLabs voice clone.")
    ap.add_argument("--script", required=True, help="Path to the Stage 1 .txt voiceover script")
    ap.add_argument("--voice-samples", help="Folder of (or single) audio sample(s) of the voice to clone")
    ap.add_argument("--voice-name", default="Faceless narration", help="Name for the cloned voice")
    ap.add_argument("--voice-id", help="Use an existing ElevenLabs voice_id (skip cloning)")
    ap.add_argument("--out", help="Output mp3 path (default: <script-stem>.mp3 beside the script)")
    ap.add_argument("--model", default="eleven_multilingual_v2",
                    help="ElevenLabs model_id (eleven_multilingual_v2 [default], eleven_turbo_v2_5, eleven_v3)")
    ap.add_argument("--stability", type=float, default=0.5)
    ap.add_argument("--similarity", type=float, default=0.8, help="similarity_boost")
    ap.add_argument("--style", type=float, default=0.0)
    ap.add_argument("--no-speaker-boost", action="store_true")
    ap.add_argument("--max-chars", type=int, default=2400, help="max characters per TTS request chunk")
    ap.add_argument("--remove-noise", action="store_true", help="isolate voice from background noise on clone")
    ap.add_argument("--api-key")
    ap.add_argument("--api-key-file")
    ap.add_argument("--reclone", action="store_true", help="force a fresh clone even if one is cached")
    args = ap.parse_args()

    if not os.path.isfile(args.script):
        sys.exit(f"Script not found: {args.script}")
    api_key = resolve_api_key(args)
    with open(args.script) as f:
        text = f.read().strip()
    if not text:
        sys.exit("Script file is empty.")

    out_path = args.out or os.path.splitext(os.path.abspath(args.script))[0] + ".mp3"
    work = out_path + ".parts"
    os.makedirs(work, exist_ok=True)

    # ---- resolve voice id (use / cache / clone) ----
    cache = load_cache(args.script)
    voice_id = args.voice_id
    if not voice_id and not args.reclone:
        voice_id = cache.get(args.voice_name)
    if voice_id:
        print(f"Using voice_id: {voice_id}")
    else:
        if not args.voice_samples:
            sys.exit("No --voice-id and no --voice-samples given. Provide one so I can clone or reuse a voice.")
        samples = find_samples(args.voice_samples)
        print(f"Cloning Instant Voice from {len(samples)} sample(s):")
        for s in samples:
            print(f"  - {s}")
        voice_id = clone_voice(api_key, args.voice_name, samples, remove_noise=args.remove_noise)
        cache[args.voice_name] = voice_id
        save_cache(args.script, cache)
        print(f"  -> cloned voice_id: {voice_id} (cached)")

    # ---- chunk + synthesize ----
    settings = {
        "stability": args.stability,
        "similarity_boost": args.similarity,
        "style": args.style,
        "use_speaker_boost": not args.no_speaker_boost,
    }
    chunks = split_text(text, args.max_chars)
    print(f"\nSynthesizing {len(chunks)} chunk(s) with model '{args.model}' ...")
    chunk_paths, req_ids = [], []
    for i, chunk in enumerate(chunks):
        cp = os.path.join(work, f"chunk_{i:03d}.mp3")
        prev_text = chunks[i - 1][-400:] if i > 0 else None
        next_text = chunks[i + 1][:400] if i < len(chunks) - 1 else None
        print(f"  chunk {i + 1}/{len(chunks)} ({len(chunk)} chars) ...", flush=True)
        rid = tts_chunk(api_key, voice_id, chunk, args.model, settings,
                        req_ids, prev_text, next_text, cp)
        if rid:
            req_ids.append(rid)
        chunk_paths.append(cp)

    # ---- stitch ----
    print("\nStitching chunks into final narration ...")
    concat_audio(chunk_paths, out_path)
    dur = audio_duration(out_path)
    mm = f"{int(dur // 60)}:{int(dur % 60):02d}" if dur else "?"
    print(f"\n✓ Voiceover written: {out_path}")
    print(f"  duration: {mm}  ({dur:.1f}s)" if dur else "  duration: unknown")
    print(f"  voice_id: {voice_id}")
    print("\nNext: run scripts/transcribe.py on this folder to timestamp it (Stage 2).")


if __name__ == "__main__":
    main()
