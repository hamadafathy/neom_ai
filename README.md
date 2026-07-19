# neom_ai

This repository contains two independent applications:

## 1. Content Studio 🎬 — `content_studio/`

An AI agent that turns a text brief into a professional social-media video:
**text → image → your cloned voice → talking avatar with lip-sync → composed
Reel/Story/Post**. Arabic & English are first-class. Powered by **Together.ai**
(LLM + FLUX). See **[content_studio/README.md](content_studio/README.md)**.

```bash
pip install -r content_studio/requirements.txt
python -m content_studio.cli doctor
python -m content_studio.cli generate "5 tips to grow on Instagram" -l en
```

## 2. NEOM Assistant — `app/`

The original FastAPI conversational assistant for NEOM services (visa, customs,
tourism, marine, …).
