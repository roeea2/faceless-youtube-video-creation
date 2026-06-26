# Setup — faceless-video skill

This skill is a four-stage pipeline for documentary-narrator "video essays" (the Zenn /
RealLifeLore / Johnny Harris style). It runs inside **Claude Code** as a user-invocable
skill, and leans on a few local tools and one image-generation backend. Here's everything
you need to run it on a fresh machine.

---

## 1. What each stage needs

| Stage | What it does | Hard requirements |
|---|---|---|
| **1 — Write the script** | Research real facts + write the voiceover script | Claude Code with web search (`WebSearch`/`WebFetch`, or a search MCP like Firecrawl). No local install. |
| **1.5 — Synthesize VO (optional)** | Clone the user's voice + narrate the script (ElevenLabs) instead of recording | ElevenLabs API key (**paid plan**), `ffmpeg`. See §6. |
| **2 — Transcribe** | Local Whisper → timestamped transcript + SRT/VTT | Python 3.9+, `openai-whisper`, `ffmpeg` |
| **3 — Generate images** | One illustrative image per timestamp | An image-generation backend (default: Higgsfield MCP). See §4. |
| **4 — Stitch the video** | FFmpeg-assembles images + VO into an MP4 | `ffmpeg` + `ffprobe` |
| **5 — Upload (optional)** | Push the finished MP4 to the user's YouTube channel | Google OAuth client (`client_secret.json`), `google-api-python-client`, `google-auth-oauthlib`. See §7. |

You can run Stage 1 and 2 with zero paid services. Stage 3 needs an image model; Stage 5
needs a Google account + a one-time OAuth setup.

---

## 2. Install the skill into Claude Code

Skills live in a `skills/` folder Claude Code reads. Copy the `faceless-video` folder there:

```bash
# user-level (available in every project):
mkdir -p ~/.claude/skills
cp -R skills/faceless-video ~/.claude/skills/

# OR project-level (just this repo):
mkdir -p .claude/skills
cp -R skills/faceless-video .claude/skills/
```

Restart Claude Code (or start a new session). You should now be able to type
`/faceless-video` or just ask it to "write me a faceless video script about X".

> The `name:` in `SKILL.md` frontmatter (`faceless-video`) is what registers the command.

---

## 3. Install the local tools (Stages 2 & 4)

### ffmpeg + ffprobe (required for transcribe + stitch)
```bash
# macOS
brew install ffmpeg
# Debian/Ubuntu
sudo apt-get install -y ffmpeg
# Windows
winget install Gyan.FFmpeg
```
Verify: `ffmpeg -version` and `ffprobe -version`.

### Python + Whisper (required for Stage 2)
```bash
python3 -m pip install -r requirements.txt
```
`requirements.txt` pins `openai-whisper`. The first transcription downloads the model
(`turbo` ≈ 1.5 GB) from OpenAI and caches it under `~/.cache/whisper`. After that it's offline.

Faster but slightly less accurate models: pass `--model small` or `--model base`.

> Apple Silicon / no GPU is fine — the script runs Whisper on CPU (`fp16=False`). A long
> VO just takes a few minutes.

---

## 4. Image generation backend (Stage 3)

The skill is written for the **Higgsfield MCP server** connected to Claude Code, using
`generate_image` (model `gpt_image_2`, 16:9).

**Connect Higgsfield (recommended):**
1. Sign in at <https://higgsfield.ai> and grab the MCP connection (Higgsfield exposes an MCP
   endpoint; the connect button/URL is in their dashboard under integrations / MCP).
2. Add it to Claude Code. Either:
   - **CLI:** `claude mcp add --transport http higgsfield <your-higgsfield-mcp-url>` (or
     `--transport sse` if that's what they provide), then restart Claude Code; or
   - **Claude.ai / Desktop:** add it under **Settings → Connectors → Add custom connector** and
     authorize.
3. Verify it's live: in a session the `generate_image`, `show_generations`, and `balance` tools
   should be available. The skill loads them via ToolSearch when Stage 3 runs.
4. Higgsfield is paid per generation (GPT Image 2 medium ≈ 2 credits/image). Preflight a large
   batch with `get_cost:true` before generating ~100 images.

**No Higgsfield?** Stage 3 is model-agnostic. Any text-to-image tool works as long as you:
- keep the locked STYLE block + `Avoid:` clause from `references/images.md` on every prompt
  (so the whole set looks like one hand), and
- save outputs as `NN_MM-SS.png` (zero-padded sequence) in one folder.

Drop-in alternatives:
- **OpenAI Images API** (`gpt-image-1` / DALL·E 3) — set `OPENAI_API_KEY`, request 1792×1024.
- **Replicate / Fal / Stability** — any flat-illustration-capable model.
- **Manual** — generate the images yourself, name them `NN_MM-SS.png`, and skip to Stage 4.

Stage 4 (`build_video.py`) only cares that the images are named in script order and that a
phrase SRT exists — it doesn't care how the images were made.

---

## 5. Quick end-to-end test

```bash
# Stage 2: transcribe a recording (point at the file OR its folder), with phrase chunks
python3 scripts/transcribe.py "/path/to/voiceover.m4a" --phrase --max-words 6

# Stage 3: generate NN_MM-SS.png images into an images/ folder (your backend of choice)

# Stage 4: stitch
python3 scripts/build_video.py --images "/path/to/images" --audio "/path/to/voiceover.m4a"
```

Output defaults to `<images-folder>/<audio-stem>.mp4`, 1920×1080, H.264 + AAC.

---

## 6. Optional: ElevenLabs voice-clone narration (Stage 1.5)

Instead of recording the voiceover by hand, Stage 1.5 can clone the creator's **own** voice
and read the Stage 1 script in it, producing the MP3 that Stage 2 transcribes. It uses only
the Python standard library (no SDK) plus `ffmpeg`.

**Plan requirement:** ElevenLabs **Instant Voice Cloning** needs a *paid* plan (Starter+).
A free-tier key will get a 401/403 on the clone step.

**Set the API key** (resolution order: `--api-key` → `$ELEVENLABS_API_KEY` → `$XI_API_KEY` → key file):

```bash
# recommended: a key file outside any repo, locked down
mkdir -p ~/.config/faceless-video
printf '%s' 'YOUR_ELEVENLABS_KEY' > ~/.config/faceless-video/elevenlabs_key
chmod 600 ~/.config/faceless-video/elevenlabs_key
# …or just: export ELEVENLABS_API_KEY=YOUR_ELEVENLABS_KEY
```

> **Never commit the key.** Keep it out of the project folder and out of anything you push.
> If a key is ever pasted into a shared transcript or file, rotate it in the ElevenLabs dashboard.

**Provide your voice sample (what gets cloned):** record **~30–60 seconds of clean speech**
— any recorder works (Voice Memos, <https://online-voice-recorder.com>, etc.). Save the
`.mp3`/`.wav`/`.m4a` into a folder and point `--voice-samples` at that folder. Record in the
**language you'll narrate in**: the clone captures your timbre and accent, so a Hebrew sample
gives a natural Hebrew clone (pair it with `--model eleven_v3`). More clean audio = a better clone.

**Run it:**

```bash
python3 scripts/elevenlabs_tts.py \
  --script        "/path/to/script.txt" \
  --voice-samples "/path/to/voice-samples-folder" \
  --voice-name    "My narration"
# later runs reuse the cached voice_id (.elevenlabs_voice.json beside the script)
```

Output is `<script-stem>.mp3` beside the script. Useful flags: `--voice-id` (skip cloning),
`--reclone`, `--model eleven_turbo_v2_5|eleven_v3`, `--stability`, `--similarity`, `--style`,
`--remove-noise`, `--max-chars`. Then hand straight to Stage 2 on that MP3.

---

## 7. Optional: upload to YouTube (Stage 5)

Stage 5 pushes the finished MP4 to the user's channel via the **YouTube Data API v3**, using
the bundled `scripts/youtube_upload.py`. Install the Google client libraries:

```bash
python3 -m pip install google-api-python-client google-auth-oauthlib
```

**One-time Google setup** (use the Google account that owns the YouTube channel):

1. **Project** — at <https://console.cloud.google.com> create/select a project.
2. **Enable the API** — <https://console.cloud.google.com/apis/library/youtube.googleapis.com> → **Enable**.
3. **OAuth consent screen** (APIs & Services → OAuth consent screen / "Google Auth Platform"):
   user type **External** → fill app name + your email → under **Test users**, add your own
   Gmail. Leaving it in "Testing" mode is fine.
4. **Credential** — APIs & Services → **Credentials → Create Credentials → OAuth client ID** →
   application type **Desktop app** → **Download JSON**.
5. Save it as **`client_secret.json`** next to the video (or pass `--client-secret <path>`).

**Run it:**

```bash
python3 scripts/youtube_upload.py \
  --video "/path/to/final.mp4" \
  --title "My great title" \
  --description-file "/path/to/description.txt" \
  --tags "tag1,tag2,tag3" \
  --privacy unlisted
```

The first run opens a browser → pick your account → approve (an "unverified app" warning is
expected for your own test app: **Advanced → Go to … (unsafe) → Allow**). The token caches to
`youtube_token.json` for next time.

**Gotchas:**
- **Unverified project → forced Private.** Until Google verifies the project, the API can only
  set videos **private** regardless of `--privacy`. Flip to Unlisted/Public in YouTube Studio
  (reviewing privately first is the safe default anyway).
- **Quota.** An upload costs ~1,600 of the default 10,000 daily units — a few uploads/day.
- **Test-user tokens** expire after ~7 days in "Testing" mode; just re-consent.
- **Never commit `client_secret.json` or `youtube_token.json`** — both are gitignored here.

---

## 8. Troubleshooting

- **`openai-whisper is not importable`** → `python3 -m pip install -r requirements.txt`, and
  make sure you're running it with the same `python3` you installed into.
- **`ffmpeg`/`ffprobe` not found** → install ffmpeg (§3) and confirm it's on your `PATH`.
- **`no phrases SRT found next to <audio>`** in Stage 4 → re-run Stage 2 with `--phrase`
  (video timing reads the millisecond-precise `<audio>.phrases.srt`).
- **N images vs M cues warning** → Stage 2 and Stage 3 drifted out of sync; regenerate the
  images from the current `.phrases.txt` so counts match.
- **Whisper model download is slow** → it's a one-time ~1.5 GB pull; use `--model small`
  to test the pipeline faster.
- **Garbled non-English voiceover** (esp. Hebrew/RTL) → multilingual_v2 doesn't handle it; run
  `elevenlabs_tts.py --model eleven_v3`. Round-trip check: synthesize one sentence, transcribe
  it back with `transcribe.py`, confirm it matches.
- **Final video is too quiet** → normalize to YouTube's ~−14 LUFS:
  `ffmpeg -i vo.mp3 -af loudnorm=I=-14:TP=-1.5:LRA=11 -ar 44100 vo.loud.mp3`, then re-mux.
- **`unsupported_model: previous_text … not supported with eleven_v3`** → v3 ignores the
  continuity params; the script drops them automatically, so just keep `--model eleven_v3`.
- **YouTube upload 403 / "access_denied"** → add yourself as a Test user on the consent screen,
  and confirm YouTube Data API v3 is enabled on the project.
