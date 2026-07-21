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

> This is a standalone project. All of its code lives in the
> [`content_studio/`](content_studio/) package — see
> **[content_studio/README.md](content_studio/README.md)** for full docs.

## Quick start

```bash
pip install -r content_studio/requirements.txt

# Check config + providers
python -m content_studio.cli doctor

# Generate a script (fast, no media)
python -m content_studio.cli script "5 tips to grow on Instagram" -l en

# Generate a full Arabic Reel in your cloned voice, with a talking avatar
python -m content_studio.cli generate "منتجنا الجديد للعناية بالبشرة" \
    -l ar -p instagram_reel -d 20 \
    --voice-profile studio_output/voices/my_voice.json --avatar
```

Set `TOGETHER_API_KEY` (required) and optionally `ELEVENLABS_API_KEY` /
`DID_API_KEY` in a `.env` file — see [`content_studio/.env.example`](content_studio/.env.example).

## Run as a service

```bash
uvicorn content_studio.api.app:app --reload --port 8080
```

## Tests

```bash
python -m pytest content_studio/tests -q     # runs fully offline, no keys needed
```
