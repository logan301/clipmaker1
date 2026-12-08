#!/bin/bash
# Installs the clip maker from this repo: tools, the pinned ai-clipping-skill, and the /clip skill.
R=$(cd "$(dirname "$0")" && pwd)
pip install -q yt-dlp faster-whisper "opencv-python-headless<5" pillow || echo "clip maker: pip install failed"
command -v ffmpeg >/dev/null || (apt-get update -qq && apt-get install -y -qq ffmpeg) || echo "clip maker: no ffmpeg"
mkdir -p /opt/clipmaker ~/.claude/skills/clip && D=/opt/clipmaker/ai-clipping-skill
[ -d $D ] || (git clone -q https://github.com/social-media-skills/ai-clipping-skill $D && git -C $D checkout -q 1ad8906ca39f1a30d650f3e9f1e38baa99195c27) || echo "clip maker: clone failed"
cp "$R/clipvod.py" "$R/ragefx.py" /opt/clipmaker/
cp "$R/SKILL.md" ~/.claude/skills/clip/SKILL.md
