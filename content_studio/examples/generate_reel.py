"""End-to-end example: generate a bilingual Instagram Reel.

Run:
    python content_studio/examples/generate_reel.py

Set TOGETHER_API_KEY (and optionally ELEVENLABS_API_KEY / DID_API_KEY) first
for real media; otherwise it runs in offline/placeholder mode and still writes
a full run folder you can inspect.
"""

from __future__ import annotations

from content_studio.agent.studio_agent import (
    ContentStudioAgent,
    PipelineHooks,
    VideoRequest,
)


def main() -> None:
    agent = ContentStudioAgent()

    # --- Arabic Reel -----------------------------------------------------
    req_ar = VideoRequest(
        brief="ثلاث نصائح لتصوير محتوى احترافي بالجوال",
        language="ar",
        platform="instagram_reel",
        duration=18,
        tone="ودود وملهم",
        # voice_recording="my_voice.wav",   # ← clone your voice
        # use_avatar=True, avatar_description="a friendly Arabic content creator",
    )

    def on_stage(name, detail):
        print(f"  ▶ {name}: {detail}")

    print("Generating Arabic Reel…")
    result = agent.generate_video(req_ar, hooks=PipelineHooks(on_stage=on_stage))
    print("\nArabic video:", result.video_path)
    print("Run folder:  ", result.run_dir)
    if result.warnings:
        print("Warnings:")
        for w in result.warnings:
            print("  -", w)

    # --- English Reel ----------------------------------------------------
    req_en = VideoRequest(
        brief="3 tips for shooting professional content on your phone",
        language="en",
        platform="instagram_reel",
        duration=18,
    )
    print("\nGenerating English Reel…")
    result_en = agent.generate_video(req_en)
    print("English video:", result_en.video_path)


if __name__ == "__main__":
    main()
