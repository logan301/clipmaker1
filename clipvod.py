#!/usr/bin/env python3
"""clipvod: VOD link -> vertical clips. scan URL DIR | frame DIR TIME | cut DIR PICKS.json (see the clip skill)"""
import json, os, re, shutil, subprocess, sys
SK = os.environ.get("CLIP_SKILL", "/opt/clipmaker/ai-clipping-skill/skills/ai-clipping-skill/scripts")
VID, AUD, PAD = "b[height<=1080]/bv*[height<=1080]+ba/b", "Audio_Only/ba/worst", 4.0
ENV = dict(os.environ, HF_HUB_DISABLE_XET="1")
HERE = os.path.dirname(os.path.abspath(__file__))
def sh(cmd, cwd=None, env=None):
    r = subprocess.run(cmd, env=dict(ENV, **(env or {})), cwd=cwd, text=True, capture_output=True)
    return r.stdout if r.returncode == 0 else sys.exit(f"failed: {' '.join(cmd[:4])}\n{(r.stdout + r.stderr)[-2000:]}")
def secs(t):
    s = 0.0
    for part in str(t).split(":"): s = s * 60 + float(part)
    return s
def ytdlp(url, fmt, out, sec=None):  # out has no extension; returns the file written
    cmd = ["yt-dlp", "-q", "--no-warnings", "-f", fmt, "-N", "8", "-o", out + ".%(ext)s"]
    px, ca = os.environ.get("HTTPS_PROXY"), "/root/.ccr/ca-bundle.crt"
    if sec: cmd += ["--download-sections", f"*{sec[0]:.2f}-{sec[1]:.2f}"]
    if sec and px:  # ffmpeg fetches sections and ignores HTTPS_PROXY: hand it the proxy and its CA
        cmd += ["--downloader-args", f"ffmpeg_i:-http_proxy {px}" + (f" -tls_verify 1 -ca_file {ca}" if os.path.exists(ca) else "")]
    sh(cmd + [url])
    d, b = os.path.split(out)
    return os.path.join(d, next(f for f in sorted(os.listdir(d)) if f.startswith(b + ".") and not f.endswith(".part")))
def fix_numbers(path):  # Whisper writes "$35 ,000" as two words: join them so no caption shows ",000"
    t, ws = json.load(open(path)), []
    for w in t["words"]:
        if ws and re.match(r"^[,.]\d", w["w"].strip()): ws[-1].update(w=ws[-1]["w"].rstrip() + w["w"].strip(), end=w["end"])
        else: ws.append(w)
    t["words"] = ws
    json.dump(t, open(path, "w"))
def scan(url, d):
    os.makedirs(d, exist_ok=True)
    m = json.loads(sh(["yt-dlp", "-J", "--no-warnings", url]))
    json.dump({"url": url, "title": m.get("title"), "duration": m.get("duration")}, open(f"{d}/meta.json", "w"))
    audio = ytdlp(url, AUD, f"{d}/audio")
    sh(["python3", chunked_transcriber(), audio, "--engine", "local", "--model", "base.en", "--out", f"{d}/work"])
    with open(f"{d}/work/screams.txt", "w") as f:  # where he is really screaming, for the rage effect
        f.write(sh(["python3", f"{HERE}/ragefx.py", "screams", audio, "--transcript", f"{d}/work/transcript.json"]))
    print(f"{m.get('title')} -> {d}/work/transcript.txt, peaks.txt, screams.txt")
def frame(d, t):
    s = secs(t)
    raw = ytdlp(json.load(open(f"{d}/meta.json"))["url"], VID, f"{d}/still-{s:.0f}", (s, s + 2))
    sh(["ffmpeg", "-v", "error", "-y", "-i", raw, "-frames:v", "1", f"{d}/frame-{s:.0f}.jpg"])
    os.remove(raw)
    print(f"{d}/frame-{s:.0f}.jpg")
def chunked_transcriber():  # whisper on a whole 6 h stream needs ~14 GB and gets killed: feed it 30 min at a time
    path, src = f"{SK}/transcribe_chunked.py", open(f"{SK}/transcribe.py").read()
    a = src.find("    segments, info = model.transcribe(audio,")
    b = src.find("    return words, f\"faster-whisper", a)
    if a < 0 or b < 0:
        sys.exit("transcribe.py changed: its local transcribe loop was not found")
    loop = """    words, step = [], 1800 * 16000
    for off in range(0, len(audio), step):
        segments, info = model.transcribe(audio[off:off + step], word_timestamps=True, vad_filter=True)
        for seg in segments:
            for w in seg.words or []:
                words.append({"w": w.word.strip(), "start": round(w.start + off / 16000, 3),
                              "end": round(w.end + off / 16000, 3)})
        print(f"  {min(1, (off + step) / len(audio)):.0%}", flush=True)
"""
    open(path, "w").write(src[:a] + loop + src[b:])
    return path
def maker():  # with "tighten": false keep the whole clip minus "cut" ranges; stock keeps only from first to last word
    path, old = f"{SK}/make_clips_cv.py", "    if not any(not r for _, r in kept):\n        return [(a, b)]"
    src = open(f"{SK}/make_clips.py").read()
    if src.count(old) != 1:
        sys.exit("make_clips.py changed: its keep_spans start was not found")
    open(path, "w").write(src.replace(old, old.replace("if not any", "if not tighten or not any")))
    return path
def rage_maker():
    path, norm = f"{SK}/make_clips_rage.py", "loudnorm=I=-14:TP=-1:LRA=11"
    src = open(maker()).read()
    if src.count(norm) != 1:
        sys.exit("make_clips.py changed: its loudnorm step was not found")
    open(path, "w").write(src.replace(norm, f'" + os.environ.get("CLIP_AUDIO", "{norm}") + "'))
    return path
def rage_gain(path, a, b):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-ss", f"{a:.2f}", "-to", f"{b:.2f}", "-i", path, "-vn",
                        "-af", "highpass=f=80,loudnorm=print_format=json", "-f", "null", "-"], capture_output=True, text=True)
    level = float(json.loads(r.stderr[r.stderr.rindex("{"):r.stderr.rindex("}") + 1])["input_i"])
    return f"volume={min(20.0, -13.0 - level):.1f}dB,alimiter=limit=0.89:level=0"
def cut(d, picks):
    url, fin, covers, notes = json.load(open(f"{d}/meta.json"))["url"], f"{d}/final", [], []
    os.makedirs(fin, exist_ok=True)
    for p in json.load(open(picks)):
        i, s, e = str(p["id"]).zfill(2), secs(p["start"]), secs(p["end"])
        w, a = f"{d}/clip-{i}", max(0.0, s - PAD)
        os.makedirs(w, exist_ok=True)
        if e - s > 55: print(f"clip {i}: {e - s:.0f} s; over about 55 s the render can run out of memory")
        raw = ytdlp(url, VID, f"{w}/raw", (a, e + PAD))  # 30 fps: half the memory when rendering
        sh(["ffmpeg", "-v", "error", "-y", "-i", raw, "-vf", "fps=30", "-c:v", "libx264", "-crf", "16", "-preset", "veryfast",
            "-c:a", "aac", "-b:a", "192k", f"{w}/src.mp4"])
        sh(["python3", f"{SK}/transcribe.py", f"{w}/src.mp4", "--engine", "local", "--model", "small.en", "--out", f"{w}/work"])
        fix_numbers(f"{w}/work/transcript.json")
        video = "src.mp4"
        if p.get("rage"):  # laser-eye rage over these VOD spans: [[from, to], ...]
            spans = ",".join(f"{max(0, secs(x) - a):.2f}-{secs(y) - a:.2f}" for x, y in p["rage"])
            fx = ["python3", f"{HERE}/ragefx.py", "apply", f"{w}/src.mp4", f"{w}/src-fx.mp4", "--spans", spans]
            if p.get("reframe") == "stack" and "facecam" in p:
                fx += ["--box", ",".join(str(int(p["facecam"][k])) for k in "xywh")]
            print(sh(fx).strip())
            video = "src-fx.mp4"
        c = {"id": i, "account": "TikTok", "start": s - a, "end": e - a, "hook": p["hook"], "reframe": p.get("reframe", "face"),
             "tighten": not p.get("rage"), "fillers": True, "snap": True, "punch": True}  # tighten would cut wordless screams
        c.update({k: p[k] for k in ("facecam", "game", "zoom", "focus_x", "tighten", "punch", "snap") if k in p})
        if p.get("cut"):  # dead stretches to drop, as VOD times [[from, to], ...]
            c["cut"] = [[secs(x) - a, secs(y) - a] for x, y in p["cut"]]
        json.dump({"video": video, "style": {"accent": "#FFD43B", "uppercase": True, "hook": True, **p.get("style", {})}, "clips": [c]},
                  open(f"{w}/clips.json", "w"))
        mk, env = maker(), None
        if p.get("rage"):  # one fixed gain instead of loudnorm, which would turn the rage back down to talking level
            mk, env = rage_maker(), {"CLIP_AUDIO": rage_gain(f"{w}/{video}", s - a, e - a)}
        out = sh(["python3", mk, "clips.json", "--transcript", "work/transcript.json", "--out", "out"], cwd=w, env=env)
        shutil.copy(f"{w}/out/clip-{i}.mp4", f"{fin}/clip-{i}.mp4")
        covers.append(f"{w}/out/clip-{i}-cover.jpg")
        notes.append(f"clip-{i}.mp4 [{p['start']}-{p['end']}] {p['hook']}\n  {p.get('caption', '')}\n")
        print("\n".join(l for l in out.splitlines() if l.strip().startswith(("clip ", "warning"))))
    n = len(covers)
    graph = "".join(f"[{k}]scale=360:-2[s{k}];" for k in range(n)) + "".join(f"[s{k}]" for k in range(n))
    sh(["ffmpeg", "-v", "error", "-y"] + sum((["-i", f] for f in covers), [])
       + ["-filter_complex", graph + (f"hstack=inputs={n}" if n > 1 else "null"), f"{fin}/contact.jpg"])
    open(f"{fin}/captions.txt", "w").write("\n".join(notes))
    print(f"{n} clip(s) -> {fin}/ (contact.jpg, captions.txt)")
if __name__ == "__main__":
    fn = {"scan": scan, "frame": frame, "cut": cut}.get(sys.argv[1] if len(sys.argv) == 4 else "")
    fn(sys.argv[2], sys.argv[3]) if fn else sys.exit(__doc__)
