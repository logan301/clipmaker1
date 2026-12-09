#!/usr/bin/env python3
"""hfstyle: restyle a finished clip with HyperFrames, in the style the user picked: the hook as a
black-and-red card with the key word slammed in, and a jynxzidome follow card over the last 3.3 s.
(The user rejected the rage meter, the skull pop and screen shakes: don't add them.)

  hfstyle.py CLIP OUT.mp4 --hook "His teammates were demonic tonight" --accent demonic [--emoji 😈] [--layout stack|face]
  hfstyle.py selftest

The clipper burns its hook into the clip as a white box; the card is drawn over it each time it shows."""
import argparse, glob, html, json, os, shutil, subprocess, sys, tempfile
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 1080, 1920


def probe(clip):
    s = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=r_frame_rate:format=duration", "-of", "json", clip],
                                  capture_output=True, text=True, check=True).stdout)
    a, b = s["streams"][0]["r_frame_rate"].split("/")
    return float(s["format"]["duration"]), float(a) / float(b)


def hook_box(clip):
    """The white hook box (x0, y0, x1, y1) and the [start, end) seconds it shows."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "1.0", "-i", clip, "-frames:v", "1",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    white = np.frombuffer(raw, np.uint8).reshape(H, W) > 235
    rows = np.where(white.sum(1) > 300)[0]
    if not len(rows):
        sys.exit("no white hook box at 1 s")
    y0, y1 = int(rows.min()), int(rows.max())
    cols = np.where(white[y0:y1 + 1].sum(0) > 50)[0]
    x0, x1 = int(cols.min()), int(cols.max())
    if not (150 <= y1 - y0 <= 520 and 300 <= x1 - x0 <= 1000):
        sys.exit(f"hook box looks wrong: {x0},{y0}-{x1},{y1}")
    # how white the box area is in every frame: the hook shows at the start (and mid-clip in long clips)
    _, fps = probe(clip)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", clip, "-vf", f"crop={x1 - x0}:{y1 - y0}:{x0}:{y0},scale=64:32",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    on = (np.frombuffer(raw, np.uint8).reshape(-1, 64 * 32) > 235).mean(1) > 0.5
    spans, start = [], None
    for i, v in enumerate(list(on) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            spans.append((start / fps, i / fps))
            start = None
    return (x0, y0, x1, y1), spans


def fit(text, size, width, em):  # largest size up to `size` whose text fits `width` (em = average glyph width)
    return int(min(size, width / (em * max(len(text), 1))))


def build(clip, proj, hook, accent, emoji, layout):
    dur, _ = probe(clip)
    (x0, y0, x1, y1), spans = hook_box(clip)
    words = hook.split()
    low = [w.lower().strip(".,!?") for w in words]
    k = low.index(accent.lower()) if accent and accent.lower() in low else max(range(len(words)), key=lambda i: len(words[i]))
    l1, big, l3 = " ".join(words[:k]), words[k], " ".join(words[k + 1:])
    cw = min(1000, max(x1 - x0 + 140, 760))
    ch = max(y1 - y0 + 60, 330)
    left, top = (x0 + x1) // 2 - cw // 2, (y0 + y1) // 2 - ch // 2
    avail = cw - 90
    emoji_w = 110 if emoji else 0
    bs = fit(big, 100, avail - emoji_w, 0.7)
    sm = min(fit(l1, 54, avail, 0.66), fit(l3, 54, avail, 0.66))
    follow_top = 330 if layout == "face" else 850  # face: above his head; stack: just under the webcam
    f0 = max(0.0, dur - 3.3)

    def line(t, cls):
        return f'<div class="line {cls}">{html.escape(t)}</div>' if t else ""

    cards, tweens = [], []
    for i, (s, e) in enumerate(spans):
        cards.append(f'''
    <div id="fx-hook{i}" class="clip hook" data-start="{s:.3f}" data-duration="{e - s + 0.45:.3f}" data-track-index="0">
      <div class="panel">{line(l1, "small")}
        <div class="line big"><span class="word">{html.escape(big)}</span>{f'<span class="emoji">{emoji}</span>' if emoji else ""}</div>{line(l3, "small")}
      </div>
    </div>''')
        p = f"#fx-hook{i}"
        tweens.append(f'''
      tl.fromTo("{p} .word", {{ scale: 1.18 }}, {{ scale: 1, duration: 0.32, ease: "expo.out" }}, {s:.3f});
      tl.to("{p} .panel", {{ x: 10, y: -6, duration: F, ease: "none" }}, {s + 0.32:.3f});
      tl.to("{p} .panel", {{ x: -7, y: 4, duration: F, ease: "none" }}, {s + 0.32:.3f} + F);
      tl.to("{p} .panel", {{ x: 0, y: 0, duration: F, ease: "none" }}, {s + 0.32:.3f} + 2 * F);
      tl.fromTo("{p} .panel", {{ y: 0, scale: 1 }}, {{ y: -900, scale: 0.85, duration: 0.36, ease: "power4.in", immediateRender: false }}, {e + 0.02:.3f});''')
        if emoji:
            tweens.append(f'''
      tl.fromTo("{p} .emoji", {{ scale: 0.6, rotation: -30 }}, {{ scale: 1, rotation: 0, duration: 0.4, ease: "back.out(2.5)" }}, {s:.3f});
      tl.fromTo("{p} .emoji", {{ rotation: 0 }}, {{ rotation: 14, duration: 0.12, ease: "sine.inOut", yoyo: true, repeat: 5, immediateRender: false }}, {s + 1.2:.3f});''')

    os.makedirs(f"{proj}/compositions", exist_ok=True)
    os.makedirs(f"{proj}/assets", exist_ok=True)
    shutil.copy(clip, f"{proj}/assets/clip.mp4")
    shutil.copy(f"{HERE}/hyperframes/avatar-jynxzi.jpg", f"{proj}/assets/avatar-jynxzi.jpg")
    json.dump({"id": "hfstyle", "name": "hfstyle"}, open(f"{proj}/meta.json", "w"))
    json.dump({"paths": {"blocks": "compositions", "components": "compositions/components", "assets": "assets"},
               "authoringSkill": "hyperframes"}, open(f"{proj}/hyperframes.json", "w"))
    open(f"{proj}/index.html", "w").write(f'''<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1080, height=1920" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: 1080px; height: 1920px; overflow: hidden; background: #000; }}
      #root {{ position: relative; width: 100%; height: 100%; overflow: hidden; }}
      #base {{ position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{dur:.3f}" data-width="1080" data-height="1920">
      <video id="base" class="clip" src="assets/clip.mp4" data-start="0" data-duration="{dur:.3f}" data-track-index="0" data-has-audio="true" playsinline></video>
      <div id="fx" data-composition-id="fx" data-composition-src="compositions/fx.html" data-start="0" data-duration="{dur:.3f}"
        data-track-index="1" data-track-kind="graphics" data-width="1080" data-height="1920"></div>
    </div>
    <script>
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
''')
    open(f"{proj}/compositions/fx.html", "w").write(f'''<template>
  <div id="root" data-composition-id="fx" data-width="1080" data-height="1920">
    <style>
      #root {{ position: absolute; inset: 0; font-family: Inter, sans-serif; pointer-events: none; }}
      .hook {{ position: absolute; left: {left}px; top: {top}px; width: {cw}px; height: {ch}px; }}
      .hook .panel {{
        position: absolute; inset: 0; background: #0d0d0f; border: 7px solid #ff2d3d; border-radius: 40px;
        box-shadow: 0 18px 50px rgba(0, 0, 0, 0.55);
        display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px;
      }}
      .hook .line {{ color: #fff; font-weight: 900; line-height: 1; letter-spacing: -1px; text-transform: uppercase; white-space: nowrap; }}
      .hook .small {{ font-size: {sm}px; }}
      .hook .big {{ color: #ff2d3d; font-size: {bs}px; display: flex; align-items: center; gap: 18px; }}
      .hook .emoji {{ display: inline-block; font-size: {int(bs * 0.88)}px; }}
      #fx-follow {{ position: absolute; left: 0; right: 0; top: {follow_top}px; height: 240px; display: flex; justify-content: center; }}
      #fx-follow .card {{
        display: flex; align-items: center; gap: 28px; background: #1a1a1a; border-radius: 103px;
        padding: 26px 36px 26px 26px; height: 206px; box-shadow: 0 8px 40px rgba(0, 0, 0, 0.5);
      }}
      #fx-follow img {{ width: 154px; height: 154px; border-radius: 50%; object-fit: cover; border: 3px solid #333; }}
      #fx-follow .name {{ font-size: 50px; font-weight: 700; color: #fff; }}
      #fx-follow .sub {{ font-size: 32px; color: #a0a0a0; }}
      #fx-follow .btn {{
        position: relative; width: 270px; height: 88px; border-radius: 44px; background: #fe2c55;
        display: flex; align-items: center; justify-content: center; color: #fff; font-size: 36px; font-weight: 700;
      }}
      #fx-follow .btn span {{ position: absolute; }}
      #fx-follow .following {{ opacity: 0; }}
    </style>
{"".join(cards)}

    <div id="fx-follow" class="clip" data-start="{f0:.3f}" data-duration="{dur - f0:.3f}" data-track-index="0">
      <div class="card">
        <img src="assets/avatar-jynxzi.jpg" alt="" />
        <div>
          <div class="name">jynxzidome</div>
          <div class="sub">daily Jynxzi clips</div>
        </div>
        <div class="btn"><span class="follow">Follow</span><span class="following">Following ✓</span></div>
      </div>
    </div>

    <script>
      const tl = gsap.timeline({{ paused: true }});
      const F = 1 / 30;
{"".join(tweens)}
      tl.fromTo("#fx-follow .card", {{ y: 260, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.5, ease: "power3.out" }}, {f0 + 0.1:.3f});
      tl.to("#fx-follow .btn", {{ scale: 0.92, duration: 0.15, ease: "power2.out" }}, {f0 + 1.1:.3f});
      tl.to("#fx-follow .btn", {{ scale: 1, duration: 0.4, ease: "elastic.out(1, 0.4)" }}, {f0 + 1.25:.3f});
      tl.to("#fx-follow .btn", {{ backgroundColor: "#2f2f2f", duration: 0.12, ease: "none" }}, {f0 + 1.25:.3f});
      tl.to("#fx-follow .follow", {{ opacity: 0, duration: 0.08, ease: "none" }}, {f0 + 1.25:.3f});
      tl.to("#fx-follow .following", {{ opacity: 1, duration: 0.08, ease: "none" }}, {f0 + 1.28:.3f});
      window.__timelines["fx"] = tl;
    </script>
  </div>
</template>
''')
    return dur, spans


def cli():
    found = sorted(glob.glob("/root/.claude/plugins/cache/hyperframes/hyperframes/*/skills/hyperframes/scripts/plugin-cli.mjs"))
    if not found:
        sys.exit("HyperFrames plugin not installed")
    return ["node", found[-1]]


def main():
    if sys.argv[1:] == ["selftest"]:  # the posted "all friendlies" clip: box and timing measured by hand
        box, spans = hook_box(f"{HERE}/clips/2952199257-01-demonic-teammates.mp4")
        assert all(abs(a - b) <= 4 for a, b in zip(box, (190, 749, 890, 1081))), box
        assert len(spans) == 1 and spans[0][0] < 0.05 and abs(spans[0][1] - 3.533) < 0.05, spans
        return print("selftest ok", box, spans)
    ap = argparse.ArgumentParser()
    ap.add_argument("clip"); ap.add_argument("out")
    ap.add_argument("--hook", required=True); ap.add_argument("--accent", default="")
    ap.add_argument("--emoji", default=""); ap.add_argument("--layout", choices=["stack", "face"], default="stack")
    a = ap.parse_args()
    proj = tempfile.mkdtemp(prefix="hfstyle-")
    dur, spans = build(a.clip, proj, a.hook, a.accent, a.emoji, a.layout)
    out = os.path.abspath(a.out)
    r = subprocess.run(cli() + ["render", "--fps", "30", "--crf", "18", "-o", out, "--quiet"], cwd=proj, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(out):
        sys.exit(f"render failed:\n{(r.stdout + r.stderr)[-2000:]}")
    got, _ = probe(out)
    if abs(got - dur) > 0.2:
        sys.exit(f"render is {got:.1f} s, clip is {dur:.1f} s")
    print(f"{out} ({got:.1f} s, hook card over {len(spans)} hook span(s))")


if __name__ == "__main__":
    main()
