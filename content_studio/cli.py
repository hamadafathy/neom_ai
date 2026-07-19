"""Command-line interface for Content Studio.

Examples
--------
# 1) Check configuration / provider status
python -m content_studio.cli doctor

# 2) Generate a script only (no media, fast)
python -m content_studio.cli script "5 tips for productivity" --language en

# 3) Enroll your voice from a recording
python -m content_studio.cli enroll my_voice ./my_voice.wav --language ar

# 4) Generate a full Instagram Reel in your voice, with a talking avatar
python -m content_studio.cli generate "منتجنا الجديد للعناية بالبشرة" \\
    --language ar --platform instagram_reel --duration 20 \\
    --voice-profile studio_output/voices/my_voice.json --avatar
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from content_studio import __version__
from content_studio.agent.studio_agent import ContentStudioAgent, PipelineHooks, VideoRequest
from content_studio.config import get_settings
from content_studio.templates.presets import list_presets


def _print_json(data) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def cmd_doctor(args) -> int:
    settings = get_settings()
    print(f"Content Studio v{__version__}")
    print("\nConfiguration:")
    _print_json(settings.summary())
    agent = ContentStudioAgent(settings)
    if settings.has_together:
        print("\nTogether.ai healthcheck:")
        _print_json(agent.together.healthcheck())
    else:
        print("\n⚠ TOGETHER_API_KEY not set — set it to enable script + image generation.")
    print("\nAvailable platform presets:")
    for key, p in list_presets().items():
        print(f"  - {key:<20} {p.width}x{p.height} @ {p.fps}fps (max {p.max_seconds}s)")
    return 0


def cmd_script(args) -> int:
    agent = ContentStudioAgent()
    vs = agent.script_writer.write(
        args.brief,
        language=args.language,
        platform=args.platform,
        duration=args.duration,
        tone=args.tone,
        scene_count=args.scenes,
        brand_name=args.brand,
    )
    _print_json(vs.to_dict())
    return 0


def cmd_enroll(args) -> int:
    agent = ContentStudioAgent()
    profile = agent.voice.enroll(args.name, Path(args.recording), language=args.language)
    settings = get_settings()
    settings.ensure_dirs()
    out = settings.output_dir / "voices" / f"{args.name}.json"
    agent.voice.save_profile(profile, out)
    print(f"✔ Enrolled voice '{args.name}' → {out}")
    _print_json(profile.to_dict())
    return 0


def cmd_generate(args) -> int:
    agent = ContentStudioAgent()
    voice_profile = None
    if args.voice_profile:
        voice_profile = agent.voice.load_profile(Path(args.voice_profile))

    req = VideoRequest(
        brief=args.brief,
        language=args.language,
        platform=args.platform,
        duration=args.duration,
        tone=args.tone,
        scene_count=args.scenes,
        voice_profile=voice_profile,
        voice_recording=Path(args.voice_recording) if args.voice_recording else None,
        use_avatar=args.avatar,
        avatar_image=Path(args.avatar_image) if args.avatar_image else None,
        avatar_description=args.avatar_description,
        music_path=Path(args.music) if args.music else None,
        caption_position=args.caption_position,
        seed=args.seed,
        brand_name=args.brand,
    )

    def on_stage(name, detail):
        print(f"  ▶ {name}: {detail}", file=sys.stderr)

    result = agent.generate_video(req, hooks=PipelineHooks(on_stage=on_stage))
    print("\n✔ Done.")
    _print_json(result.to_dict())
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="content_studio",
        description="AI agent for professional social-media video creation "
        "(text→image, voice cloning, talking avatars). Arabic & English.",
    )
    p.add_argument("--version", action="version", version=f"content_studio {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    d = sub.add_parser("doctor", help="Show config and check providers")
    d.set_defaults(func=cmd_doctor)

    def add_common(sp):
        sp.add_argument("--language", "-l", default="ar", help="ar or en (default: ar)")
        sp.add_argument("--platform", "-p", default="instagram_reel")
        sp.add_argument("--duration", "-d", type=int, default=20)
        sp.add_argument("--tone", default="energetic and inspiring")
        sp.add_argument("--scenes", type=int, default=None)
        sp.add_argument("--brand", default="")

    s = sub.add_parser("script", help="Generate a script only")
    s.add_argument("brief")
    add_common(s)
    s.set_defaults(func=cmd_script)

    e = sub.add_parser("enroll", help="Enroll your voice from a recording")
    e.add_argument("name")
    e.add_argument("recording", help="Path to a wav/mp3 recording of your voice")
    e.add_argument("--language", "-l", default="ar")
    e.set_defaults(func=cmd_enroll)

    g = sub.add_parser("generate", help="Generate a full video")
    g.add_argument("brief")
    add_common(g)
    g.add_argument("--voice-profile", help="Path to a saved voice profile JSON")
    g.add_argument("--voice-recording", help="Clone voice on the fly from this recording")
    g.add_argument("--avatar", action="store_true", help="Add a talking avatar with lip-sync")
    g.add_argument("--avatar-image", help="Existing portrait to animate")
    g.add_argument("--avatar-description", help="Describe an avatar to generate")
    g.add_argument("--music", help="Background music track")
    g.add_argument("--caption-position", default="lower", choices=["upper", "center", "lower"])
    g.add_argument("--seed", type=int, default=None)
    g.set_defaults(func=cmd_generate)

    return p


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
