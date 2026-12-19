"""Shorts engine: black background, glowing line art, word-by-word captions, AI male voice.

A video is a module in shorts/videos/<slug>.py that defines:
  CAPS       list of (start, lead, big, colour, scribble) on the module's own "design timeline" (seconds)
  LINES      one voice-over line per CAPS entry (spoken while that caption is up)
  HOOK_LINE  voice line for the 3-second hook
  TOTAL      end of the design timeline (a few seconds after the last caption start)
  draw_scene(d, t)  draw the body visuals at design time t (ImageDraw on an RGBA layer)
  hook(d, t)        draw the hook visuals at real time t in [0, HOOK)
  HOOK_HITS  list of (time, strength) inside the hook: white flash + screen shake + boom
  META       {"title", "description", "tags", "categoryId"}
optional:
  SFX_TICKS  design times for a short tick sound
  SFX_SHIMMER design times for a shimmer sound
  HOOK_ZOOM_Y  y the hook zoom centres on (default FLOOR-350)
  HOOK_3D    dict -> render the hook as a 3D Blender clip in a blue grid room (see hook3d.py for keys,
             e.g. {"projectile": "bullet", "target": "watermelon"}); hook() then only draws text on top
             (use hook_label). Set HOOK_HITS to the impact time (impact_frame / 30).

The voice is synthesised first; each caption's slot is stretched/compressed to the length of its
line, and the design timeline is warped to match, so visuals stay in sync with the voice.

Usage:
  python3 shorts/engine.py <slug> --preview 0.5 2 10      -> out/<slug>_preview_<t>.png (real time)
  python3 shorts/engine.py <slug> --sheet                  -> out/<slug>_sheet.png (16 frames)
  python3 shorts/engine.py <slug>                          -> out/<slug>.mp4 + out/<slug>.meta.json
"""
import importlib, json, math, os, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "out")
FONTS = os.path.join(ROOT, "fonts")
F600, F800, F900 = (os.path.join(FONTS, f"Montserrat-{w}.ttf") for w in (600, 800, 900))
TTS_DIR = os.environ.get("TTS_DIR", os.path.join(os.path.dirname(ROOT), "..", "tts"))
VOICE = os.environ.get("SHORTS_VOICE", "am_michael")
SPEED, SR = 1.05, 24000

WHITE = (250, 250, 250); YEL = (255, 204, 51); RED = (255, 59, 71)
ICE = (190, 228, 255); GREY = (120, 120, 128); TEAL = (61, 220, 151)
FLOOR = 1300
SAFE_BOTTOM = 1600   # keep important things above this: YouTube/TikTok UI covers the bottom

# ---------------------------------------------------------------- helpers
_f = {}
def font(p, s):
    if (p, s) not in _f: _f[(p, s)] = ImageFont.truetype(p, int(s))
    return _f[(p, s)]
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x): x = clamp(x); return 1 - (1 - x) ** 3
def back(x):
    x = clamp(x); c = 1.70158
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2
def pr(t, s, d): return clamp((t - s) / d)
def win(t, a, b, f=0.35): return clamp((t - a) / f) * clamp((b - t) / f)
def rgba(c, a): return tuple(c[:3]) + (int(255 * clamp(a)),)

def wrap(text, f, maxw):
    out, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if f.getlength(t) <= maxw or not cur: cur = t
        else: out.append(cur); cur = w
    return out + ([cur] if cur else [])

def text_c(d, xy, s, size, col, a=1.0, weight=F900):
    """centred text"""
    d.text(xy, s, font=font(weight, size), fill=rgba(col, a), anchor="mm")

# ---------------------------------------------------------------- drawing kit
def figure(d, x, fy, a, col=WHITE, pose="stand", s=1.0):
    """stick figure standing on y=fy. poses: stand, up (arms up), point (right arm out), sad, walk"""
    if a <= 0: return
    c = rgba(col, a); w = int(13 * s)
    hy = fy - 336 * s if pose != "sad" else fy - 320 * s
    hip = (x, fy - 150 * s); neck = (x, fy - 290 * s)
    d.ellipse([x - 34 * s, hy - 34 * s, x + 34 * s, hy + 34 * s], fill=c)
    d.line([neck, hip], fill=c, width=w)
    d.line([hip, (x - 40 * s, fy)], fill=c, width=w); d.line([hip, (x + 40 * s, fy)], fill=c, width=w)
    sh = (x, fy - 270 * s)
    arms = {"up": [(-70, -400), (70, -400)], "point": [(-45, -160), (110, -300)],
            "sad": [(-25, -150), (25, -150)], "walk": [(-60, -180), (60, -200)]}.get(pose, [(-50, -160), (50, -160)])
    for ax, ay in arms:
        d.line([sh, (x + ax * s, fy + ay * s)], fill=c, width=w)

def iso(cx, fy, x, y, z): return (cx + (x - z) * 0.866, fy - y + (x + z) * 0.5)

def iso_box(d, cx, fy, sx, sy, sz, a, col=ICE, hatch=9, fill=(20, 30, 40)):
    """line-art isometric box whose front-bottom corner sits at (cx, fy)"""
    if a <= 0: return
    hx, hz = sx / 2, sz / 2
    base = fy - (hx + hz) * 0.5
    P = lambda x, y, z: iso(cx, base, x - hx, y, z - hz)
    top = [P(0, sy, 0), P(sx, sy, 0), P(sx, sy, sz), P(0, sy, sz)]
    left = [P(0, 0, sz), P(sx, 0, sz), P(sx, sy, sz), P(0, sy, sz)]
    right = [P(sx, 0, 0), P(sx, 0, sz), P(sx, sy, sz), P(sx, sy, 0)]
    for poly in (top, left, right): d.polygon(poly, fill=rgba(fill, a * 0.85))
    for i in range(1, hatch):
        k = i / hatch
        d.line([P(sx * k, 0, sz), P(sx * k, sy, sz)], fill=rgba(col, a * 0.25), width=2)
        d.line([P(sx, 0, sz * k), P(sx, sy, sz * k)], fill=rgba(col, a * 0.25), width=2)
    for poly in (top, left, right): d.line(poly + [poly[0]], fill=rgba(col, a), width=5, joint="curve")
    return P

def sign(d, cx, cy, label, col=WHITE, a=1.0, size=40, fill=(12, 12, 14)):
    """rounded label box like the 'LIFE' sign in the reference style"""
    if a <= 0: return
    f = font(F900, size); tw = f.getlength(label)
    w, h = tw + 50, size * 1.8
    d.rounded_rectangle([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], radius=14, fill=rgba(fill, a),
                        outline=rgba(col, a), width=4)
    d.text((cx, cy), label, font=f, fill=rgba(col, a), anchor="mm")

def bars(d, t, start, items, base=1420, maxh=560, x0=360, dx=360, unit="%", a=1.0, sub=None):
    """animated bar chart. items: [(label, value, colour)]"""
    vmax = max(v for _, v, _ in items)
    for i, (lab, v, col) in enumerate(items):
        p = ease(pr(t, start + i * 0.5, 1.1))
        cx = x0 + i * dx; hgt = maxh * v / vmax * p
        d.rounded_rectangle([cx - 100, base - hgt, cx + 100, base], radius=14, fill=rgba(col, a))
        val = v * p
        txt = f"{val:.1f}{unit}" if isinstance(v, float) and v != int(v) else f"{int(round(val))}{unit}"
        d.text((cx, base - hgt - 55), txt, font=font(F900, 66), fill=rgba(col, a), anchor="mm")
        d.text((cx, base + 45), lab, font=font(F800, 34), fill=rgba(WHITE, a), anchor="mm")
    d.line([(x0 - 220, base), (x0 + dx * (len(items) - 1) + 220, base)], fill=rgba(WHITE, a), width=3)
    if sub: d.text((W / 2, base + 105), sub, font=font(F800, 30), fill=rgba(GREY, a), anchor="mm")

def source(d, text, a=1.0):
    d.text((W / 2, 1850), text, font=font(F600, 22), fill=rgba(GREY, a * 0.8), anchor="mm")

def arrow_down(d, t, cx, cy, a=1.0, col=YEL):
    if a <= 0: return
    bob = math.sin(t * 6) * 16; cy += bob
    d.line([(cx, cy - 60), (cx, cy + 20)], fill=rgba(col, a), width=16)
    d.polygon([(cx - 45, cy + 5), (cx + 45, cy + 5), (cx, cy + 60)], fill=rgba(col, a))

def pointer(d, t, ax, ay, a=1.0, col=RED):
    """diagonal arrow pointing down-left at (ax, ay)"""
    if a <= 0: return
    bob = math.sin(t * 14) * 12; ax += bob; ay += bob
    d.line([(ax + 110, ay - 110), (ax, ay)], fill=rgba(col, a), width=18)
    d.polygon([(ax - 20, ay + 20), (ax + 55, ay + 5), (ax + 5, ay - 55)], fill=rgba(col, a))

def shockwave(d, t, t0, cx, cy, a=1.0):
    if not (t0 <= t < t0 + 0.8): return
    k = (t - t0) / 0.8; rw = 150 + 650 * ease(k)
    d.ellipse([cx - rw, cy - rw * 0.12, cx + rw, cy + rw * 0.12], outline=rgba(WHITE, (1 - k) * a), width=6)
    rng = np.random.default_rng(5)
    for dx, dy, s in rng.uniform(-1, 1, (40, 3)):
        px = cx + dx * 600 * k; py = cy - abs(dy) * 500 * k + 700 * k * k; r = 4 + 5 * abs(s)
        d.ellipse([px - r, py - r, px + r, py + r], fill=rgba(ICE, (1 - k) * a))

def shatter(d, t, t0, cx, cy, col=ICE, n=26):
    if t < t0: return
    k = t - t0
    for sx, sy, rot, sz, sp in np.random.default_rng(11).uniform(-1, 1, (n, 5)):
        px = cx + sx * 700 * k * (1 + sp * 0.3); py = cy + sy * 500 * k + 900 * k * k
        s = 30 + 25 * abs(sz); a0 = rot * 6 + k * 8 * sp
        pts = [(px + math.cos(a0 + q * 2.1) * s, py + math.sin(a0 + q * 2.1) * s) for q in range(3)]
        d.polygon(pts, outline=rgba(col, clamp(1.2 - k)), width=3)

def hook_title(d, t, lines):
    """punchy hook text. lines: [(time, text, size, colour, y, circle?)]"""
    for t0, txt, size, col, y, circ in lines:
        if t < t0: continue
        p = pr(t, t0, 0.2); s = 1 + 0.45 * (1 - ease(p))
        f = font(F900, size * s)
        d.text((W / 2, y), txt, font=f, fill=rgba(col, ease(p)), anchor="mm")
        if circ:
            hw = font(F900, size).getlength(txt) / 2 + 40
            ps = pr(t, t0 + 0.2, 0.35)
            d.arc([W / 2 - hw, y - size * 0.75, W / 2 + hw, y + size * 0.75], -100, -100 + 360 * ease(ps),
                  fill=rgba(RED, 0.95), width=6)

def hook_label(d, t, t0, text, y=1380, col=RED, size=120, small=None):
    """big word over a 3D hook (e.g. 'OVERTHINKING'), with dark outline so it reads on bright scenes"""
    if t < t0: return
    p = pr(t, t0, 0.2); s = 1 + 0.45 * (1 - ease(p))
    f = font(F900, size * s)
    while f.getlength(text) > 1000 and size > 50:
        size -= 6; f = font(F900, size * s)
    d.text((W / 2, y), text, font=f, fill=rgba(col, ease(p)), anchor="mm",
           stroke_width=6, stroke_fill=rgba((20, 0, 0), ease(p)))
    if small:
        d.text((W / 2, y - size * 0.95), small, font=font(F800, 52), fill=rgba(WHITE, ease(p)), anchor="mm",
               stroke_width=4, stroke_fill=rgba((0, 0, 0), ease(p)))

# ---------------------------------------------------------------- captions
def draw_caption(V, d, t):
    caps = V.CAPS
    idx = max(i for i, c in enumerate(caps) if c[0] <= t)
    st, lead, big, col, circ = caps[idx]
    end = caps[idx + 1][0] if idx + 1 < len(caps) else V.TOTAL
    lt = t - st; out = clamp((end - t) / 0.12)
    x0, y = 70, 330
    if lead:
        d.text((x0, y), lead, font=font(F600, 46), fill=rgba(WHITE, ease(pr(lt, 0, 0.25)) * out))
        y += 70
    if not big: return
    size = 104
    while True:
        f = font(F900, size); lines = wrap(big, f, 940)
        if (len(lines) <= 2 and all(f.getlength(l) <= 940 for l in lines)) or size <= 64: break
        size -= 6
    lh = int(size * 1.08); bstart = 0.18 if lead else 0.0
    k = 0; boxes = []
    for li, ln in enumerate(lines):
        x = x0
        for w in ln.split(" "):
            p = pr(lt, bstart + k * 0.11, 0.22); k += 1
            if p > 0:
                s = 1 + 0.25 * (1 - ease(p)); fw = font(F900, max(10, int(size * s)))
                d.text((x - (fw.getlength(w) - f.getlength(w)) / 2, y + li * lh - (size * s - size) / 2), w,
                       font=fw, fill=rgba(col, ease(p) * out))
            boxes.append((x, y + li * lh, x + f.getlength(w), y + li * lh + size))
            x += f.getlength(w + " ")
    if circ and boxes:
        bx = boxes[-1] if len(boxes) < 3 else boxes[len(boxes) // 2]
        cx, cy = (bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2
        rx = max(60, (bx[2] - bx[0]) / 2 + 28); ry = size * 0.72
        ps = pr(lt, bstart + 0.25, 0.4)
        if ps > 0:
            fade = 1 - pr(lt, 1.6, 0.6)
            d.arc([cx - rx, cy - ry, cx + rx, cy + ry], -100, -100 + 360 * ease(ps),
                  fill=rgba(RED, 0.9 * fade * out), width=4)
            rng = np.random.default_rng(int(st * 10))
            for _ in range(7):
                ang = rng.uniform(0, 2 * math.pi); kk = 1 + 0.3 * ease(ps)
                sx, sy = cx + math.cos(ang) * rx * kk, cy + math.sin(ang) * ry * kk
                a = (1 - pr(lt, bstart + 0.3, 0.9)) * out
                d.line([sx - 7, sy, sx + 7, sy], fill=rgba(RED, a), width=3)
                d.line([sx, sy - 7, sx, sy + 7], fill=rgba(RED, a), width=3)

# ---------------------------------------------------------------- frame composition
def _bg():
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt(((xx - W / 2) / W) ** 2 + ((yy - H * 0.55) / H) ** 2)
    v = np.clip(22 - r * 40, 4, 22)
    return np.repeat(v[..., None], 3, axis=2).astype(np.uint8)
BG = _bg()
DUST = np.random.default_rng(7).uniform(0, 1, (90, 4))

def dust(d, t):
    for x, y, s, ph in DUST:
        px = (x * W + math.sin(t * 0.3 + ph * 6) * 20) % W
        py = (y * H - t * (8 + 20 * s)) % H
        a = 0.25 + 0.35 * (0.5 + 0.5 * math.sin(t * 1.5 + ph * 10)); r = 1.5 + 2 * s
        d.ellipse([px - r, py - r, px + r, py + r], fill=rgba(WHITE, a))

def compose(fg, base=None):
    small = fg.resize((W // 4, H // 4), Image.BILINEAR).filter(ImageFilter.GaussianBlur(5))
    g = np.asarray(small.resize((W, H), Image.BILINEAR)).astype(np.float32)
    add = g[..., :3] * (g[..., 3:4] / 255.0) * 0.9
    bg = BG.astype(np.float32) if base is None else np.asarray(base).astype(np.float32)
    arr = np.clip(bg + add, 0, 255).astype(np.uint8)
    out = Image.fromarray(arr).convert("RGBA"); out.alpha_composite(fg)
    return out.convert("RGB")

def punch(img, zoom, dx, dy, center_y=H / 2):
    if zoom <= 1.001 and abs(dx) < 0.5 and abs(dy) < 0.5: return img
    cw, ch = W / zoom, H / zoom
    cx, cy = W / 2 + dx, center_y + (H / 2 - center_y) / zoom + dy
    return img.transform((W, H), Image.EXTENT, (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2), Image.BILINEAR)

# ---------------------------------------------------------------- the video
class Video:
    def __init__(self, slug):
        sys.path.insert(0, os.path.join(ROOT, "videos"))
        self.slug = slug
        self.V = importlib.import_module(slug)
        V = self.V
        assert len(V.LINES) == len(V.CAPS), "one voice line per caption"
        self.clips = self._synth([V.HOOK_LINE] + list(V.LINES))
        self.durs = [len(c) / SR for c in self.clips]
        self.HOOK = max(3.0, self.durs[0] + 0.35)
        self.hook_frames = self._hook3d() if getattr(V, "HOOK_3D", None) else None
        self.O = [c[0] for c in V.CAPS] + [V.TOTAL]
        self.N = [0.0]
        for i in range(len(V.CAPS)):
            self.N.append(self.N[-1] + self.durs[i + 1] + (2.2 if i == len(V.CAPS) - 1 else 0.3))
        self.TOTAL = self.HOOK + self.N[-1]
        self.punches = [self.HOOK + self.N[i] + 0.2 for i, c in enumerate(V.CAPS) if c[4]]

    def _synth(self, texts):
        os.makedirs(OUT, exist_ok=True)
        cache = os.path.join(OUT, f"_{self.slug}_voice.npz")
        if os.path.exists(cache):
            z = np.load(cache, allow_pickle=True)
            if list(z["texts"]) == texts and str(z["voice"]) == VOICE: return list(z["clips"])
        from kokoro_onnx import Kokoro
        k = Kokoro(os.path.join(TTS_DIR, "kokoro-v1.0.onnx"), os.path.join(TTS_DIR, "voices-v1.0.bin"))
        clips = []
        for tx in texts:
            a, sr = k.create(tx, voice=VOICE, speed=SPEED, lang="en-us")
            idx = np.where(np.abs(a) > 0.01)[0]
            clips.append(a[max(0, idx[0] - 600): idx[-1] + 1200].astype(np.float32))
        np.savez(cache, texts=np.array(texts, dtype=object), voice=VOICE, clips=np.array(clips, dtype=object))
        return clips

    def _hook3d(self):
        """render (or reuse) the Blender hook clip; returns sorted frame paths"""
        import glob, hashlib
        spec = dict(self.V.HOOK_3D)
        spec.setdefault("frames", int(math.ceil(self.HOOK * 30)) + 3)
        if spec.get("script") and not os.path.isabs(spec["script"]):
            spec["script"] = os.path.join(ROOT, spec["script"])
        key = hashlib.md5(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:10]
        d = os.path.join(OUT, f"_{self.slug}_hook3d_{key}")
        files = sorted(glob.glob(os.path.join(d, "f_*.png")))
        if len(files) < spec["frames"]:
            py = os.environ.get("BPY_PYTHON", os.path.join(os.path.dirname(os.path.dirname(ROOT)), "bpyenv", "bin", "python"))
            print("rendering 3D hook with Blender ...", flush=True)
            subprocess.run([py, os.path.join(ROOT, "hook3d.py"), json.dumps(spec), d], check=True,
                           stdout=subprocess.DEVNULL)
            files = sorted(glob.glob(os.path.join(d, "f_*.png")))
        return files

    def warp(self, T):
        O, N = self.O, self.N
        for i in range(len(N) - 1):
            if T < N[i + 1]: return O[i] + (T - N[i]) / (N[i + 1] - N[i]) * (O[i + 1] - O[i])
        return O[-1] - 1e-3

    def unwarp(self, t):
        O, N = self.O, self.N
        for i in range(len(O) - 1):
            if t < O[i + 1]: return N[i] + (t - O[i]) / (O[i + 1] - O[i]) * (N[i + 1] - N[i])
        return N[-1]

    def render(self, T):
        V = self.V
        fg = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(fg)
        if not (T < self.HOOK and self.hook_frames): dust(d, T)
        if T < self.HOOK:
            V.hook(d, T)
            if self.hook_frames:
                i = min(len(self.hook_frames) - 1, int(T * 30))
                base = Image.open(self.hook_frames[i]).convert("RGB").resize((W, H), Image.BICUBIC)
                img = compose(fg, base)
            else:
                img = compose(fg)
            for t0, s in V.HOOK_HITS:
                if t0 <= T < t0 + 0.25:
                    img = Image.blend(img, Image.new("RGB", (W, H), (255, 255, 255)), 0.8 * s * (1 - (T - t0) / 0.25))
            shake = sum(40 * s * math.exp(-(T - t0) * 9) for t0, s in V.HOOK_HITS if T >= t0)
            first = V.HOOK_HITS[0][0] if V.HOOK_HITS else 0
            zoom = 1.0 + 0.10 * ease(pr(T, first, 1.0))
            dx, dy = np.random.default_rng(int(T * 1000)).uniform(-1, 1, 2) * shake
            return punch(img, zoom, dx, dy, center_y=getattr(V, "HOOK_ZOOM_Y", FLOOR - 350))
        t = self.warp(T - self.HOOK)
        V.draw_scene(d, t)
        draw_caption(V, d, t)
        img = compose(fg)
        z = 1.0 + sum(0.045 * math.exp(-(T - p) * 7) for p in self.punches if p <= T < p + 0.5)
        return punch(img, z, 0, 0)

    def audio(self, path):
        V = self.V; sr = 44100; n = int(self.TOTAL * sr); tt = np.arange(n) / sr; HOOK = self.HOOK
        rng = np.random.default_rng(abs(hash(self.slug)) % 2 ** 31)
        keys = [[[50, 57, 62, 65], [46, 53, 58, 62], [41, 48, 53, 57], [48, 55, 60, 64]],
                [[45, 52, 57, 60], [41, 48, 53, 57], [48, 55, 60, 64], [43, 50, 55, 59]],
                [[52, 59, 64, 67], [48, 55, 60, 64], [43, 50, 55, 59], [50, 57, 62, 66]]]
        chords = keys[rng.integers(len(keys))]
        music = np.zeros(n); seg = 4.0
        for kk in range(int(math.ceil((self.TOTAL - HOOK) / seg))):
            a = int((HOOK + kk * seg) * sr); b = min(n, a + int((seg + 0.6) * sr))
            x = tt[a:b] - (HOOK + kk * seg)
            env = np.minimum(1, x / 1.2) * np.exp(-np.maximum(0, x - seg) * 3)
            for m in chords[kk % 4]:
                f = 440 * 2 ** ((m - 69) / 12)
                music[a:b] += env * (np.sin(2 * np.pi * f * x) + 0.25 * np.sin(2 * np.pi * f * 1.003 * x)) * 0.05
        for bt in np.arange(HOOK, self.TOTAL, 0.75):
            s = int(bt * sr); e = min(n, s + int(0.3 * sr)); x = np.arange(e - s) / sr
            music[s:e] += np.sin(2 * np.pi * (45 + 50 * np.exp(-x * 35)) * x) * np.exp(-x * 12) * 0.16
        sfx = np.zeros(n)
        def add(buf, t0, sig):
            s = int(t0 * sr)
            if s >= n or s < 0: return
            e = min(n, s + len(sig)); buf[s:e] += sig[:e - s]
        if V.HOOK_HITS:
            t1 = V.HOOK_HITS[0][0]; x = np.arange(max(1, int(t1 * sr))) / sr
            add(sfx, 0, rng.normal(0, 1, len(x)) * (x / max(t1, 1e-3)) ** 2 * 0.25)
        for t0, amp in V.HOOK_HITS:
            x = np.arange(int(1.4 * sr)) / sr
            add(sfx, t0, np.sin(2 * np.pi * (35 + 90 * np.exp(-x * 18)) * x) * np.exp(-x * 3.5) * amp
                + rng.normal(0, 1, len(x)) * np.exp(-x * 14) * 0.35 * amp)
        for i, c in enumerate(V.CAPS):
            t0 = HOOK + self.N[i]; m = int(0.3 * sr); w = np.arange(m) / m
            add(sfx, max(0, t0 - 0.1), rng.normal(0, 1, m) * np.sin(np.pi * w) ** 2 * 0.035)
            if c[4]:
                x = np.arange(int(0.9 * sr)) / sr
                add(sfx, t0 + 0.2, np.sin(2 * np.pi * (38 + 80 * np.exp(-x * 20)) * x) * np.exp(-x * 5) * 0.4)
        for st in getattr(V, "SFX_TICKS", []):
            x = np.arange(int(0.12 * sr)) / sr
            add(sfx, HOOK + self.unwarp(st), np.sin(2 * np.pi * 1800 * x) * np.exp(-x * 60) * 0.2)
        for st in getattr(V, "SFX_SHIMMER", []):
            x = np.arange(int(2.5 * sr)) / sr
            add(sfx, HOOK + self.unwarp(st), sum(np.sin(2 * np.pi * f * x) for f in (880, 1320, 1760)) * np.exp(-x * 1.5) * 0.05)
        voice = np.zeros(n)
        def put(t0, clip):
            up = np.interp(np.arange(int(len(clip) * sr / SR)) * SR / sr, np.arange(len(clip)), clip)
            add(voice, t0, up)
        put(0.15, self.clips[0])
        for i in range(len(V.CAPS)): put(HOOK + self.N[i] + 0.05, self.clips[i + 1])
        voice = voice / (np.abs(voice).max() + 1e-9) * 0.95
        env = np.convolve(np.abs(voice), np.ones(4410) / 4410, mode="same")
        music = music / (np.abs(music).max() + 1e-9) * 0.35 * (1 - 0.55 * np.clip(env / 0.05, 0, 1))
        out = voice + music + sfx * 0.6
        out[-sr:] *= np.linspace(1, 0, sr)
        out = np.tanh(out * 1.1) * 0.9
        with wave.open(path, "wb") as wv:
            wv.setnchannels(1); wv.setsampwidth(2); wv.setframerate(sr)
            wv.writeframes((out * 32767).astype(np.int16).tobytes())

    def build(self):
        os.makedirs(OUT, exist_ok=True)
        wav = os.path.join(OUT, f"_{self.slug}.wav"); self.audio(wav)
        mp4 = os.path.join(OUT, f"{self.slug}.mp4")
        p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                              "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264",
                              "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                              "-shortest", "-movflags", "+faststart", mp4], stdin=subprocess.PIPE)
        for i in range(int(self.TOTAL * FPS)):
            p.stdin.write(self.render(i / FPS).tobytes())
        p.stdin.close(); p.wait(); os.remove(wav)
        meta = dict(self.V.META); meta.setdefault("categoryId", "27"); meta.setdefault("privacyStatus", "public")
        json.dump(meta, open(os.path.join(OUT, f"{self.slug}.meta.json"), "w"), indent=1, ensure_ascii=False)
        print(f"wrote {mp4} ({self.TOTAL:.1f}s)")
        return mp4

    def sheet(self, n=16):
        ts = [0.3, 0.9, 1.6, 2.4] + list(np.linspace(self.HOOK + 0.8, self.TOTAL - 0.5, n - 4))
        c = Image.new("RGB", (270 * 8, 480 * ((len(ts) + 7) // 8)))
        for i, t in enumerate(ts):
            c.paste(self.render(float(t)).resize((270, 480)), ((i % 8) * 270, (i // 8) * 480))
        path = os.path.join(OUT, f"{self.slug}_sheet.png"); c.save(path); print("sheet", path)

if __name__ == "__main__":
    v = Video(sys.argv[1])
    if "--preview" in sys.argv:
        for ts in sys.argv[sys.argv.index("--preview") + 1:]:
            v.render(float(ts)).save(os.path.join(OUT, f"{v.slug}_preview_{ts}.png"))
    elif "--sheet" in sys.argv:
        v.sheet()
    else:
        v.build()
