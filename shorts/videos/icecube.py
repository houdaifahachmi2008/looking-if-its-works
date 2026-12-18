"""Example video: 'The ice cube' (motivation). Copy this structure for new videos."""
import math
import numpy as np
from engine import *

CAPS = [
    (0.0, "if you're working hard and", "NOTHING IS CHANGING", RED, True),
    (3.2, "look at", "THIS ICE CUBE.", WHITE, False),
    (5.8, "it's", "25 DEGREES.", WHITE, False),
    (8.0, "you heat it up.", "26°... 27°... 28°...", WHITE, False),
    (11.0, "and", "NOTHING.", RED, True),
    (12.6, "29°... 30°... 31°...", "STILL NOTHING.", RED, False),
    (15.4, "then", "32°.", YEL, True),
    (17.6, "and", "IT MELTS.", YEL, False),
    (19.6, "was 32 the magic number?", "NO.", RED, True),
    (22.0, "it was", "EVERY DEGREE BEFORE IT.", YEL, False),
    (25.0, "your life works", "THE SAME WAY.", WHITE, False),
    (28.0, "every rep. every page. every day.", "IS A DEGREE.", YEL, True),
    (31.0, "harvard business school", "12,000 DIARY ENTRIES.", WHITE, False),
    (34.0, "what did people's best days", "HAVE IN COMMON?", WHITE, False),
    (36.6, "not money. not praise.", "SMALL PROGRESS.", YEL, True),
    (41.5, "so stop asking", "\"AM I THERE YET?\"", RED, False),
    (44.0, "start asking", "DID I ADD A DEGREE TODAY?", YEL, True),
    (47.0, "because you might be at", "31°.", WHITE, False),
    (49.6, "you're", "ONE DEGREE AWAY.", YEL, True),
    (52.0, "comment", "\"31°\"", YEL, True),
]
TOTAL = 56.0

HOOK_LINE = "This ice cube will change your life."
LINES = [
    "If you're working hard, and nothing is changing...",
    "look at this ice cube.",
    "It's twenty-five degrees.",
    "You heat it up. Twenty-six. Twenty-seven. Twenty-eight.",
    "And... nothing.",
    "Twenty-nine. Thirty. Thirty-one. Still nothing.",
    "Then... thirty-two degrees.",
    "And it melts.",
    "Was thirty-two the magic number? No.",
    "It was every degree before it.",
    "Your life works the same way.",
    "Every rep. Every page. Every day... is a degree.",
    "Harvard researchers studied twelve thousand diary entries.",
    "What did people's best days have in common?",
    "Not money. Not praise. Small progress. It showed up on seventy-six percent of their best days.",
    "So stop asking: am I there yet?",
    "Start asking: did I add a degree today?",
    "Because you might be at thirty-one.",
    "You're one degree away.",
    "Comment thirty-one, if you're not quitting now.",
]

META = {
    "title": "Why your hard work feels invisible 🧊 #shorts",
    "description": "An ice cube doesn't melt at 25°, 26°... 31°. It melts at 32°. But it was every degree before it.\n\n"
                   "In 12,000 diary entries, progress showed up on 76% of people's best days "
                   "(Amabile & Kramer, Harvard Business School, The Progress Principle, 2011).\n\n"
                   "Comment \"31°\" if you're not quitting now 👇\n\n#motivation #mindset #psychology #selfimprovement #shorts",
    "tags": ["motivation", "mindset", "psychology", "self improvement", "discipline", "progress", "shorts"],
}

# tags used by tools/stats.py to learn what performs
STYLE = {
    "topic": "motivation / progress",
    "metaphor": "ice cube + thermometer",
    "hook": "object falls, impact, shatters",
    "hook_text": "THIS ICE CUBE WILL CHANGE YOUR LIFE.",
    "study": "Amabile & Kramer 2011",
    "cta": "comment 31",
}

def ice_cube(d, cx, fy, size, melt, a, t, crack=0.0):
    if a <= 0: return
    h = size * (1 - 0.92 * melt); sp = size * (1 + 0.15 * melt)
    hs = sp / 2
    base = fy - hs * 1.0  # so the front-bottom corner sits on the floor
    P = lambda x, y, z: iso(cx, base, x - hs, y, z - hs)
    # puddle
    if melt > 0:
        pr_ = ease(melt)
        rw, rh = 250 * pr_ + 60, 55 * pr_ + 10
        d.ellipse([cx - rw, fy - rh, cx + rw, fy + rh], outline=rgba(YEL, a * pr_), width=4)
        for i in range(1, 5):
            k = i / 5
            d.ellipse([cx - rw * k, fy - rh * k, cx + rw * k, fy + rh * k], outline=rgba(YEL, a * pr_ * 0.4), width=2)
    if melt >= 0.98: return
    edge = rgba(ICE, a)
    top = [P(0, h, 0), P(sp, h, 0), P(sp, h, sp), P(0, h, sp)]
    # faces: left (z=sp), right (x=sp)
    left = [P(0, 0, sp), P(sp, 0, sp), P(sp, h, sp), P(0, h, sp)]
    right = [P(sp, 0, 0), P(sp, 0, sp), P(sp, h, sp), P(sp, h, 0)]
    for poly in (top, left, right):
        d.polygon(poly, fill=rgba((20, 30, 40), a * 0.85))
    # hatching lines on faces (line-art look)
    n = 9
    for i in range(1, n):
        k = i / n
        d.line([P(sp * k, 0, sp), P(sp * k, h, sp)], fill=rgba(ICE, a * 0.25), width=2)
        d.line([P(sp, 0, sp * k), P(sp, h, sp * k)], fill=rgba(ICE, a * 0.25), width=2)
        d.line([P(sp * k, h, 0), P(sp * k, h, sp)], fill=rgba(ICE, a * 0.2), width=2)
    for poly in (top, left, right):
        d.line(poly + [poly[0]], fill=edge, width=5, joint="curve")
    # shine
    d.line([P(sp * 0.15, h * 0.75, sp), P(sp * 0.15, h * 0.35, sp)], fill=rgba(WHITE, a * 0.9), width=6)
    if crack > 0:
        rng = np.random.default_rng(3)
        for j in range(5):
            x0, y0 = P(sp * rng.uniform(0.2, 0.8), h * rng.uniform(0.3, 0.9), sp)
            pts = [(x0, y0)]
            for _ in range(4):
                pts.append((pts[-1][0] + rng.uniform(-30, 30), pts[-1][1] + rng.uniform(10, 35)))
            pulse = 0.6 + 0.4 * math.sin(t * 5 + j)
            d.line(pts[:1 + int(4 * clamp(crack * 1.3))], fill=rgba(YEL, a * pulse), width=4)
    # drips while melting
    if 0 < melt < 0.98:
        for j in range(4):
            x, y = P(sp * (0.2 + 0.2 * j), 0, sp)
            ln = 30 + 25 * math.sin(t * 3 + j)
            d.line([(x, y), (x, y + ln * melt * 2)], fill=rgba(ICE, a * 0.7), width=4)


def thermo(d, x, top, bot, temp, a, label=True, lo=24, hi=33):
    if a <= 0: return
    hot = temp >= 32
    col = YEL if hot else WHITE
    d.rounded_rectangle([x - 26, top, x + 26, bot], radius=26, outline=rgba(GREY, a), width=4)
    d.ellipse([x - 48, bot - 20, x + 48, bot + 76], outline=rgba(GREY, a), width=4)
    d.ellipse([x - 34, bot - 6, x + 34, bot + 62], fill=rgba(col, a))
    frac = clamp((temp - lo) / (hi - lo))
    fy = bot - (bot - top - 30) * frac
    d.rounded_rectangle([x - 13, fy, x + 13, bot + 10], radius=13, fill=rgba(col, a))
    for tk in range(lo + 1, hi):
        ty = bot - (bot - top - 30) * ((tk - lo) / (hi - lo))
        d.line([(x - 50, ty), (x - 34, ty)], fill=rgba(YEL if tk == 32 else GREY, a), width=3)
    if label:
        d.text((x, top - 60), f"{int(temp)}°F", font=font(F900, 64), fill=rgba(col, a), anchor="mm")


def temp_at(t):
    if t < 8.0: return 25
    if t < 11.0: return 25 + min(3, int((t - 8.0) / 0.9) + 1)
    if t < 12.6: return 28
    if t < 15.4: return 28 + min(3, int((t - 12.6) / 0.9) + 1)
    return 32

STEP_TIMES = [8.0, 8.9, 9.8, 12.6, 13.5, 14.4]


SFX_TICKS = STEP_TIMES
SFX_SHIMMER = [15.4]

def draw_scene(d, t):
    # floor line
    fa = win(t, 0, 31) + win(t, 41.5, TOTAL + 1)
    d.line([(0, FLOOR), (W, FLOOR)], fill=rgba(WHITE, 0.8 * clamp(fa)), width=3)

    # A: ice cube section 0..25 and E: 47..end
    a = win(t, 0.2, 25.0)
    if a > 0:
        melt = ease(pr(t, 15.6, 2.8))
        ice_cube(d, 520, FLOOR, 280, melt, a * ease(pr(t, 0.2, 0.6)), t)
        thermo(d, 900, 760, 1180, temp_at(t), a * ease(pr(t, 5.6, 0.5)))
        figure(d, 105, FLOOR, a * ease(pr(t, 0.4, 0.5)), pose="up" if 17.6 <= t < 19.6 else "stand", s=0.8)
    e = win(t, 47.0, TOTAL + 1)
    if e > 0:
        ice_cube(d, 520, FLOOR, 280, 0, e, t, crack=pr(t, 49.6, 1.5))
        thermo(d, 900, 760, 1180, 31, e)
        figure(d, 105, FLOOR, e, pose="point" if t < 52 else "up", s=0.8)
        if t > 52.3:
            ar = ease(pr(t, 52.3, 0.4)); bob = math.sin(t * 6) * 16
            cx, cy = W / 2, 1560 + bob
            d.text((W / 2, 1440), "if you're not quitting now", font=font(F800, 46), fill=rgba(WHITE, ar), anchor="mm")
            d.line([(cx, cy - 60), (cx, cy + 20)], fill=rgba(YEL, ar), width=16)
            d.polygon([(cx - 45, cy + 5), (cx + 45, cy + 5), (cx, cy + 60)], fill=rgba(YEL, ar))

    # B: your life works the same way 25..31
    b = win(t, 25.2, 31.0)
    if b > 0:
        steps = int(clamp((t - 28.0) / 0.6, 0, 4)) if t > 28 else 0
        temp = 26 + steps
        thermo(d, 760, 820, 1180, temp, b, label=False, lo=24, hi=33)
        d.text((760, 740), "YOU", font=font(F900, 56), fill=rgba(WHITE, b), anchor="mm")
        figure(d, 330, FLOOR, b, pose="point")
        for i, lab in enumerate(["+1 REP", "+1 PAGE", "+1 DAY"]):
            st = 28.0 + i * 0.6
            p = pr(t, st, 0.9)
            if 0 < p < 1:
                d.text((560, 1000 - 120 * ease(p)), lab, font=font(F900, 52), fill=rgba(YEL, b * (1 - p ** 2)), anchor="mm")

    # C: study 31..41.5
    c = win(t, 31.2, 41.5)
    if c > 0:
        if t < 36.6:
            n = int(120 * ease(pr(t, 31.2, 2.5)))
            for i in range(n):
                col_, row = i % 12, i // 12
                x = 105 + col_ * 75; y = 820 + row * 64
                d.rounded_rectangle([x, y, x + 52, y + 44], radius=6, outline=rgba(WHITE, c * 0.75), width=3)
                d.line([(x + 10, y + 15), (x + 42, y + 15)], fill=rgba(GREY, c), width=2)
                d.line([(x + 10, y + 27), (x + 34, y + 27)], fill=rgba(GREY, c), width=2)
            cnt = int(12000 * ease(pr(t, 31.2, 2.5)))
            d.text((W / 2, 1560), f"{cnt:,}", font=font(F900, 90), fill=rgba(WHITE, c), anchor="mm")
        else:
            cc = win(t, 36.6, 41.5)
            base, mh = 1420, 560
            for i, (lab, v, col) in enumerate([("PROGRESS", 76, YEL), ("SETBACKS", 13, RED)]):
                p = ease(pr(t, 36.9 + i * 0.5, 1.1))
                cx = 360 + i * 360; hgt = mh * v / 76 * p
                d.rounded_rectangle([cx - 100, base - hgt, cx + 100, base], radius=14, fill=rgba(col, cc))
                d.text((cx, base - hgt - 55), f"{int(v * p)}%", font=font(F900, 70), fill=rgba(col, cc), anchor="mm")
                d.text((cx, base + 45), lab, font=font(F800, 36), fill=rgba(WHITE, cc), anchor="mm")
            d.line([(140, base), (940, base)], fill=rgba(WHITE, cc), width=3)
            d.text((W / 2, base + 110), "SHOWED UP ON PEOPLE'S BEST DAYS", font=font(F800, 32), fill=rgba(GREY, cc), anchor="mm")
        d.text((W / 2, 1850), "Amabile & Kramer · Harvard Business School · The Progress Principle (2011)",
               font=font(F600, 22), fill=rgba(GREY, c * 0.8), anchor="mm")

    # D: 41.5..47  far-away flag vs +1 degree
    dd = win(t, 41.7, 47.0)
    if dd > 0:
        figure(d, 220, FLOOR, dd, pose="stand" if t < 44 else "up", s=0.9)
        fx = 900
        fa_ = dd * (1 if t < 44 else 0.25)
        d.line([(fx, FLOOR), (fx, FLOOR - 330)], fill=rgba(GREY, fa_), width=6)
        d.polygon([(fx, FLOOR - 330), (fx - 140, FLOOR - 285), (fx, FLOOR - 240)], fill=rgba(RED, fa_))
        d.text((fx - 60, FLOOR - 380), "THERE", font=font(F900, 44), fill=rgba(RED, fa_), anchor="mm")
        d.line([(300, FLOOR - 30), (830, FLOOR - 30)], fill=rgba(GREY, fa_ * 0.6), width=3)
        if t >= 44:
            for i in range(4):
                p = pr(t, 44.4 + i * 0.6, 1.0)
                if 0 < p < 1:
                    d.text((220, 860 - 160 * ease(p)), "+1°", font=font(F900, 80),
                           fill=rgba(YEL, dd * (1 - p ** 2)), anchor="mm")


# ---------------- hook: cube falls, impact, cracks, shatters
IMPACT, BREAK = 0.45, 1.55
HOOK_HITS = [(IMPACT, 1.0), (BREAK, 0.8)]

def hook(d, t):
    cx = W / 2
    d.line([(0, FLOOR), (W, FLOOR)], fill=rgba(WHITE, 0.85), width=3)
    if t < IMPACT:
        p = (t / IMPACT) ** 2; y = -500 + (FLOOR + 500) * p
        for j in range(6):
            x = cx - 200 + j * 80
            d.line([(x, y - 900), (x, y - 450)], fill=rgba(ICE, 0.35), width=4)
        ice_cube(d, cx, y, 330, 0, 1.0, t)
    elif t < BREAK:
        ice_cube(d, cx, FLOOR, 330, 0, 1.0, t * 3, crack=pr(t, IMPACT + 0.1, 0.9))
        gl = ease(pr(t, 1.0, 0.6))
        for q in range(3):
            r = (40 + 120 * gl) * (1 - q * 0.3) * (1 + 0.08 * math.sin(t * 30 + q))
            if gl > 0: d.ellipse([cx - r, FLOOR - 300 - r, cx + r, FLOOR - 300 + r], fill=rgba(YEL, 0.22 * gl))
    else:
        shatter(d, t, BREAK, cx, FLOOR - 300)
        core = ease(pr(t, BREAK, 0.3)); r = 90 * core
        d.ellipse([cx - r, FLOOR - 300 - r, cx + r, FLOOR - 300 + r], fill=rgba(YEL, 1))
        d.text((cx, FLOOR - 300), "32°", font=font(F900, int(70 * core) + 1), fill=rgba((30, 20, 0), core), anchor="mm")
    shockwave(d, t, IMPACT, cx, FLOOR)
    hook_title(d, t, [(0.25, "THIS ICE CUBE", 100, WHITE, 380, False),
                      (0.9, "WILL CHANGE", 84, WHITE, 520, False),
                      (1.5, "YOUR LIFE.", 110, RED, 650, True)])
    if t > 0.6: pointer(d, t, 860, 1000, ease(pr(t, 0.6, 0.2)))
