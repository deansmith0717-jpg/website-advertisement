#!/usr/bin/env python3
"""
DS Digital — advertisement video.

A self-contained motion-graphics renderer: Pillow draws every frame, ffmpeg
encodes the frames and mixes the sound design. No browser, no network, no
Remotion runtime required.

  python3 build.py still 4.6            # one PNG frame at t=4.6s
  python3 build.py render 16x9          # full MP4, landscape
  python3 build.py render 9x16          # full MP4, vertical

Brand palette is the DS Digital site theme (#05080F) plus the amber accent.
"""

import math
import os
import shutil
import random
import subprocess
import sys
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "assets", "fonts")
SFX = os.path.join(HERE, "assets", "sfx")
OUT = os.path.join(HERE, "out")
def _find_ffmpeg():
    """$FFMPEG, then PATH, then the binary bundled with imageio-ffmpeg."""
    env = os.environ.get("FFMPEG")
    if env:
        return env
    which = shutil.which("ffmpeg")
    if which:
        return which
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


FFMPEG = _find_ffmpeg()

# ----------------------------------------------------------------- palette
INK = (5, 8, 15)
INK_DEEP = (2, 4, 9)
AMBER = (255, 197, 61)
AMBER_DEEP = (233, 162, 42)
TEXT = (238, 241, 247)
SOFT = (199, 206, 221)
MUTED = (148, 160, 184)
COOL = (110, 155, 255)
GREEN = (73, 209, 126)

FPS = 30
DURATION = 26.0

# scene boundaries (seconds)
S1, S2, S3, S4, S5, S6, S7, END = 0.0, 3.0, 7.4, 11.4, 15.4, 19.2, 22.8, 26.0

_font_cache = {}


def F(name, size):
    """Cached font at supersampled pixel size (size given in design px)."""
    key = (name, int(round(size)))
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(os.path.join(FONTS, name), int(round(size)))
    return _font_cache[key]


SORA = "Sora_600SemiBold.ttf"
SORA_B = "Sora_700Bold.ttf"
SERIF_I = "InstrumentSerif_400Regular_Italic.ttf"
INTER = "Inter_400Regular.ttf"
INTER_M = "Inter_500Medium.ttf"
INTER_SB = "Inter_600SemiBold.ttf"


# ----------------------------------------------------------------- easing
def clamp01(x):
    return 0.0 if x < 0 else (1.0 if x > 1 else x)


def seg(t, a, b):
    return clamp01((t - a) / (b - a)) if b > a else (1.0 if t >= b else 0.0)


def out_expo(t):
    t = clamp01(t)
    return 1.0 if t >= 1 else 1 - 2 ** (-9 * t)


def out_cubic(t):
    t = clamp01(t)
    return 1 - (1 - t) ** 3


def in_out(t):
    t = clamp01(t)
    return 3 * t * t - 2 * t * t * t


def spring(t, freq=7.0, damping=6.0):
    """0 → 1 with a light overshoot."""
    t = clamp01(t)
    if t >= 1:
        return 1.0
    return 1 - math.exp(-damping * t) * math.cos(freq * t * 1.15)


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    t = clamp01(t)
    return tuple(int(round(lerp(c1[i], c2[i], t))) for i in range(3))


# ----------------------------------------------------------------- canvas
class Ctx:
    """Drawing helper bound to one frame."""

    def __init__(self, img, draw, S, W, H, portrait):
        self.img = img
        self.d = draw
        self.S = S              # supersample factor
        self.W = W              # design width  (e.g. 1920)
        self.H = H              # design height (e.g. 1080)
        self.portrait = portrait
        self.m = 120 if not portrait else 72   # side margin, design px

    # ---- primitives
    def s(self, v):
        return v * self.S

    def font(self, name, size):
        return F(name, size * self.S)

    def text(self, xy, txt, fname, size, fill, anchor="la", alpha=1.0, tracking=0.0):
        if alpha <= 0.003:
            return
        f = self.font(fname, size)
        col = (fill[0], fill[1], fill[2], int(255 * clamp01(alpha)))
        x, y = self.s(xy[0]), self.s(xy[1])
        if tracking:
            # manual per-glyph advance (tracking in design px)
            tr = self.s(tracking)
            widths = [f.getlength(ch) for ch in txt]
            total = sum(widths) + tr * (len(txt) - 1)
            if anchor[0] == "m":
                x -= total / 2
            elif anchor[0] == "r":
                x -= total
            for ch, w in zip(txt, widths):
                self.d.text((x, y), ch, font=f, fill=col, anchor="l" + anchor[1])
                x += w + tr
            return
        self.d.text((x, y), txt, font=f, fill=col, anchor=anchor)

    def measure(self, txt, fname, size, tracking=0.0):
        f = self.font(fname, size)
        if not tracking:
            return f.getlength(txt) / self.S
        return (sum(f.getlength(c) for c in txt) + self.s(tracking) * (len(txt) - 1)) / self.S

    def rrect(self, box, radius, fill=None, outline=None, width=1):
        self.d.rounded_rectangle(
            [self.s(box[0]), self.s(box[1]), self.s(box[2]), self.s(box[3])],
            radius=self.s(radius),
            fill=fill,
            outline=outline,
            width=max(1, int(self.s(width))),
        )

    def line(self, xy, fill, width=1.0, alpha=1.0):
        if alpha <= 0.003:
            return
        col = (fill[0], fill[1], fill[2], int(255 * clamp01(alpha)))
        self.d.line([self.s(xy[0]), self.s(xy[1]), self.s(xy[2]), self.s(xy[3])],
                    fill=col, width=max(1, int(self.s(width))))

    def panel(self, box, radius, top_alpha=0.055, bot_alpha=0.012, border=0.085, radius_inner=None):
        """Translucent card: soft vertical wash + hairline border (C-level ops only)."""
        x0, y0, x1, y1 = box
        w = max(1, int(self.s(x1 - x0)))
        h = max(1, int(self.s(y1 - y0)))

        # vertical wash: a 1-px-wide gradient stretched across the card
        cols = Image.new("RGBA", (1, 2))
        cols.putpixel((0, 0), (255, 255, 255, int(255 * top_alpha)))
        cols.putpixel((0, 1), (255, 255, 255, int(255 * bot_alpha)))
        wash = cols.resize((w, h), Image.BILINEAR)

        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1],
                                              radius=self.s(radius), fill=255)
        wash.putalpha(ImageChops.multiply(wash.getchannel("A"), mask))
        self.img.alpha_composite(wash, (int(self.s(x0)), int(self.s(y0))))

        if border:
            self.rrect(box, radius, outline=(255, 255, 255, int(255 * border)))

    def chip(self, xy, txt, fname, size, fg, bg, border, padx=14, pady=8, radius=99, tracking=0.0):
        tw = self.measure(txt, fname, size, tracking)
        th = size * 1.02
        box = (xy[0], xy[1], xy[0] + tw + padx * 2, xy[1] + th + pady * 2)
        self.rrect(box, radius, fill=bg, outline=border)
        self.text((xy[0] + padx, xy[1] + pady + th * 0.02), txt, fname, size, fg, tracking=tracking)
        return box

    def dot(self, xy, r, fill, alpha=1.0, glow=0.0):
        if glow:
            for k in range(4, 0, -1):
                a = int(255 * alpha * glow * (0.10 / k))
                rr = self.s(r * (1 + k * 1.6))
                self.d.ellipse([self.s(xy[0]) - rr, self.s(xy[1]) - rr,
                                self.s(xy[0]) + rr, self.s(xy[1]) + rr],
                               fill=(fill[0], fill[1], fill[2], a))
        self.d.ellipse([self.s(xy[0] - r), self.s(xy[1] - r),
                        self.s(xy[0] + r), self.s(xy[1] + r)],
                       fill=(fill[0], fill[1], fill[2], int(255 * alpha)))


# ----------------------------------------------------------------- background
def make_background(W, H, S, portrait):
    img = Image.new("RGB", (int(W * S), int(H * S)), INK)
    d = ImageDraw.Draw(img)
    # vertical wash
    for i in range(int(H * S)):
        t = i / (H * S)
        c = mix((7, 11, 20), (2, 4, 9), t ** 0.85)
        d.line([(0, i), (int(W * S), i)], fill=c)

    # soft radial glows — smooth masks, no banding
    def add_glow(cx, cy, rx, ry, col, strength):
        nonlocal img
        w2, h2 = max(2, int(rx * S * 2)), max(2, int(ry * S * 2))
        mask = Image.radial_gradient("L").resize((w2, h2), Image.BICUBIC)
        mask = mask.point(lambda v: int(((1 - v / 255) ** 2.4) * 255 * strength))
        layer = Image.new("RGBA", (w2, h2), (col[0], col[1], col[2], 255))
        layer.putalpha(mask)
        img.alpha_composite(layer, (int(cx * S - w2 / 2), int(cy * S - h2 / 2)))

    img = img.convert("RGBA")
    add_glow(W * 0.14, H * 0.02, W * 0.42, H * 0.55, AMBER, 0.30)
    add_glow(W * 0.95, H * 0.28, W * 0.34, H * 0.45, COOL, 0.20)
    add_glow(W * 0.50, H * 1.05, W * 0.48, H * 0.42, AMBER_DEEP, 0.16)
    img = img.convert("RGB")

    # vignette — radial falloff, darkening the corners
    vig = Image.radial_gradient("L").resize((int(W * S), int(H * S)), Image.BILINEAR)
    vig = vig.point(lambda v: int(v * 0.62))
    img = Image.composite(Image.new("RGB", img.size, INK_DEEP), img, vig)
    return img


_grain_tiles = []


def grain(W, H, S):
    """Grain overlay: four cached RGBA tiles, no per-frame channel work."""
    if not _grain_tiles:
        size = (int(W * S), int(H * S))
        for _ in range(4):
            n = Image.effect_noise((int(W * S / 3), int(H * S / 3)), 22).convert("L")
            n = n.resize(size, Image.BILINEAR)
            tile = Image.new("RGBA", size, (128, 128, 128, 0))
            tile.putalpha(n.point(lambda v: int(v * 0.07)))
            _grain_tiles.append(tile)
    return _grain_tiles[random.randrange(4)]


# ----------------------------------------------------------------- text helpers
def wrap(ctx, txt, fname, size, max_w):
    words, lines, cur = txt.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if ctx.measure(trial, fname, size) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def paragraph(ctx, xy, txt, fname, size, fill, max_w, line_h=1.5, alpha=1.0, tracking=0.0):
    y = xy[1]
    for ln in wrap(ctx, txt, fname, size, max_w):
        ctx.text((xy[0], y), ln, fname, size, fill, alpha=alpha, tracking=tracking)
        y += size * line_h
    return y


def rise_words(ctx, xy, words, fname, size, fill, p, stagger=0.075, dy=38, anchor="la", alpha=1.0, tracking=0.0):
    """Word-by-word rise + fade. Returns end x."""
    x = xy[0]
    for i, w in enumerate(words):
        p_i = clamp01((p - i * stagger) / 0.55)
        if p_i <= 0:
            continue
        e = out_cubic(p_i)
        ctx.text((x, xy[1] + dy * (1 - e)), w, fname, size, fill,
                 anchor=anchor, alpha=alpha * e, tracking=tracking)
        x += ctx.measure(w + " ", fname, size, tracking)
    return x


# ----------------------------------------------------------------- scenes
def scene_brand(ctx, t):
    """0.0–3.0 — mark + wordmark lockup."""
    p = seg(t, 0.0, 2.9)
    cx = ctx.W / 2
    cy = ctx.H / 2 - (34 if not ctx.portrait else 90)

    # expanding amber ring
    ring = out_expo(seg(t, 0.05, 1.35))
    if 0 < ring < 1:
        r = lerp(58, 150, ring)
        ctx.d.ellipse([ctx.s(cx - r), ctx.s(cy - 26 - r), ctx.s(cx + r), ctx.s(cy - 26 + r)],
                      outline=(255, 197, 61, int(90 * (1 - ring) ** 1.6)),
                      width=max(1, int(ctx.s(1.3))))

    # mark
    mp = spring(seg(t, 0.12, 0.95))
    mark = 132
    size = mark * (0.82 + 0.18 * mp)
    a = clamp01(seg(t, 0.12, 0.6))
    box = (cx - size / 2, cy - size / 2 - 26, cx + size / 2, cy + size / 2 - 26)
    if a > 0:
        ctx.rrect(box, size * 0.28, fill=(AMBER[0], AMBER[1], AMBER[2], int(255 * a)),
                  outline=(255, 255, 255, int(90 * a)), width=1.2)
        ctx.text((cx, cy - 26 + size * 0.02), "DS", SORA_B, size * 0.40,
                 (10, 14, 23), anchor="mm", alpha=a, tracking=-1.5)

    # wordmark
    wp = clamp01(seg(t, 0.55, 1.25))
    if wp > 0:
        ctx.text((cx, cy + 74 - 12 * (1 - out_cubic(wp))), "DS DIGITAL", SORA, 44, TEXT,
                 anchor="mm", alpha=wp, tracking=13)

    # rule
    rp = out_expo(seg(t, 1.05, 1.85))
    if rp > 0:
        half = 150 * rp
        ctx.line((cx - half, cy + 112, cx + half, cy + 112), AMBER, 1.6, alpha=0.9 * rp)

    # location line
    lp = clamp01(seg(t, 1.25, 1.95))
    if lp > 0:
        ctx.text((cx, cy + 140), "DS TECHNOLOGIES · JOHANNESBURG · SOUTH AFRICA", INTER_M, 14,
                 MUTED, anchor="ma", alpha=lp, tracking=4.6)

    # exit fade
    out = 1 - seg(t, 2.72, 3.0)
    if out < 1:
        veil = Image.new("RGBA", ctx.img.size, (5, 8, 15, int(255 * (1 - out) * 0.0)))
        ctx.img.alpha_composite(veil)


def scene_headline(ctx, t):
    """3.0–7.4 — the proposition. All lines share an explicit baseline grid."""
    x = ctx.m
    if ctx.portrait:
        top, s1, s2 = ctx.H * 0.30, 92, 118
    else:
        top, s1, s2 = ctx.H * 0.29, 100, 128

    base1 = top + ctx.font(SORA, s1).getmetrics()[0] / ctx.S
    base2 = base1 + s1 * 1.05
    base3 = base2 + s1 * 1.12

    # kicker
    kp = clamp01(seg(t, 3.02, 3.6))
    if kp > 0:
        ctx.line((x, top - 46, x + 30 * kp, top - 46), AMBER, 1.4, alpha=kp)
        ctx.text((x + 46, top - 54), "SOFTWARE STUDIO · GAUTENG", INTER_SB, 12.5, AMBER,
                 alpha=kp, tracking=3.6)

    # line 1 — "Software that"
    rise_words(ctx, (x, base1), ["Software", "that"], SORA, s1, TEXT,
               seg(t, 3.10, 4.05), stagger=0.09, dy=34, anchor="ls")

    # line 2 — serif "moves" + sans "your business"
    moves_w = ctx.measure("moves", SERIF_I, s2)
    p_serif = clamp01(seg(t, 3.30, 4.25) / 0.55)
    e = out_cubic(p_serif)
    ctx.text((x - 4, base2 + 34 * (1 - e)), "moves", SERIF_I, s2, AMBER, alpha=p_serif, anchor="ls")
    rise_words(ctx, (x + moves_w + 16, base2), ["your", "business"], SORA, s1, TEXT,
               seg(t, 3.42, 4.35), stagger=0.08, dy=30, anchor="ls")

    # line 3 — "forward."
    rise_words(ctx, (x, base3), ["forward."], SORA, s1, TEXT,
               seg(t, 3.62, 4.45), dy=30, anchor="ls")

    # amber underline sweep beneath "moves"
    up = out_expo(seg(t, 4.4, 5.2))
    if up > 0:
        uy = base2 + s2 * 0.17
        ctx.line((x + 2, uy, x + 2 + (moves_w - 2) * up, uy), AMBER_DEEP, 3, alpha=0.85)

    # supporting line
    sp = clamp01(seg(t, 4.7, 5.45))
    if sp > 0:
        body = ("We build custom software, repair systems other people built, and keep "
                "both running — scoped in writing, priced before work starts, and yours to own.")
        paragraph(ctx, (x, base3 + 62), body, INTER, 17.5, SOFT,
                  max_w=(ctx.W - 2 * ctx.m) if ctx.portrait else ctx.W * 0.52,
                  line_h=1.66, alpha=sp)

    # proof ticks
    tp = clamp01(seg(t, 5.55, 6.25))
    if tp > 0:
        ticks = ["Fixed-fee assessments", "You own the code", "Direct developer access"]
        ty = base3 + 62 + 17.5 * 1.66 * 3 + 18
        tx = x
        for i, txs in enumerate(ticks):
            if ctx.portrait and i == 2:
                tx, ty = x, ty + 34
            a = clamp01((tp - i * 0.12) / 0.5)
            ctx.dot((tx + 4, ty + 9), 2.8, AMBER, alpha=0.9 * a)
            ctx.text((tx + 16, ty), txs, INTER, 14.5 if ctx.portrait else 13.5, MUTED, alpha=a)
            tx += ctx.measure(txs, INTER, 13.5) + 38

    # portrait: proof strip fills the lower third
    if ctx.portrait:
        pp = clamp01(seg(t, 5.7, 6.5))
        if pp > 0:
            py = ctx.H * 0.70
            cells = [("14", "SERVICES"), ("45", "PACKAGES"), ("100%", "OWNED BY YOU")]
            cw = (ctx.W - 2 * ctx.m) / 3
            for i, (num, label) in enumerate(cells):
                a = clamp01((pp - i * 0.12) / 0.6)
                cxx = ctx.m + i * cw
                ctx.line((cxx, py - 26, cxx + cw - 22, py - 26), (255, 255, 255), 1, alpha=0.10 * a)
                ctx.text((cxx, py), num, SORA, 46, TEXT, alpha=a)
                ctx.text((cxx, py + 62), label, INTER_SB, 10.5, AMBER, alpha=a, tracking=2)


CAPS = [
    ("01", "Build", "Custom software, web apps, mobile apps and SaaS products.",
     ["Web, mobile & SaaS products", "Scoped before a line of code"]),
    ("02", "Fix", "Bugs, crashes, broken workflows and rescue work.",
     ["Diagnosed, not guessed", "Regression-tested fixes"]),
    ("03", "Maintain", "Updates, monitoring, backups and prioritised support.",
     ["Monitoring & backups", "Prioritised support"]),
]


def scene_pillars(ctx, t):
    """7.4–11.4 — three capabilities."""
    x = ctx.m
    head_y = ctx.H * (0.16 if ctx.portrait else 0.19)
    if seg(t, 7.45, 7.9) > 0:
        ctx.text((x, head_y), "WHAT WE DO", INTER_SB, 12.5, AMBER,
                 alpha=clamp01(seg(t, 7.45, 7.9)), tracking=3.6)
        rise_words(ctx, (x, head_y + 32),
                   ["One", "studio", "for", "the", "whole", "lifecycle."],
                   SORA, 46 if ctx.portrait else 50, TEXT, seg(t, 7.5, 8.4),
                   stagger=0.05, dy=26)

    if ctx.portrait:
        cw, ch, gap = ctx.W - 2 * ctx.m, 292, 18
        top = ctx.H * 0.31
        boxes = [(ctx.m, top + i * (ch + gap), ctx.m + cw, top + i * (ch + gap) + ch) for i in range(3)]
    else:
        gap, ch = 24, 276
        cw = (ctx.W - 2 * ctx.m - 2 * gap) / 3
        top = ctx.H * 0.43
        boxes = [(ctx.m + i * (cw + gap), top, ctx.m + i * (cw + gap) + cw, top + ch) for i in range(3)]

    for i, ((num, title, sub, bullets), box) in enumerate(zip(CAPS, boxes)):
        p = spring(seg(t, 7.85 + i * 0.14, 8.75 + i * 0.14))
        if p <= 0:
            continue
        a = clamp01(seg(t, 7.85 + i * 0.14, 8.4 + i * 0.14))
        b = (box[0], box[1] + 46 * (1 - p), box[2], box[3] + 46 * (1 - p))
        ctx.panel(b, 20, top_alpha=0.06 * a, bot_alpha=0.012 * a, border=0.09 * a)
        sw = out_expo(seg(t, 8.1 + i * 0.14, 9.0 + i * 0.14))
        if sw > 0:
            ctx.line((b[0] + 26, b[1], b[0] + 26 + (b[2] - b[0] - 52) * sw, b[1]), AMBER, 2, alpha=0.85)
        ctx.text((b[0] + 28, b[1] + 28), num, INTER_SB, 12, AMBER, alpha=a, tracking=3)
        ctx.text((b[0] + 28, b[1] + 56), title, SORA, 36, TEXT, alpha=a)
        paragraph(ctx, (b[0] + 28, b[1] + 112), sub, INTER, 15, MUTED,
                  max_w=(b[2] - b[0] - 56), line_h=1.55, alpha=a)
        by = b[1] + (190 if ctx.portrait else 172)
        for bl in bullets:
            ctx.dot((b[0] + 32, by + 7), 2.2, AMBER, alpha=0.8 * a)
            ctx.text((b[0] + 44, by - 3), bl, INTER, 12.5, (170, 180, 198), alpha=a)
            by += 22

    foot = clamp01(seg(t, 10.0, 10.8))
    if foot > 0:
        fy = ctx.H - ctx.m * 0.62
        ctx.text((x, fy), "Fourteen services across build, fix, maintain, connect and advise.",
                 INTER, 13.5, MUTED, alpha=foot)
        chips = ["Connect", "Advise"]
        cxr = ctx.W - ctx.m
        for chip in reversed(chips):
            wch = ctx.measure(chip, INTER_M, 11.5) + 26
            cxr -= wch
            ctx.rrect((cxr, fy - 8, cxr + wch, fy + 18), 99,
                      fill=(255, 197, 61, int(26 * foot)), outline=(255, 197, 61, int(90 * foot)))
            ctx.text((cxr + 13, fy - 1), chip, INTER_M, 11.5, AMBER, alpha=foot)
            cxr -= 10


STATS = [
    ("45", "PUBLISHED PACKAGES", "from-prices in the open"),
    ("7", "PRODUCTS", "built, run, maintained"),
    ("11", "DELIVERED BUILDS", "products & client work"),
    ("100%", "CODE OWNERSHIP", "yours, always"),
]


def scene_stats(ctx, t):
    """11.4–15.4 — the studio in numbers."""
    cx = ctx.W / 2
    m = ctx.m

    kp = clamp01(seg(t, 11.45, 12.1))
    if kp > 0:
        ctx.text((cx, ctx.H * 0.17), "THE STUDIO, IN NUMBERS", INTER_SB, 12.5, AMBER,
                 anchor="ma", alpha=kp, tracking=3.6)

    # hero number
    bn = out_expo(seg(t, 11.55, 12.55))
    if bn > 0:
        val = int(round(14 * bn))
        num_size = 210 if not ctx.portrait else 200
        ctx.text((cx, ctx.H * (0.25 if not ctx.portrait else 0.24)), str(val), SORA_B,
                 num_size, TEXT, anchor="ma", alpha=clamp01(bn * 1.4))
        ctx.text((cx, ctx.H * (0.25 if not ctx.portrait else 0.24) + num_size * 1.16),
                 "SERVICES ACROSS BUILD · FIX · MAINTAIN · CONNECT · ADVISE",
                 INTER_SB, 11, AMBER, anchor="ma", alpha=bn, tracking=2.6)

    # divider
    dp = out_expo(seg(t, 12.4, 13.2))
    if dp > 0:
        half = (ctx.W - 2 * m) / 2 * dp
        ctx.line((cx - half, ctx.H * (0.62 if not ctx.portrait else 0.58),
                  cx + half, ctx.H * (0.62 if not ctx.portrait else 0.58)),
                 (255, 255, 255), 1, alpha=0.12)

    if ctx.portrait:
        cells = [(m, ctx.H * 0.64), (cx + 12, ctx.H * 0.64),
                 (m, ctx.H * 0.76), (cx + 12, ctx.H * 0.76)]
    else:
        cell_w = (ctx.W - 2 * m) / 4
        cells = [(m + i * cell_w, ctx.H * 0.70) for i in range(4)]

    for i, ((num, label, sub), (cxx, cyy)) in enumerate(zip(STATS, cells)):
        a = clamp01(seg(t, 12.45 + i * 0.16, 13.25 + i * 0.16))
        if a <= 0:
            continue
        e = out_cubic(clamp01(seg(t, 12.45 + i * 0.16, 13.3 + i * 0.16)))
        yy = cyy + 26 * (1 - e)
        ctx.text((cxx, yy), num, SORA, 48, TEXT, alpha=a)
        ctx.text((cxx, yy + 62), label, INTER_SB, 10.5, AMBER, alpha=a, tracking=2.2)
        ctx.text((cxx, yy + 84), sub, INTER, 13, MUTED, alpha=a)


PRICES = [
    ("once-off · from", "Business Website Build", "R4,490",
     ["Up to 5 pages, mobile-first", "Contact and enquiry flows", "SEO foundations"], False),
    ("once-off · from", "Custom Business System", "R18,000",
     ["Discovery and data model", "Roles, permissions, reporting", "Handover and documentation"], True),
    ("setup · then R2,490/month", "AI Receptionist", "R9,990",
     ["Website chat channel", "Up to 20 approved FAQs", "Human handoff and review"], False),
]


def scene_pricing(ctx, t):
    """15.4–19.2 — published prices."""
    x = ctx.m
    hp = clamp01(seg(t, 15.45, 16.2))
    if hp > 0:
        ctx.text((x, ctx.H * (0.16 if not ctx.portrait else 0.13)), "PACKAGES & PRICING", INTER_SB, 12.5,
                 AMBER, alpha=hp, tracking=3.6)
        ctx.text((x, ctx.H * (0.16 if not ctx.portrait else 0.13) + 32),
                 "Real prices, published.", SORA, 50 if not ctx.portrait else 44, TEXT, alpha=hp)

    if ctx.portrait:
        cw = ctx.W - 2 * ctx.m
        ch = 252
        gap = 16
        top = ctx.H * 0.30
        boxes = [(ctx.m, top + i * (ch + gap), ctx.m + cw, top + i * (ch + gap) + ch) for i in range(3)]
    else:
        gap = 24
        cw = (ctx.W - 2 * ctx.m - 2 * gap) / 3
        ch = 330
        top = ctx.H * 0.36
        boxes = [(ctx.m + i * (cw + gap), top, ctx.m + i * (cw + gap) + cw, top + ch) for i in range(3)]

    for i, ((ptype, name, amount, feats, hot), box) in enumerate(zip(PRICES, boxes)):
        p = spring(seg(t, 15.9 + i * 0.15, 16.85 + i * 0.15))
        if p <= 0:
            continue
        a = clamp01(seg(t, 15.9 + i * 0.15, 16.5 + i * 0.15))
        dy = 52 * (1 - p)
        b = (box[0], box[1] + dy, box[2], box[3] + dy)
        ctx.panel(b, 22, top_alpha=(0.10 if hot else 0.055) * a,
                  bot_alpha=(0.02 if hot else 0.012) * a,
                  border=(0.30 if hot else 0.09) * a)
        if hot:
            ctx.rrect(b, 22, outline=(255, 197, 61, int(255 * 0.34 * a)))
            tag_w = ctx.measure("MOST REQUESTED", INTER_SB, 10, 1.8)
            tw = tag_w + 26
            tx0 = (b[0] + b[2]) / 2 - tw / 2
            ctx.rrect((tx0, b[1] - 12, tx0 + tw, b[1] + 12), 99,
                      fill=(AMBER[0], AMBER[1], AMBER[2], int(255 * a)))
            ctx.text((tx0 + 13, b[1] - 7), "MOST REQUESTED", INTER_SB, 10,
                     (26, 19, 5), alpha=a, tracking=1.8)

        px, py = b[0] + 26, b[1] + 30
        ctx.text((px, py), ptype.upper(), INTER_SB, 10.5, MUTED, alpha=a, tracking=2.2)
        ctx.text((px, py + 30), name, SORA, 22 if not ctx.portrait else 20, TEXT, alpha=a)
        # price count-up
        num = float(amount.replace("R", "").replace(",", ""))
        cp = out_cubic(clamp01(seg(t, 16.1 + i * 0.15, 16.9 + i * 0.15)))
        shown = f"R{int(round(num * cp)):,}"
        ctx.text((px, py + 66), shown, SORA_B, 46 if not ctx.portrait else 40, AMBER, alpha=a)
        fy = py + (150 if ctx.portrait else 132)
        for f in feats[:3]:
            ctx.dot((px + 4, fy + 8), 2.6, AMBER, alpha=0.75 * a)
            ctx.text((px + 16, fy), f, INTER, 12.5, MUTED, alpha=a)
            fy += 20 if ctx.portrait else 24
        if not ctx.portrait:
            ctx.text((px, b[3] - 40), "Fixed-fee first step · written scope", INTER, 11.5,
                     (118, 130, 150), alpha=a)
            if a > 0.5:
                ctx.text((px, b[3] - 74), "View package  →", INTER_M, 12.5,
                         AMBER if hot else (168, 178, 196), alpha=a)

    note = clamp01(seg(t, 17.8, 18.5))
    if note > 0:
        ny = ctx.H - (140 if ctx.portrait else ctx.m * 0.55)
        ctx.text((x, ny), "45 published packages · from-prices confirmed in a written quote",
                 INTER, 13, MUTED, alpha=note)


def scene_products(ctx, t):
    """19.2–22.8 — the studio's own products."""
    x = ctx.m
    portrait = ctx.portrait
    hy = ctx.H * (0.12 if portrait else 0.155)
    hp = clamp01(seg(t, 19.25, 20.0))
    if hp > 0:
        ctx.text((x, hy), "OUR OWN PRODUCTS", INTER_SB, 12.5, AMBER, alpha=hp, tracking=3.6)
        ctx.text((x, hy + 30), "We run our own software.", SORA, 44 if portrait else 48, TEXT, alpha=hp)

    if portrait:
        cw, ch, gap = ctx.W - 2 * ctx.m, 272, 18
        top = ctx.H * 0.28
        boxes = [(ctx.m, top, ctx.m + cw, top + ch),
                 (ctx.m, top + ch + gap, ctx.m + cw, top + ch * 2 + gap)]
    else:
        gap, cw, ch = 26, (ctx.W - 2 * ctx.m - 26) / 2, 300
        top = ctx.H * 0.33
        boxes = [(ctx.m, top, ctx.m + cw, top + ch),
                 (ctx.m + cw + gap, top, ctx.W - ctx.m, top + ch)]

    prods = [
        ("SCRAP METAL & RECYCLING", "Scrap", "Flow", AMBER, "LIVE", GREEN,
         "The record between the weighbridge and the money — every load keeps its weights, "
         "grades, rate and stock on one ticket.",
         ["One ticket per load", "15 yard roles", "SAPS registers"],
         "scrapflowza.co.za  →"),
        ("SECURITY & 24/7 RESPONSE", "Vigil", "ora", COOL, "IN CONSTRUCTION", AMBER_DEEP,
         "One system for a whole security company — replacing a disconnected stack with a "
         "control-room view that matches the work.",
         ["17 access levels", "Control-room view", "One platform"],
         "What Vigilora will do  →"),
    ]

    for i, ((kicker, w1, w2, accent, badge, badge_col, body, facts, link), box) in enumerate(
            zip(prods, boxes)):
        p = spring(seg(t, 19.55 + i * 0.16, 20.55 + i * 0.16))
        if p <= 0:
            continue
        a = clamp01(seg(t, 19.55 + i * 0.16, 20.15 + i * 0.16))
        b = (box[0] + 56 * (1 - p), box[1], box[2] + 56 * (1 - p), box[3])
        ctx.panel(b, 22, top_alpha=0.06 * a, bot_alpha=0.012 * a, border=0.09 * a)
        # accent hairline
        sw = out_expo(seg(t, 19.9 + i * 0.16, 20.7 + i * 0.16))
        if sw > 0:
            ctx.line((b[0] + 30, b[1] + 2, b[0] + 30 + 120 * sw, b[1] + 2), accent, 2.4, alpha=0.9 * a)

        ctx.text((b[0] + 30, b[1] + 30), kicker, INTER_SB, 10.5, MUTED, alpha=a, tracking=2.2)
        bw = ctx.measure(badge, INTER_SB, 9.5, 1.6) + 26
        bx = b[2] - 30 - bw
        ctx.rrect((bx, b[1] + 26, bx + bw, b[1] + 50), 99,
                  fill=(badge_col[0], badge_col[1], badge_col[2], int(34 * a)),
                  outline=(badge_col[0], badge_col[1], badge_col[2], int(110 * a)))
        ctx.dot((bx + 13, b[1] + 38), 2.4, badge_col, alpha=a)
        ctx.text((bx + 22, b[1] + 33), badge, INTER_SB, 9.5, mix(badge_col, TEXT, 0.5), alpha=a,
                 tracking=1.6)

        wy = b[1] + 66
        ctx.text((b[0] + 30, wy), w1, SORA_B, 50, TEXT, alpha=a)
        ctx.text((b[0] + 30 + ctx.measure(w1, SORA_B, 50), wy), w2, SORA_B, 50, accent, alpha=a)

        paragraph(ctx, (b[0] + 30, wy + 74), body, INTER, 14, SOFT,
                  max_w=(b[2] - b[0] - 60), line_h=1.6, alpha=a)

        fy = b[1] + 214
        fx = b[0] + 30
        for fact in facts:
            fw = ctx.measure(fact, INTER_M, 11.5) + 24
            if fx + fw > b[2] - 30:
                break
            ctx.rrect((fx, fy, fx + fw, fy + 28), 99, fill=(255, 255, 255, int(14 * a)),
                      outline=(255, 255, 255, int(30 * a)))
            ctx.text((fx + 12, fy + 7), fact, INTER_M, 11.5, (188, 197, 213), alpha=a)
            fx += fw + 8

        ctx.text((b[0] + 30, b[3] - 38), link, INTER_M, 12, accent, alpha=a)

    # the rest of the range
    rp = clamp01(seg(t, 21.2, 21.9))
    if rp > 0 and not portrait:
        ry = ctx.H * 0.795
        ctx.text((x, ry - 30), "THE REST OF THE RANGE", INTER_SB, 10, MUTED, alpha=rp * 0.9, tracking=2.4)
        rx = x
        for name in ["PropertyFlow", "DS Connect", "ProofNest", "AI Employee", "AI Document Scanner"]:
            wname = ctx.measure(name, INTER_M, 12.5) + 26
            ctx.rrect((rx, ry, rx + wname, ry + 32), 99, fill=(255, 255, 255, int(12 * rp)),
                      outline=(255, 255, 255, int(26 * rp)))
            ctx.text((rx + 13, ry + 8), name, INTER_M, 12.5, (188, 197, 213), alpha=rp)
            rx += wname + 9

    foot = clamp01(seg(t, 21.9, 22.6))
    if foot > 0:
        ctx.text((x, ctx.H - ctx.m * 0.6),
                 "Built, run and maintained by the same team that builds yours.",
                 INTER, 13, MUTED, alpha=foot)
        ctx.text((ctx.W - ctx.m, ctx.H - ctx.m * 0.6), "dsdigitalia.com/software",
                 INTER_M, 12, AMBER, anchor="ra", alpha=foot)


def scene_cta(ctx, t):
    """22.8–26.0 — call to action + sign-off."""
    x = ctx.m
    portrait = ctx.portrait
    top = ctx.H * (0.20 if portrait else 0.24)
    s1, s2 = (74, 90) if portrait else (54, 66)

    # impact flash
    fl = 1 - clamp01(seg(t, 22.82, 23.16))
    if fl > 0:
        ctx.img.alpha_composite(Image.new("RGBA", ctx.img.size, (255, 214, 130, int(70 * fl))))

    kp = clamp01(seg(t, 22.95, 23.5))
    if kp > 0:
        ctx.text((x, top - 44), "NEXT STEP", INTER_SB, 12.5, AMBER, alpha=kp, tracking=3.6)

    asc = ctx.font(SORA, s1).getmetrics()[0] / ctx.S
    base1 = top + asc
    base2 = base1 + s1 * 1.12
    base3 = base2 + s1 * 1.30

    rise_words(ctx, (x, base1), ["Tell", "us", "what's"], SORA, s1, TEXT,
               seg(t, 23.0, 23.8), stagger=0.07, dy=26, anchor="ls")
    p_serif = clamp01(seg(t, 23.15, 23.95) / 0.55)
    ctx.text((x - 3, base2 + 30 * (1 - out_cubic(p_serif))), "slowing", SERIF_I, s2, AMBER,
             alpha=p_serif, anchor="ls")
    rise_words(ctx, (x + ctx.measure("slowing", SERIF_I, s2) + 14, base2),
               ["your", "business"], SORA, s1, TEXT, seg(t, 23.28, 24.05), stagger=0.07,
               dy=26, anchor="ls")
    rise_words(ctx, (x, base3), ["down."], SORA, s1, TEXT, seg(t, 23.42, 24.15), dy=26, anchor="ls")

    sp = clamp01(seg(t, 23.95, 24.6))
    if sp > 0:
        ctx.text((x, base3 + 44), "A short conversation with a developer — not a sales script.",
                 INTER, 16, SOFT, alpha=sp)

    cp = clamp01(seg(t, 24.15, 24.85))
    if cp > 0:
        cy = base3 + 104
        ctx.text((x, cy), "dsdigitalia.com", SORA, 32, AMBER, alpha=cp)
        w1 = ctx.measure("dsdigitalia.com", SORA, 32)
        ctx.dot((x + w1 + 22, cy + 19), 3.2, MUTED, alpha=cp * 0.8)
        ctx.text((x + w1 + 40, cy + 4), "+27 68 624 1493", SORA, 32, TEXT, alpha=cp)

    tp = clamp01(seg(t, 24.55, 25.2))
    if tp > 0:
        ty = base3 + 168
        tx = x
        for i, txs in enumerate(["Fixed-fee first steps", "You own the code", "NDA on request"]):
            a = clamp01((tp - i * 0.1) / 0.5)
            ctx.dot((tx + 4, ty + 8), 3, AMBER, alpha=a)
            ctx.text((tx + 15, ty), txs, INTER, 12.5, MUTED, alpha=a)
            tx += ctx.measure(txs, INTER, 12.5) + 30

        wa = clamp01(seg(t, 24.8, 25.4))
        if wa > 0:
            label = "WhatsApp  +27 68 624 1493"
            lw = ctx.measure(label, INTER_SB, 13) + 34
            ctx.rrect((x, ty + 46, x + lw, ty + 84), 99,
                      fill=(255, 197, 61, int(235 * wa)), outline=(255, 255, 255, int(60 * wa)))
            ctx.text((x + 17, ty + 55), label, INTER_SB, 13, (24, 17, 5), alpha=wa)

    # right-hand panel — how an engagement starts
    if not portrait:
        px0, px1 = ctx.W * 0.615, ctx.W - ctx.m
        py0, py1 = ctx.H * 0.235, ctx.H * 0.70
        pa = clamp01(seg(t, 23.5, 24.3))
        if pa > 0:
            ctx.panel((px0, py0, px1, py1), 22, top_alpha=0.06 * pa, bot_alpha=0.012 * pa,
                      border=0.10 * pa)
            ctx.text((px0 + 34, py0 + 34), "HOW IT STARTS", INTER_SB, 10.5, AMBER,
                     alpha=pa, tracking=2.6)
            steps = [
                ("01", "Message or WhatsApp", "Tell us what is slowing the business down."),
                ("02", "Fixed-fee assessment", "Priced up front, so you judge us on evidence."),
                ("03", "Written scope, then build", "Deliverables, timeline and price on paper."),
            ]
            sy = py0 + 76
            for i, (num, title, body) in enumerate(steps):
                aa = clamp01(seg(t, 23.7 + i * 0.16, 24.4 + i * 0.16))
                ctx.text((px0 + 34, sy), num, INTER_SB, 11, AMBER, alpha=aa, tracking=2)
                ctx.text((px0 + 34, sy + 22), title, SORA, 19, TEXT, alpha=aa)
                ctx.text((px0 + 34, sy + 50), body, INTER, 12.5, MUTED, alpha=aa)
                if i < 2:
                    ctx.line((px0 + 34, sy + 84, px1 - 34, sy + 84), (255, 255, 255), 1, alpha=0.07 * aa)
                sy += 96
            ctx.line((px0 + 34, py1 - 58, px1 - 34, py1 - 58), (255, 255, 255), 1, alpha=0.08 * pa)
            ctx.text((px0 + 34, py1 - 40), "You own the code. Every time.", INTER_M, 12.5,
                     AMBER, alpha=pa)

    # sign-off wordmark
    lp = clamp01(seg(t, 24.9, 25.7))
    if lp > 0:
        ly = ctx.H - ctx.m * 0.8
        mark = 38
        ctx.rrect((x, ly - mark / 2, x + mark, ly + mark / 2), mark * 0.3,
                  fill=(AMBER[0], AMBER[1], AMBER[2], int(255 * lp)))
        ctx.text((x + mark / 2, ly + 1), "DS", SORA_B, 13, (10, 14, 23), anchor="mm",
                 alpha=lp, tracking=-0.8)
        ctx.text((x + mark + 16, ly - 8), "DS DIGITAL", SORA, 15, TEXT, alpha=lp, tracking=4)
        rp = out_expo(seg(t, 25.0, 25.9))
        if rp > 0:
            ctx.line((x + mark + 16, ly + 14, x + mark + 16 + 140 * rp, ly + 14), AMBER, 1.4,
                     alpha=0.7 * lp)
        ctx.text((ctx.W - ctx.m, ly - 5), "SOFTWARE STUDIO · JOHANNESBURG", INTER_M, 11,
                 MUTED, anchor="ra", alpha=lp, tracking=2.6)


def portrait_bar(ctx, t):
    """Persistent lower third for 9:16 cuts."""
    if not ctx.portrait:
        return
    a = clamp01(seg(t, 3.2, 4.0))
    if a <= 0:
        return
    y = ctx.H - 86
    x = ctx.m
    ctx.line((x, y - 34, ctx.W - ctx.m, y - 34), (255, 255, 255), 1, alpha=0.08 * a)
    mark = 30
    ctx.rrect((x, y - mark / 2, x + mark, y + mark / 2), mark * 0.3,
              fill=(AMBER[0], AMBER[1], AMBER[2], int(255 * a)))
    ctx.text((x + mark / 2, y + 1), "DS", SORA_B, 11, (10, 14, 23), anchor="mm", alpha=a,
             tracking=-0.6)
    ctx.text((x + mark + 12, y - 7), "DS DIGITAL", SORA, 13, TEXT, alpha=a, tracking=3.4)
    ctx.text((ctx.W - ctx.m, y - 5), "dsdigitalia.com", INTER_M, 12, AMBER, anchor="ra",
             alpha=a, tracking=0.4)


SCENES = [
    (S1, S2, scene_brand),
    (S2, S3, scene_headline),
    (S3, S4, scene_pillars),
    (S4, S5, scene_stats),
    (S5, S6, scene_pricing),
    (S6, S7, scene_products),
    (S7, END, scene_cta),
]

# transition flashes (scene boundaries, 4 frames)
BOUNDARIES = [S2, S3, S4, S5, S6, S7]


def render_frame(t, bg, W, H, S, portrait, gimg):
    # scenes draw onto a transparent layer so every alpha value actually blends
    layer = Image.new("RGBA", bg.size, (0, 0, 0, 0))
    ctx = Ctx(layer, ImageDraw.Draw(layer), S, W, H, portrait)

    active = None
    for a, b, fn in SCENES:
        if a <= t < b or (fn is scene_cta and t >= a):
            fn(ctx, t)
            active = fn
            break
    if active is not scene_cta:
        portrait_bar(ctx, t)

    img = Image.alpha_composite(bg, layer)

    # soft warm flash across scene cuts
    for bt in BOUNDARIES:
        d = abs(t - bt)
        if d < 0.14:
            k = 1 - d / 0.14
            img.alpha_composite(Image.new("RGBA", img.size, (255, 236, 198, int(24 * k ** 2))))

    img.alpha_composite(gimg)
    return img.convert("RGB")


def render_still(t, mode="16x9", path=None, S=2):
    W, H = (1920, 1080) if mode == "16x9" else (1080, 1920)
    portrait = mode == "9x16"
    bg = make_background(W, H, S, portrait).convert("RGBA")
    gimg = grain(W, H, S)
    img = render_frame(t, bg, W, H, S, portrait, gimg)
    if S != 1:
        img = img.resize((W, H), Image.BICUBIC)
    path = path or os.path.join(OUT, f"still-{mode}-{t:.2f}.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(path)
    return path


SFX_EVENTS = [
    (0.00, "whoosh-big.mp3", 0.55),
    (0.45, "sparkle.mp3", 0.30),
    (3.00, "transition-snap.mp3", 0.42),
    (5.55, "sparkle.mp3", 0.22),
    (7.40, "swoosh-quick.mp3", 0.42),
    (7.90, "pop.mp3", 0.24),
    (8.05, "pop.mp3", 0.22),
    (8.20, "pop.mp3", 0.20),
    (11.40, "transition-soft.mp3", 0.34),
    (11.70, "keyboard.mp3", 0.16),
    (15.40, "whoosh-fast.mp3", 0.38),
    (15.95, "pop.mp3", 0.22),
    (16.10, "pop.mp3", 0.20),
    (16.25, "pop.mp3", 0.18),
    (19.20, "swoosh-quick.mp3", 0.40),
    (22.30, "riser-cine.mp3", 0.42),
    (22.80, "impact-cine.mp3", 0.55),
    (23.35, "sparkle.mp3", 0.26),
    (24.10, "click-camera.mp3", 0.22),
]


def build_audio(path):
    """Mix the SFX cue sheet into one track.

    Every cue is delayed, padded to the full duration and then summed, so the
    mix gain stays constant for the whole film (amix renormalises by input
    count otherwise, which makes levels drift as cues finish).
    """
    pad = int(DURATION * 48000)
    inputs, filters, labels = [], [], []
    for i, (at, name, vol) in enumerate(SFX_EVENTS):
        inputs += ["-i", os.path.join(SFX, name)]
        ms = int(at * 1000)
        filters.append(
            f"[{i}:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
            f"adelay={ms}|{ms},volume={vol},apad=pad_len={pad}[a{i}]"
        )
        labels.append(f"[a{i}]")
    fc = (";".join(filters) + ";" + "".join(labels) +
          f"amix=inputs={len(SFX_EVENTS)}:duration=longest,"
          f"volume={len(SFX_EVENTS)},alimiter=limit=0.95[out]")
    cmd = [FFMPEG, "-y", *inputs, "-filter_complex", fc, "-map", "[out]",
           "-t", str(DURATION), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", path]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("audio mix failed:\n" + r.stderr[-1500:])
    return path


def render_video(mode="16x9", S=2, limit=None):
    W, H = (1920, 1080) if mode == "16x9" else (1080, 1920)
    portrait = mode == "9x16"
    os.makedirs(OUT, exist_ok=True)
    bg = make_background(W, H, S, portrait).convert("RGBA")
    gimg = grain(W, H, S)

    total = int(round(DURATION * FPS))
    if limit:
        total = min(total, limit)
    mute_path = os.path.join(OUT, f"_mute-{mode}.mp4")
    final = os.path.join(OUT, f"ds-digital-ad-{mode}.mp4")

    cmd = [FFMPEG, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "medium", "-tune", "animation", "-crf", "18",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", mute_path]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)

    for f in range(total):
        t = f / FPS
        img = render_frame(t, bg, W, H, S, portrait, gimg)
        if S != 1:
            img = img.resize((W, H), Image.BICUBIC)
        proc.stdin.write(img.tobytes())
        if f % 60 == 0:
            print(f"  {mode} frame {f}/{total} ({t:4.1f}s)", flush=True)
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        raise SystemExit("ffmpeg video encode failed")

    audio = build_audio(os.path.join(OUT, f"_audio-{mode}.m4a"))
    subprocess.run([FFMPEG, "-y", "-i", mute_path, "-i", audio, "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "192k", "-shortest", "-movflags", "+faststart", final],
                   check=True, capture_output=True)
    print("wrote", final)
    return final


if __name__ == "__main__":
    random.seed(7)
    args = sys.argv[1:]
    if not args or args[0] == "still":
        t = float(args[1]) if len(args) > 1 else 1.4
        mode = args[2] if len(args) > 2 else "16x9"
        print(render_still(t, mode))
    elif args[0] == "render":
        mode = args[1] if len(args) > 1 else "16x9"
        S = int(args[2]) if len(args) > 2 else 2
        print(render_video(mode, S))
    elif args[0] == "stills":
        for t in [0.6, 1.8, 4.6, 6.2, 8.6, 12.6, 14.0, 17.0, 18.4, 20.6, 24.2, 25.6]:
            render_still(t, "16x9")
        print("stills written to", OUT)
