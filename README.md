```
██████╗    ██████╗   ███████╗  ███████╗   █████╗   ██╗
██╔══██╗  ██╔═══██╗  ██╔════╝  ██╔════╝  ██╔══██╗  ██║
██████╔╝  ██║   ██║  █████╗    █████╗    ███████║  ██║
██╔══██╗  ██║   ██║  ██╔══╝    ██╔══╝    ██╔══██║  ██║
██║  ██║  ╚██████╔╝  ███████╗  ███████╗  ██║  ██║  ██║
╚═╝  ╚═╝   ╚═════╝   ╚══════╝  ╚══════╝  ╚═╝  ╚═╝  ╚═╝

      F A C E L E S S   ·   Y O U T U B E   ·   V I D E O   C R E A T I O N
```

<h1 align="center">Faceless YouTube Video Creation</h1>

<p align="center">
  <em>Give Claude a topic. Get back a finished, narrated, illustrated faceless video essay — in any language — ready to upload to YouTube.</em>
</p>

<p align="center">
  <img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-yellow.svg">
  <img alt="Claude Skill" src="https://img.shields.io/badge/Claude%20Code-Skill-8A2BE2">
  <img alt="Python 3.9+" src="https://img.shields.io/badge/Python-3.9%2B-blue">
  <img alt="ffmpeg" src="https://img.shields.io/badge/ffmpeg-required-green">
</p>

---

A [Claude Code](https://claude.com/claude-code) **skill** that automates the whole "documentary-narrator" video-essay format (the *Zenn* / RealLifeLore / Johnny Harris style): one everyday thing is slowly revealed to hide a profound story. You bring a topic; the skill researches real evidence, writes the script, voices it in **your own cloned voice**, illustrates every line, stitches the video, and uploads it.

You choose three things up front: the **language**, the **image/video integration**, and whether to **auto-upload to YouTube**.

## The pipeline

| Stage | What happens | You / Claude |
|------:|--------------|--------------|
| **0** | Choose **language**, **image backend**, **voice approach**, **upload target** | you decide |
| **1** | Research real named studies/dates/stats → write a teleprompter-ready voiceover **script** (in your language) | Claude |
| **1.5** | *(optional)* Clone your voice with **ElevenLabs** and narrate the script automatically | Claude |
| **2** | Transcribe the audio with local **Whisper** → timestamped transcript + SRT/VTT | Claude |
| **3** | Generate **one illustrative image per timestamp** (Higgsfield GPT Image 2, 16:9), one consistent style | Claude |
| **4** | **Stitch** images + voiceover into a finished MP4 with FFmpeg | Claude |
| **5** | *(optional)* **Upload** the finished video to your YouTube channel | Claude |

> Stages 1 & 2 cost nothing. Stage 1.5 needs an ElevenLabs paid plan, Stage 3 needs an image model, Stage 5 needs a one-time Google OAuth setup.

## Install the skill

Skills live in a `skills/` folder Claude Code reads:

```bash
git clone https://github.com/roeea2/faceless-youtube-video-creation.git
mkdir -p ~/.claude/skills
cp -R faceless-youtube-video-creation/skills/faceless-video ~/.claude/skills/
```

Restart Claude Code, then type `/faceless-video` or just say *"write me a faceless video script about why we dream."*

---

## Setup

Everything below is also documented in detail in [`skills/faceless-video/SETUP.md`](skills/faceless-video/SETUP.md). Do only the parts for the stages you'll use.

### 0. Prerequisites

```bash
# ffmpeg + ffprobe (Stages 2, 4, 5) — install with your package manager, NOT pip
brew install ffmpeg              # macOS    (Debian: sudo apt install ffmpeg)

# Python deps
python3 -m pip install -r skills/faceless-video/requirements.txt
```

`requirements.txt` pulls in Whisper (Stage 2) and the Google client libs (Stage 5). Stage 1.5 needs no packages — just the `ffmpeg` CLI.

### 1. Image backend — connect Higgsfield (Stage 3)

The skill uses the **Higgsfield MCP server** (`generate_image` / `show_generations`, model `gpt_image_2`, 16:9).

1. Sign in at <https://higgsfield.ai> and grab your MCP connection from the dashboard.
2. Add it to Claude Code:
   ```bash
   claude mcp add --transport http higgsfield <your-higgsfield-mcp-url>
   ```
   *(or add it under **Settings → Connectors → Add custom connector** in Claude Desktop / claude.ai)*. Restart Claude Code.
3. Verify the `generate_image`, `show_generations`, and `balance` tools appear in a session.
4. It's paid per image (GPT Image 2 medium ≈ 2 credits/image). A ~10-min video is ~100 images ≈ ~200 credits.

**Don't use Higgsfield?** Stage 3 is model-agnostic — OpenAI Images (`gpt-image-1`), Replicate, Fal, Stability, or hand-made images all work. Just keep the locked style block and the `NN_MM-SS.png` naming (see [`references/images.md`](skills/faceless-video/references/images.md)).

### 2. Your voice — upload a sample & clone it (Stage 1.5)

Optional but the magic part: narrate the video in **your own voice**.

1. **Get an ElevenLabs key** on a **paid plan** (Instant Voice Cloning isn't on free tier). Store it safely — never in the repo:
   ```bash
   mkdir -p ~/.config/faceless-video
   printf '%s' 'YOUR_ELEVENLABS_KEY' > ~/.config/faceless-video/elevenlabs_key
   chmod 600 ~/.config/faceless-video/elevenlabs_key
   ```
2. **Record ~30–60s of clean speech** (Voice Memos, [online-voice-recorder.com](https://online-voice-recorder.com), …). Save the `.mp3`/`.wav` into a folder. **Record in the language you'll narrate in** — the clone captures your timbre and accent.
3. **Clone + synthesize** (Claude runs this for you, or you can run it directly):
   ```bash
   python3 skills/faceless-video/scripts/elevenlabs_tts.py \
     --script        "my-script.txt" \
     --voice-samples "my-voice/" \
     --voice-name    "My narration"
   ```
   It clones once (caches the `voice_id`), then reads your script into one MP3.

> **Language tip:** English + ~29 core languages use the default `eleven_multilingual_v2`. For **Hebrew and other broad/RTL languages**, add `--model eleven_v3` — v2 mangles Hebrew, v3 renders it cleanly.

### 3. Upload to YouTube — enable the API (Stage 5)

A one-time Google setup lets the skill push the finished MP4 to your channel.

1. **Project** — at <https://console.cloud.google.com> create/select a project (use the Google account that owns your channel).
2. **Enable the API** — open <https://console.cloud.google.com/apis/library/youtube.googleapis.com> → **Enable**.
3. **OAuth consent screen** — *APIs & Services → OAuth consent screen*: user type **External**, fill app name + your email, and add your own Gmail under **Test users**. (Leaving it in "Testing" is fine.)
4. **Credential** — *APIs & Services → Credentials → Create Credentials → OAuth client ID* → type **Desktop app** → **Download JSON**.
5. Save it as **`client_secret.json`** next to your video.

Then upload:

```bash
python3 skills/faceless-video/scripts/youtube_upload.py \
  --video "final.mp4" \
  --title "My great title" \
  --description-file "description.txt" \
  --tags "tag1,tag2,tag3" \
  --privacy unlisted
```

The first run opens a browser for a one-time consent (an "unverified app" warning is expected for your own test app → **Advanced → Go to … → Allow**). The token caches to `youtube_token.json`.

> **Heads-up:** an *unverified* Google project can only upload as **Private** regardless of `--privacy`. You then flip it to Unlisted/Public in YouTube Studio — which is the safe "review first" default anyway.

### 4. Language

Just tell Claude the language at Stage 0. The script is written in it, the voice model is chosen for it (v3 for Hebrew/RTL), Whisper auto-detects it, and the title/description are written in it. For non-English videos, prefer mostly **label-free images** — many image models render non-Latin / RTL text unreliably.

---

## Using it

A typical session is just conversation:

> **You:** `/faceless-video` — make one about *why you have an appendix*, in English, use my cloned voice and Higgsfield.
> **Claude:** *researches → writes the script → (you approve) → clones your voice & narrates → transcribes → generates ~100 images → stitches the MP4 → offers a title + description → uploads to YouTube.*

You stay in control at each stage (approve the script, the image style, the pace, the privacy).

## What you get

- `*.txt` — the clean voiceover script
- `*.mp3` — the narration (your cloned voice), loudness-normalized to ~−14 LUFS
- `*.timestamped.txt`, `*.srt`, `*.vtt`, `*.phrases.*` — transcripts & captions
- `images/` — one image per beat (`NN_MM-SS.png`) + `manifest.md`
- `*.FINAL.mp4` — the finished 1080p video

## Repo layout

```
faceless-youtube-video-creation/
├── README.md
├── LICENSE                       (MIT)
└── skills/
    └── faceless-video/
        ├── SKILL.md              the skill (5-stage workflow + voice rules)
        ├── SETUP.md              full install & integration setup
        ├── requirements.txt
        ├── references/
        │   ├── anatomy.md        teardown of the format + phrase bank + template
        │   └── images.md         the locked art style + per-line prompt recipe
        └── scripts/
            ├── elevenlabs_tts.py voice clone → narration  (Stage 1.5)
            ├── transcribe.py     local Whisper → timestamps (Stage 2)
            ├── build_video.py    FFmpeg stitch             (Stage 4)
            └── youtube_upload.py YouTube Data API upload   (Stage 5)
```

## A note on secrets

This repo ships **no keys**. The scripts read credentials from environment variables or local files (`~/.config/faceless-video/elevenlabs_key`, `client_secret.json`, `youtube_token.json`) that are all gitignored. Never commit those, and rotate any key that lands in a shared transcript.

## License

[MIT](LICENSE) © RoeeAI

<p align="center"><sub>Built with Claude Code · narrated in your own voice · made by <b>RoeeAI</b></sub></p>
