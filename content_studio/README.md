# Content Studio 🎬

**An AI agent that turns a text brief into a professional, ready-to-post social
video** — for Instagram Reels, Stories, TikTok, YouTube Shorts and more.

It writes the script, generates the visuals from text, narrates them **in your
own cloned voice**, can add a **talking avatar with lip-sync**, and composes
everything into a polished vertical video. **Arabic and English are first-class**
(correct RTL captions, bilingual scripts). The primary model provider is
**[Together.ai](https://together.ai)** (LLM + FLUX image generation).

```
brief  →  script (LLM)  →  scene images (FLUX)  →  voiceover (your voice)
       →  talking avatar (lip-sync)  →  composed video (Reel / Story / Post)
```

---

## Why it looks professional

- **Correct formats out of the box** — exact resolutions, fps and safe-zones for
  each platform (Reels 1080×1920, Post 1080×1080, YouTube 16:9, …).
- **FLUX** cinematic frames with a tuned "commercial photography" style layer.
- **Cover-crop + Ken Burns zoom** so images fill the frame with subtle motion.
- **Legible captions** with shadow/plate, brand accent bar, and **proper Arabic
  shaping + bidi reordering**.
- **Music ducked** under narration; optional **avatar picture-in-picture**.

## Resilient by design

Every stage degrades gracefully instead of crashing. No Together key → template
script + placeholder frames. No TTS → correctly-timed silent track. No
lip-sync engine → static avatar. No ffmpeg → a storyboard JSON. This means the
pipeline **always returns an inspectable result** and the test suite runs fully
offline.

---

## Install

```bash
pip install -r content_studio/requirements.txt
# ffmpeg is needed to render the MP4 (imageio-ffmpeg bundles one for moviepy)
```

Copy `content_studio/.env.example` to `.env` and set at least:

```bash
TOGETHER_API_KEY=...            # required for script + images
ELEVENLABS_API_KEY=...          # optional: cloud voice cloning (no GPU)
DID_API_KEY=...                 # optional: cloud talking-avatar lip-sync (no GPU)
```

## Quick start (CLI)

```bash
# 0) Check config + providers
python -m content_studio.cli doctor

# 1) Script only (fast, no media)
python -m content_studio.cli script "5 tips to grow on Instagram" -l en

# 2) Enroll your voice from a 6–30s recording
python -m content_studio.cli enroll my_voice ./my_voice.wav -l ar

# 3) Full Arabic Reel in your voice, with a talking avatar
python -m content_studio.cli generate "منتجنا الجديد للعناية بالبشرة" \
    -l ar -p instagram_reel -d 20 \
    --voice-profile studio_output/voices/my_voice.json \
    --avatar --avatar-description "young Saudi female skincare presenter"
```

Output lands in a timestamped folder under `studio_output/` containing the
`final_video.mp4`, `thumbnail.png`, per-scene images/audio, and the full
`script.json` / `result.json`.

## Quick start (API)

```bash
uvicorn content_studio.api.app:app --reload --port 8080
```

| Method | Path             | Purpose                                        |
|--------|------------------|------------------------------------------------|
| GET    | `/health`        | Provider/config status                         |
| GET    | `/presets`       | Available platform formats                     |
| POST   | `/script`        | Generate a script only                         |
| POST   | `/voice/enroll`  | Upload a recording → cloned voice profile      |
| POST   | `/generate`      | Run the full pipeline                          |
| GET    | `/download`      | Download a produced file                       |

```bash
curl -X POST localhost:8080/generate -H 'Content-Type: application/json' -d '{
  "brief": "أفضل الوجهات السياحية في السعودية",
  "language": "ar", "platform": "instagram_reel", "duration": 20,
  "use_avatar": true, "avatar_description": "friendly travel presenter"
}'
```

## Python

```python
from content_studio import ContentStudioAgent, VideoRequest  # see agent module

agent = ContentStudioAgent()
result = agent.generate_video(VideoRequest(
    brief="نصائح للتصوير بالجوال",
    language="ar",
    platform="instagram_reel",
    duration=18,
    voice_recording="my_voice.wav",   # clone on the fly
    use_avatar=True,
))
print(result.video_path)
```

---

## Providers & pluggability

| Capability          | Default (cloud, no GPU) | Local / open-source option        |
|---------------------|-------------------------|-----------------------------------|
| Script / captions   | Together.ai LLM         | any Together-hosted model         |
| Text→image          | Together.ai **FLUX**    | —                                 |
| Voice cloning / TTS  | ElevenLabs              | **Coqui XTTS-v2** (`STUDIO_VOICE_PROVIDER=xtts`) |
| Hosted TTS (no clone)| Together (Cartesia)     | —                                 |
| Avatar lip-sync     | **D-ID**                | **SadTalker** / **Wav2Lip**       |

Select providers via env (`STUDIO_VOICE_PROVIDER`, `STUDIO_LIPSYNC_PROVIDER`) —
`auto` picks the best available.

## Architecture

```
content_studio/
├── config.py                 # env-driven settings (no hard-coded secrets)
├── agent/studio_agent.py     # orchestrates the whole pipeline
├── core/
│   ├── script_writer.py      # brief → structured JSON script (LLM)
│   ├── text_to_image.py      # FLUX scene rendering
│   ├── voice.py              # enroll + narrate in your voice
│   ├── avatar.py             # avatar image + lip-sync
│   ├── captions.py           # Arabic-aware caption overlays
│   ├── video_composer.py     # moviepy/ffmpeg assembly
│   ├── localization.py       # RTL shaping, language detect
│   └── models.py             # Scene / VideoScript / VideoResult
├── providers/                # Together, ElevenLabs, D-ID, XTTS, …
├── templates/presets.py      # platform formats
├── api/app.py                # FastAPI
└── cli.py                    # command line
```

## Tests

```bash
python -m pytest content_studio/tests -q     # runs fully offline, no keys needed
```
