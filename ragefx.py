#!/usr/bin/env python3
"""ragefx: laser-eye rage on a stream video, only while he is really screaming.
  ragefx.py screams AUDIO [--transcript T.json] [--top 40]   list the screaming in a whole VOD (VOD seconds)
  ragefx.py apply IN.mp4 OUT.mp4 --spans 3.2-7.9,12-14.5 [--box x,y,w,h]
During each span (seconds of IN) the webcam turns pink-red, the eyes glow, tapered laser beams come out of the eyes
toward the camera, a light streak crosses the eyes, and the webcam punches in harder on the loudest words. His voice
drops in pitch, gets bass-heavy, distorted and louder, and comes back to normal when the span ends.
--box: the webcam in pixels of IN (a stream with a facecam); without it the whole frame is the webcam.
Everything is drawn and processed here: no borrowed images or sounds."""
import argparse, json, math, os, subprocess, sys, tempfile
import numpy as np
import cv2

FACE = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
EYES = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_eye_tree_eyeglasses.xml")


def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, **kw)
    if r.returncode:
        sys.exit(f"failed: {' '.join(map(str, cmd[:6]))}\n{r.stderr.decode(errors='replace')[-1500:]}")
    return r.stdout


def pcm(path, sr, ch=1, af=None):
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", str(ch), "-ar", str(sr)]
    x = np.frombuffer(run(cmd + (["-af", af] if af else []) + ["-f", "f32le", "-"]), np.float32)
    return x.reshape(-1, ch) if ch > 1 else x


def hms(v):
    return f"{int(v // 3600)}:{int(v % 3600 // 60):02d}:{v % 60:04.1f}"


# ---------- finding the screaming ----------
SR, HOP, WIN = 16000, 800, 1280  # 50 ms steps


def f0(frames):
    """Pitch in Hz of each frame (0 when it isn't a clear voice)."""
    w = frames * np.hanning(WIN)
    spec = np.abs(np.fft.rfft(w, 2 * WIN, axis=1)) ** 2
    ac = np.fft.irfft(spec, axis=1)[:, :WIN]
    ac /= ac[:, :1] + 1e-9
    lo, hi = SR // 900, SR // 70
    k = lo + np.argmax(ac[:, lo:hi], axis=1)
    return np.where(ac[np.arange(len(k)), k] > 0.45, SR / k, 0.0)


def frames_db_pitch(x, loud_pct=97):
    n = (len(x) - WIN) // HOP
    db, pitch = np.empty(n), np.zeros(n)
    for i in range(0, n, 20000):
        idx = (np.arange(i, min(n, i + 20000))[:, None] * HOP + np.arange(WIN)[None, :])
        db[i:i + len(idx)] = 20 * np.log10(np.sqrt(np.mean(x[idx] ** 2, axis=1)) + 1e-9)
    talk = (db > np.percentile(db, 40)) & (db < np.percentile(db, 85))
    sample = np.where(talk)[0][::7]
    base = np.median([v for v in f0(x[sample[:, None] * HOP + np.arange(WIN)]) if v > 0])
    cut = np.percentile(db, loud_pct)
    cand = np.where(db >= cut)[0]
    for i in range(0, len(cand), 5000):
        c = cand[i:i + 5000]
        pitch[c] = f0(x[c[:, None] * HOP + np.arange(WIN)])
    return db, pitch, base, cut


def screams(audio, transcript=None, top=40):
    """Sections where he is loud AND his voice is way above its usual pitch: that is screaming, not just talking loud.
    Stream audio is squashed by a compressor, so loudness alone can't tell a scream from talking."""
    x = pcm(audio, SR)
    db, pitch, base, cut = frames_db_pitch(x)
    hit = (db >= cut) & (pitch >= max(1.5 * base, 230)) & (pitch <= 720)  # above 720 Hz it's game beeps, not a voice
    secs = []
    for i in np.where(hit)[0]:
        v = i * HOP / SR
        if secs and v - secs[-1][1] <= 1.5:
            secs[-1][1], secs[-1][2] = v, secs[-1][2] + 1
        else:
            secs.append([v, v, 1])
    sents = json.load(open(transcript))["sentences"] if transcript else []
    out = [f"# usual pitch {base:.0f} Hz, loud = top 3% ({cut:.1f} dB). Biggest screams first. Check the words: "
           "music, a video he is watching, or a commentator also scream."]
    for a, b, c in sorted((s for s in secs if s[2] >= 3), key=lambda s: -s[2])[:top]:
        i0, i1 = int(a * SR / HOP), int(b * SR / HOP) + 1
        said = " / ".join(s["text"].strip() for s in sents if s["end"] >= a - 3 and s["start"] <= b + 3)
        out.append(f"{hms(a)} - {hms(b + 0.1)}  scream {c * HOP / SR:4.1f} s  pitch {pitch[i0:i1].max():3.0f} Hz  "
                   f"peak {db[i0:i1].max():5.1f} dB  | {said[:300]}")
    return "\n".join(out)


# ---------- the picture ----------
def probe(path):
    s = json.loads(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height,r_frame_rate:format=duration", "-of", "json", path]))
    n, d = s["streams"][0]["r_frame_rate"].split("/")
    return s["streams"][0]["width"], s["streams"][0]["height"], float(n) / float(d), float(s["format"]["duration"])


def find_eyes(img):
    """(left eye, right eye, face width) in img pixels, or None when no face shows."""
    h, w = img.shape[:2]
    s = min(1.0, 480.0 / max(w, h))
    gray = cv2.cvtColor(cv2.resize(img, None, fx=s, fy=s), cv2.COLOR_RGB2GRAY)
    faces = FACE.detectMultiScale(gray, 1.1, 5, minSize=(30, 30))
    if len(faces) == 0:
        return None
    x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
    found = EYES.detectMultiScale(gray[y:y + int(fh * 0.6), x:x + fw], 1.1, 4, minSize=(fw // 8, fw // 8))
    if len(found) >= 2:
        pts = sorted((x + ex + ew / 2, y + ey + eh / 2) for ex, ey, ew, eh in sorted(found, key=lambda e: -e[2])[:2])
        if abs(pts[0][1] - pts[1][1]) < fh * 0.2 and fw * 0.25 < pts[1][0] - pts[0][0] < fw * 0.6:
            return (pts[0][0] / s, pts[0][1] / s), (pts[1][0] / s, pts[1][1] / s), fw / s
    return ((x + 0.32 * fw) / s, (y + 0.40 * fh) / s), ((x + 0.68 * fw) / s, (y + 0.40 * fh) / s), fw / s


def soft(img, sigma):
    """Gaussian blur; big blurs are done at a quarter size so they stay fast."""
    if sigma < 6:
        return cv2.GaussianBlur(img, (0, 0), sigma)
    h, w = img.shape[:2]
    small = cv2.resize(img, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA)
    return cv2.resize(cv2.GaussianBlur(small, (0, 0), sigma / 4), (w, h), interpolation=cv2.INTER_LINEAR)


def taper(ex, ey, ang, length, w0, w1, jag, rng):
    """A beam as a polygon: thin at the eye, wide at the far end (it is coming at the camera), a little jagged."""
    dx, dy = math.cos(ang), math.sin(ang)
    nx, ny = -dy, dx
    left, right = [], []
    for k in range(13):
        s = k / 12
        off = rng.uniform(-1, 1) * jag * s if 0 < k < 12 else 0
        cx, cy = ex + dx * length * s + nx * off, ey + dy * length * s + ny * off
        hw = (w0 + (w1 - w0) * s ** 1.2) / 2
        left.append((cx + nx * hw, cy + ny * hw))
        right.append((cx - nx * hw, cy - ny * hw))
    return np.array(left + right[::-1], np.int32)


def flare(light, cx, cy, r, color, power):
    h, w = light.shape[:2]
    x0, x1, y0, y1 = int(max(0, cx - r)), int(min(w, cx + r)), int(max(0, cy - r)), int(min(h, cy + r))
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1]
    a = np.clip(1 - np.hypot(xx - cx, yy - cy) / r, 0, 1) ** power
    light[y0:y1, x0:x1] += a[..., None] * np.array(color, np.float32)


def rage_frame(reg, g, lvl, eyes, center, rng, angles, vis=1.0):
    """One webcam frame. g: 0..1 rage on/off (fades in and out), lvl: 0..1 how loud he is right now,
    vis: 0..1 whether his face is in the shot (no eyes, no lasers when he stands up or leaves)."""
    h, w = reg.shape[:2]
    (lx, ly), (rx, ry), fw = eyes
    z = 1 + g * (0.06 + 0.10 * lvl)
    sx, sy = (rng.uniform(-1, 1) * w * 0.014 * lvl * g for _ in range(2))
    m = np.float32([[z, 0, (1 - z) * center[0] + sx], [0, z, (1 - z) * center[1] + sy]])
    f = cv2.warpAffine(reg, m, (w, h), borderMode=cv2.BORDER_REFLECT).astype(np.float32)
    (lx, ly), (rx, ry), fw = (z * lx + m[0, 2], z * ly + m[1, 2]), (z * rx + m[0, 2], z * ry + m[1, 2]), fw * z
    # pink-red wash, lifted like the light is blowing out the camera
    red = np.empty_like(f)
    red[..., 0] = f[..., 0] * 0.78 + 80 + 25 * lvl
    red[..., 1] = f[..., 1] * 0.42 + 6
    red[..., 2] = f[..., 2] * 0.50 + 30
    k = g * (0.55 + 0.25 * lvl)
    f = f * (1 - k) + red * k
    light = np.zeros_like(f)
    light += soft(np.maximum(f - 150, 0), w * 0.025) * (0.9 * g)  # bloom
    yy, xx = np.mgrid[0:h, 0:w]
    edge = (np.hypot((xx - w / 2) / (w / 2), (yy - h / 2) / (h / 2)) / 1.414) ** 2
    light += edge[..., None] * np.array([110, 0, 20], np.float32) * g
    ey_, ex_ = (ly + ry) / 2, (lx + rx) / 2
    # light streak through the eyes, across the whole webcam
    px = np.exp(-np.abs(np.arange(w) - ex_) / (w * 0.5))
    py = np.exp(-((np.arange(h) - ey_) / (fw * 0.06)) ** 2)
    py2 = np.exp(-((np.arange(h) - ey_) / (fw * 0.018)) ** 2)
    light += np.outer(py, px)[..., None] * np.array([255, 60, 100], np.float32) * (0.75 * g * vis)
    light += np.outer(py2, px)[..., None] * np.array([255, 220, 235], np.float32) * (0.55 * g * vis)
    if angles is not None and g > 0.3 and vis > 0:
        glow, core = np.zeros_like(f), np.zeros_like(f)
        far = math.hypot(w, h) * 1.1
        for (ex, ey), ang in (((lx, ly), angles[0]), ((rx, ry), angles[1])):
            cv2.fillPoly(glow, [taper(ex, ey, ang, far, fw * 0.12, fw * 1.40, fw * 0.10, rng)], (255, 40, 85), cv2.LINE_AA)
            cv2.fillPoly(core, [taper(ex, ey, ang, far, fw * 0.025, fw * 0.28, fw * 0.06, rng)], (255, 225, 238), cv2.LINE_AA)
            for _ in range(int(10 + 25 * lvl)):  # sparks flying off the beam
                s = rng.uniform(0.15, 0.9)
                d = rng.normal(0, fw * (0.1 + 0.5 * s))
                cx = ex + math.cos(ang) * far * s * 0.6 - math.sin(ang) * d
                cy = ey + math.sin(ang) * far * s * 0.6 + math.cos(ang) * d
                cv2.circle(core, (int(cx), int(cy)), max(1, int(fw * 0.008 * (1 + 2 * s))), (255, 200, 220), -1, cv2.LINE_AA)
        bright = g * (0.8 + 0.2 * lvl) * vis
        light += (soft(glow, fw * 0.14) * 1.1 + soft(core, max(1.0, fw * 0.02)) * 0.95) * bright
    for ex, ey in ((lx, ly), (rx, ry)):
        flare(light, ex, ey, fw * (0.20 + 0.22 * lvl), (255 * vis, 80 * vis, 140 * vis), 2.0)
        flare(light, ex, ey, fw * (0.07 + 0.04 * lvl), (255 * vis, 255 * vis, 255 * vis), 1.2)
    return np.clip(f + light * g, 0, 255).astype(np.uint8)


def gate(t, spans, fade_in=0.12, fade_out=0.35):
    g = 0.0
    for a, b in spans:
        if a - fade_in <= t <= b + fade_out:
            g = max(g, min(1.0, (t - a + fade_in) / fade_in, 1 - (t - b) / fade_out if t > b else 1.0))
    return max(0.0, g)


def loudness(path, fps, n, spans):
    """0..1 per video frame: how loud he is, compared with the loudest part of the rage. Jumps up, falls slowly."""
    x = pcm(path, SR)
    hop = SR / fps
    db = np.array([20 * np.log10(np.sqrt(np.mean(x[int(i * hop):int(i * hop + hop)] ** 2)) + 1e-9)
                   if int(i * hop) < len(x) else -90.0 for i in range(n)])
    inside = [db[i] for i in range(n) if any(a <= i / fps <= b for a, b in spans)]
    top = np.percentile(inside, 95) if inside else db.max()
    raw = np.clip((db - (top - 12)) / 12, 0, 1)
    out, fall = np.zeros(n), math.exp(-1 / (fps * 0.3))
    for i in range(n):
        out[i] = max(raw[i], out[i - 1] * fall if i else 0)
    return out


# ---------- the voice ----------
def deep_voice(inp, spans, shift=0.55):
    """Normal audio outside the spans; inside them his voice is pitched down (0.55 = about 10 semitones),
    bass-boosted, distorted and louder."""
    sr = 48000
    dry = pcm(inp, sr, 2)
    chain = (f"rubberband=pitch={shift:.3f}:transients=mixed,bass=g=11:f=100:w=0.7,equalizer=f=2600:t=q:w=1:g=3,"
             "volume=3.2,asoftclip=type=tanh,lowpass=f=7500,volume=0.7")
    wet = pcm(inp, sr, 2, chain)
    n = min(len(dry), len(wet))
    dry, wet = dry[:n], wet[:n]
    # line the processed track up with the original (the pitch shifter can add a small delay)
    env = lambda v: np.abs(v[:, 0]).reshape(-1)[: n - n % 48].reshape(-1, 48).max(1)
    a0 = int(spans[0][0] * 1000)
    e1, e2 = env(dry)[a0:a0 + 4000], env(wet)[a0:a0 + 4000]
    lag = 0
    if len(e1) > 500 and len(e1) == len(e2):
        c = [np.dot(e1[200:-200], e2[200 + d:len(e2) - 200 + d]) for d in range(-150, 151)]
        lag = int(np.argmax(c)) - 150
    if lag > 0:
        wet = np.vstack([wet[lag * 48:], np.zeros((lag * 48, 2), np.float32)])
    elif lag < 0:
        wet = np.vstack([np.zeros((-lag * 48, 2), np.float32), wet[:n + lag * 48]])
    t = np.arange(n) / sr
    m = np.zeros(n, np.float32)
    for a, b in spans:
        m = np.maximum(m, np.clip(np.minimum((t - (a - 0.06)) / 0.06, ((b + 0.25) - t) / 0.2), 0, 1))
    out = dry * (1 - m[:, None]) + wet * m[:, None]
    return np.clip(out, -0.84, 0.84), sr, lag


def apply(inp, out, spans, box=None, shift=0.55):
    w, h, fps, total = probe(inp)
    bx, by, bw, bh = box or (0, 0, w, h)
    bx, by = max(0, bx), max(0, by)
    bw, bh = min(bw, w - bx), min(bh, h - by)
    n = int(total * fps) + 2
    lvl = loudness(inp, fps, n, spans)
    tmp = tempfile.mkdtemp(prefix="ragefx-")
    dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", inp, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", f"{fps}",
                            "-i", "-", "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                            f"{tmp}/video.mp4"], stdin=subprocess.PIPE)
    size, k, eyes, center, rng = w * h * 3, 0, None, None, np.random.default_rng(7)
    angles, base, last, miss = None, None, -1, 999
    while True:
        buf = dec.stdout.read(size)
        if len(buf) < size:
            break
        t = k / fps
        L = lvl[min(k, n - 1)]
        k += 1
        g = gate(t, spans)
        if g > 0:
            frame = np.frombuffer(buf, np.uint8).reshape(h, w, 3).copy()
            reg = frame[by:by + bh, bx:bx + bw]
            got = find_eyes(reg)
            miss = 0 if got else miss + 1
            if got:  # follow the face smoothly; keep the last spot when a frame misses it
                eyes = got if eyes is None else tuple(
                    tuple(0.5 * a + 0.5 * b for a, b in zip(p, q)) if isinstance(p, tuple) else 0.5 * p + 0.5 * q
                    for p, q in zip(eyes, got))
            if eyes is None:
                eyes = ((bw * 0.42, bh * 0.4), (bw * 0.58, bh * 0.4), bw * 0.25)
            if center is None:
                center = ((eyes[0][0] + eyes[1][0]) / 2, (eyes[0][1] + eyes[1][1]) / 2)
                base = (math.pi / 2 + rng.uniform(0.25, 0.6), math.pi / 2 - rng.uniform(0.25, 0.6))
            group = int(t * fps) // 3  # the beams flicker around a set direction: down and out toward the viewer
            if group != last:
                last = group
                angles = None if (L < 0.3 and rng.random() < 0.08) else (
                    base[0] + rng.uniform(-0.12, 0.12), base[1] + rng.uniform(-0.12, 0.12))
            vis = float(np.clip(1 - (miss / fps - 0.3) / 0.25, 0, 1))  # face gone for a moment: fade the eyes out
            frame[by:by + bh, bx:bx + bw] = rage_frame(reg, g, L, eyes, center, rng, angles, vis)
            buf = frame.tobytes()
        else:
            eyes = center = None
            miss = 999
        enc.stdin.write(buf)
    enc.stdin.close()
    dec.wait()
    if enc.wait():
        sys.exit("ragefx: encoding failed")
    audio, sr, lag = deep_voice(inp, spans, shift)
    run(["ffmpeg", "-v", "error", "-y", "-i", f"{tmp}/video.mp4", "-f", "f32le", "-ar", str(sr), "-ac", "2", "-i", "-",
         "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out],
        input=audio.astype(np.float32).tobytes())
    for f in os.listdir(tmp):
        os.remove(os.path.join(tmp, f))
    os.rmdir(tmp)
    return lag


def parse_spans(text):
    out = []
    for part in text.split(","):
        a, b = part.split("-")
        out.append((float(a), float(b)))
    return sorted(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Laser-eye rage, only while he is screaming.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s1 = sub.add_parser("screams", help="list the screaming in a whole VOD")
    s1.add_argument("audio")
    s1.add_argument("--transcript")
    s1.add_argument("--top", type=int, default=40)
    s2 = sub.add_parser("apply", help="put the effect on a video over the given spans")
    s2.add_argument("inp")
    s2.add_argument("out")
    s2.add_argument("--spans", required=True, help="start-end seconds of IN, comma separated, e.g. 3.2-7.9,12-14.5")
    s2.add_argument("--box", help="the webcam as x,y,w,h in pixels of IN")
    s2.add_argument("--pitch", type=float, default=0.55, help="voice pitch during rage (0.55 = about 10 semitones down)")
    a = ap.parse_args()
    if a.cmd == "screams":
        print(screams(a.audio, a.transcript, a.top))
    else:
        spans = parse_spans(a.spans)
        lag = apply(a.inp, a.out, spans, tuple(int(v) for v in a.box.split(",")) if a.box else None, a.pitch)
        print(f"rage over {', '.join(f'{x:.1f}-{y:.1f}' for x, y in spans)} s; voice x{a.pitch:.2f} (lag {lag} ms) -> {a.out}")
