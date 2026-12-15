"""The Howlz face print (0.2.0): the flat artwork that is laid on the 3D box by tools/render_pedal.py.

    python tools/face_paint.py            writes tools/chassis/face.png (the texture)

Brushed aluminium with a black screen print, after the real pedal's layout (briefs/Howlz-ref, never shipped):
- a black frame with screw rosettes in the corners and a banner at the top; the Greasy.wtf mark sits in the banner,
  where the maker's name sits on the real box (knocked out of the black, so the metal shows through);
- the feedback LED column on the left with its scale line, a column of engraved waves that swell toward the bottom;
- a black centre strip with the MOMENT and DRY toggles, a RANGE panel (GAIN ring, ONSET cap) and a TYPE panel;
- HOWLZ in tall condensed poster letters on a rising ribbon between engraved wave bands;
- a black foot: our spin, a wolf howling at the full moon engraved on the left, the footswitch's ring, a tilted
  plate on the right.
Everything is drawn from code with fixed seeds. Nothing is traced or copied. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

K = 5                                                # texture pixels per face unit
FONT_BLOCK = os.path.join(HERE, "fonts", "ArchivoBlack-Regular.ttf")
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")

ALU = (192, 194, 196)                                # the brushed top (the 3D box uses the same colour)
INK = (16, 16, 18)


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def value_noise(w, h, cell, rng, sx=1.0):
    cw = max(1, int(cell * sx))
    small = rng.random((h // cell + 3, w // cw + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cw, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cw, cell, cw + w, cell + h)), np.float32) / 255.0


def P(pts):
    return [(x * K, y * K) for x, y in pts]


def B(box):
    return [v * K for v in box]


def font(path, size):
    return ImageFont.truetype(path, int(round(size * K)))


# ----------------------------------------------------------------------------------------------------------------
# The ink mask: 255 = black print, 0 = bare metal. Drawn in order, so a knock-out is drawn with 0 after the black.
# ----------------------------------------------------------------------------------------------------------------
class Ink:
    def __init__(self):
        self.m = Image.new("L", (G.FW * K, G.FH * K), 0)
        self.d = ImageDraw.Draw(self.m)

    def line(self, pts, w=1.0, v=255):
        self.d.line(P(pts), fill=v, width=max(1, int(round(w * K))), joint="curve")

    def poly(self, pts, v=255):
        self.d.polygon(P(pts), fill=v)

    def rect(self, box, v=255, r=0.0, outline=None, w=1.0):
        if outline is not None:
            self.d.rounded_rectangle(B(box), radius=r * K, outline=outline, width=max(1, int(round(w * K))))
        else:
            self.d.rounded_rectangle(B(box), radius=r * K, fill=v)

    def disc(self, cx, cy, r, v=255):
        self.d.ellipse(B([cx - r, cy - r, cx + r, cy + r]), fill=v)

    def ring(self, cx, cy, r, w, v=255):
        self.d.ellipse(B([cx - r, cy - r, cx + r, cy + r]), outline=v, width=max(1, int(round(w * K))))

    def text(self, xy, s, size, v=255, path=FONT_SEMI, anchor="mm", track=0.0, sx=1.0, rot=0.0):
        """Text centred on xy (face units); sx squeezes it sideways, rot turns it (degrees, anticlockwise)."""
        fnt = font(path, size)
        probe = ImageDraw.Draw(Image.new("L", (4, 4)))
        ws = [probe.textlength(ch, font=fnt) for ch in s]
        total = sum(ws) + track * K * (len(s) - 1)
        asc, desc = fnt.getmetrics()
        t = Image.new("L", (int(total) + 8 * K, asc + desc + 4 * K), 0)
        td = ImageDraw.Draw(t)
        x = 4 * K
        for ch, w_ in zip(s, ws):
            td.text((x, 2 * K), ch, font=fnt, fill=255)
            x += w_ + track * K
        bb = t.getbbox()
        if bb is None:
            return
        t = t.crop(bb)
        if sx != 1.0:
            t = t.resize((max(1, int(t.width * sx)), t.height), Image.LANCZOS)
        if rot:
            t = t.rotate(rot, Image.BICUBIC, expand=True)
        px_, py_ = xy[0] * K, xy[1] * K
        ox = px_ - t.width / 2 if anchor[0] == "m" else (px_ - t.width if anchor[0] == "r" else px_)
        oy = py_ - t.height / 2
        solid = Image.new("L", t.size, v)
        self.m.paste(solid, (int(round(ox)), int(round(oy))), t)


def wave(x0, x1, y, amp, period, phase=0.0, n=None, tilt=0.0):
    n = n or max(8, int((x1 - x0) / 1.2))
    return [(x0 + (x1 - x0) * i / n, y + tilt * (x0 + (x1 - x0) * i / n - x0) + amp * math.sin(phase + 2 * math.pi * (x1 - x0) * i / n / period))
            for i in range(n + 1)]


# ----------------------------------------------------------------------------------------------------------------
# Parts of the print
# ----------------------------------------------------------------------------------------------------------------
def frame_and_corners(ink):
    # the outer frame: a heavy line and a hairline inside it
    ink.rect([6, 6, G.FW - 6, G.FH - 6], r=18, outline=255, w=3.2)
    ink.rect([11, 11, G.FW - 11, G.FH - 11], r=14, outline=255, w=0.9)
    for (sx, sy) in G.SCREWS:
        # a rosette: black disc, a hairline ring of metal, scroll strokes running along the frame
        ink.disc(sx, sy, 17)
        ink.ring(sx, sy, 13.2, 0.9, v=0)
        dx = 1 if sx < G.FW / 2 else -1
        dy = 1 if sy < G.FH / 2 else -1
        for k_, ln in ((0, 22), (1, 15)):
            off = 3.2 * k_
            ink.line([(sx + dx * 17, sy + dy * (2 + off)), (sx + dx * (17 + ln), sy + dy * (5 + off)), (sx + dx * (20 + ln), sy + dy * (11 + off))], w=1.3)
            ink.line([(sx + dx * (2 + off), sy + dy * 17), (sx + dx * (5 + off), sy + dy * (17 + ln)), (sx + dx * (11 + off), sy + dy * (20 + ln))], w=1.3)


def banner(ink):
    """The top banner: a black plate with clipped corners; the mark is knocked out of it; fine rays either side."""
    x0, x1, y0, y1 = 66, 274, 8, 52
    ink.poly([(x0, y0), (x1, y0), (x1 - 12, y1), (x0 + 12, y1)])
    ink.line([(x0 + 4, y0 + 3), (x1 - 4, y0 + 3), (x1 - 14, y1 - 3), (x0 + 14, y1 - 3), (x0 + 4, y0 + 3)], w=0.7, v=0)
    mw = 104
    mh = mw / gc_mark.ASPECT
    m = gc_mark.mask(int(mw * K))
    ink.m.paste(Image.new("L", m.size, 0), (int((170 - mw / 2) * K), int((30 - mh / 2) * K)), m)
    for side in (-1, 1):
        cx = 170 + side * 76
        for i in range(9):
            a = math.radians(-60 + 15 * i)
            ink.line([(cx + side * 3 * math.cos(a), 30 + 3 * math.sin(a)), (cx + side * 22 * math.cos(a), 30 + 18 * math.sin(a))], w=0.7, v=0)


def feedback_column(ink):
    x = 58
    ink.line([(x, 62), (x, 312)], w=1.0)
    ink.poly([(x - 3.4, 64), (x + 3.4, 64), (x, 56)])
    ink.poly([(x - 3.4, 310), (x + 3.4, 310), (x, 318)])
    for i, (lx, ly) in enumerate(G.LEDS):
        ink.line([(x - 4, ly), (x + 4, ly)], w=0.8)
    ink.poly([(x - 2, 194), (x - 9, 189), (x - 9, 199)])
    ink.text((19, 196), "FEEDBACK", 12.5, path=FONT_BLOCK, rot=90, track=0.9)


def wave_column(ink):
    """Engraved waves stacked between the scale and the centre strip: tight and shallow at the top, wide below."""
    x0, x1 = 68, 130
    y = 56.0
    i = 0
    while y < 304:
        t = (y - 56) / 248.0
        amp = 0.8 + 3.4 * t
        per = 5.0 + 9.0 * t
        ink.line(wave(x0, x1, y, amp, per, phase=i * 0.7), w=1.25)
        y += 4.6 + 4.4 * t
        i += 1


def centre_strip(ink):
    x0, x1 = 136, 198
    ink.rect([x0, 56, x1, 308], r=2)
    for name, (tx, ty), hy in (("MOMENT", G.TOGGLES["Momentary"], 78), ("DRY", G.TOGGLES["Dry"], 191)):
        # the header: a metal plate with black letters
        if name == "MOMENT":
            ink.rect([x0 + 5, hy - 18, x1 - 5, hy + 18], v=0, r=2)
            ink.rect([x0 + 7.5, hy - 15.5, x1 - 7.5, hy + 15.5], r=1.5, outline=255, w=0.9)
            ink.text((tx, hy - 7), "MOMEN", 13, path=FONT_BLOCK, track=0.4, sx=0.86)
            ink.text((tx, hy + 8), "TARY", 13, path=FONT_BLOCK, track=0.4, sx=0.86)
        else:
            ink.rect([x0 + 5, hy - 11, x1 - 5, hy + 11], v=0, r=2)
            ink.text((tx, hy), "DRY", 14, path=FONT_BLOCK, track=1.0)
        ink.text((tx, ty - 38), "ON", 14, v=0, track=0.6)
        ink.text((tx, ty + 33), "OFF", 14, v=0, track=0.6)
        ink.ring(tx, ty, 15.5, 0.8, v=0)
    # stripes down the strip's edges
    for xx in (x0 + 2.5, x1 - 2.5):
        ink.line([(xx, 104), (xx, 176)], w=0.6, v=0)
        ink.line([(xx, 214), (xx, 296)], w=0.6, v=0)


def range_panel(ink):
    cx, cy = G.RANGE
    # hatched slant above, the black RANGE band
    ink.poly([(202, 62), (330, 62), (330, 82), (202, 82)])
    ink.text((266, 72), "RANGE", 15, v=0, path=FONT_BLOCK, track=1.4)
    # GAIN: the outer ring (icon: a ring with its outer edge bold), upper left. ONSET: the cap, lower right.
    ink.text((215, 90), "GAIN", 14, track=0.6, anchor="lm")
    ink.ring(207, 90, 5.2, 1.6)
    ink.disc(207, 90, 1.6)
    ink.text((280, 170), "ONSET", 14, track=0.6, anchor="rm")
    ink.ring(289, 170, 5.2, 0.8)
    ink.disc(289, 170, 3.0)
    # range ticks round the ring, 300 degrees
    for i in range(11):
        a = math.radians(-150 + 30 * i)
        r0, r1 = G.KNOB_R + 4, G.KNOB_R + (9 if i in (0, 10) else 6.5)
        ink.line([(cx + r0 * math.sin(a), cy - r0 * math.cos(a)), (cx + r1 * math.sin(a), cy - r1 * math.cos(a))], w=1.1)


TYPE_POS = [("SUB", -150), ("1ST", -100), ("2ND", -50), ("3RD", 0), ("5TH", 50), ("NAT\nLOW", 100), ("NAT HI", 150)]


def type_panel(ink):
    cx, cy = G.TYPE
    ink.poly([(202, 186), (330, 180), (330, 200), (202, 206)])
    ink.text((266, 193), "TYPE", 15, v=0, path=FONT_BLOCK, track=1.4, rot=2.7)
    for name, deg in TYPE_POS:
        a = math.radians(deg)
        r = G.KNOB_R + (21 if deg in (-50, 50) else 18)
        x, y = cx + r * math.sin(a), cy - r * math.cos(a)
        if deg == 100:
            x, y = x + 4, y - 2
            ink.text((x, y - 7.5), "NAT", 13.5, track=0.3)
            ink.text((x, y + 7.5), "LOW", 13.5, track=0.3)
            continue
        if deg == 150:
            x += 6
        if deg == -150:
            x -= 4
        ink.text((x, y), name, 13.5, track=0.3)
        r0, r1 = G.KNOB_R + 3.5, G.KNOB_R + 7.5
        ink.disc(cx + (r0 + 2) * math.sin(a), cy - (r0 + 2) * math.cos(a), 1.3)


def wordmark(ink):
    """HOWLZ: tall condensed poster letters on a ribbon that rises to the right, wave bands above and below."""
    slope = -0.05                                     # the ribbon's rise (face units of y per unit of x)
    y_top0, y_bot0 = 343.0, 462.0                     # at x = 20
    # wave bands: above the letters and below them, the ribbon's edges
    for k_ in range(2):
        ink.line(wave(14, 326, y_top0 - 14 - 4.2 * k_, 1.6 + 0.5 * k_, 18 + 3 * k_, phase=k_, tilt=slope), w=0.9)
        ink.line(wave(14, 326, y_bot0 + 8 + 4.2 * k_, 1.6 + 0.5 * k_, 18 + 3 * k_, phase=2 + k_, tilt=slope), w=0.9)
    ink.line([(14, y_top0 - 6 + slope * -6), (326, y_top0 - 6 + slope * 306)], w=1.6)
    ink.line([(14, y_bot0 + 2 + slope * -6), (326, y_bot0 + 2 + slope * 306)], w=1.6)
    # the letters: Archivo Black, squeezed to a poster condensed, then sheared up the ribbon
    fnt = font(FONT_BLOCK, 120)
    word = "HOWLZ"
    probe = ImageDraw.Draw(Image.new("L", (4, 4)))
    glyphs = []
    for ch in word:
        t = Image.new("L", (int(probe.textlength(ch, font=fnt)) + 40 * K, int(160 * K)), 0)
        ImageDraw.Draw(t).text((20 * K, 10 * K), ch, font=fnt, fill=255)
        t = t.crop(t.getbbox())
        glyphs.append(t)
    letter_h = (y_bot0 - y_top0 - 6) * K
    sq = 0.50
    gap = 7 * K
    scaled = [g.resize((max(1, int(g.width * letter_h / g.height * sq)), int(letter_h)), Image.LANCZOS) for g in glyphs]
    total = sum(s.width for s in scaled) + gap * (len(scaled) - 1)
    room = 292 * K
    if total > room:                                  # condense further rather than run off the box
        f = (room - gap * (len(scaled) - 1)) / (total - gap * (len(scaled) - 1))
        scaled = [s.resize((max(1, int(s.width * f)), s.height), Image.LANCZOS) for s in scaled]
        total = sum(s.width for s in scaled) + gap * (len(scaled) - 1)
    strip = Image.new("L", (int(total), int(letter_h)), 0)
    x = 0
    for s in scaled:
        strip.paste(s, (x, 0))
        x += s.width + gap
    x0 = (G.FW * K - total) / 2
    pad = int(abs(slope) * total) + 4
    sheared = strip.transform((strip.width, strip.height + pad), Image.AFFINE, (1, 0, 0, -slope, 1, -pad), Image.BICUBIC)
    # sheared row r at column c comes from strip row r - pad - slope*c: the letters climb to the right
    ytop = (y_top0 + slope * (x0 / K - 20)) * K + 3 * K - pad
    ink.m.paste(Image.new("L", sheared.size, 255), (int(x0), int(ytop)), sheared)



WOLF = [(0.05, 0.98), (0.10, 0.82), (0.03, 0.70), (0.06, 0.66), (0.14, 0.74), (0.22, 0.82), (0.25, 0.62), (0.32, 0.46),
        (0.42, 0.37), (0.50, 0.27), (0.55, 0.14), (0.57, 0.02), (0.62, 0.10), (0.69, 0.06), (0.86, 0.00), (0.85, 0.06),
        (0.72, 0.16), (0.67, 0.25), (0.63, 0.37), (0.60, 0.52), (0.63, 0.72), (0.66, 0.98), (0.55, 0.98), (0.52, 0.76),
        (0.47, 0.80), (0.44, 0.98), (0.20, 0.98)]


def foot(ink):
    """The black foot: wolf and moon on the left, the switch ring, the tilted plate on the right, the ENGAGE strip."""
    fx, fy = G.FS
    ink.poly([(12, 488), (110, 492), (126, 478), (218, 478), (234, 470), (328, 462), (328, 583), (12, 583)])
    # the engraving: a full moon in fine hatching, a ridge, the wolf on it
    mx, my, mr = 68, 528, 33
    ink.disc(mx, my, mr, v=0)
    for i in range(-int(mr), int(mr) + 1, 3):
        hw = math.sqrt(max(0.0, mr * mr - i * i))
        shade = (i + mr) / (2 * mr)
        if shade > 0.55:
            ink.line([(mx - hw, my + i), (mx - hw + hw * 2 * (shade - 0.55) * 1.4, my + i)], w=0.8)
    for cx_, cy_, rr in ((52, 516, 5), (86, 540, 4), (84, 512, 3), (56, 542, 2.6)):
        ink.ring(cx_, cy_, rr, 0.7)
    ink.poly([(14, 560), (34, 550), (60, 553), (96, 542), (124, 552), (130, 583), (14, 583)])
    wx, wy, ww, wh = 52, 496, 38, 56
    ink.poly([(wx + u * ww, wy + v * wh) for u, v in WOLF])
    for i in range(6):
        a = math.radians(-70 + 9 * i)
        ink.line([(wx + 0.86 * ww + 4 * math.cos(a), wy + 4 * math.sin(a)), (wx + 0.86 * ww + 12 * math.cos(a), wy + 12 * math.sin(a))], w=0.8, v=0)
    # the footswitch sits in a metal ring
    ink.disc(fx, fy, 41, v=0)
    ink.ring(fx, fy, 41, 1.6)
    ink.ring(fx, fy, 37, 0.7)
    # the tilted plate: three lines of ours
    plate = Image.new("L", (int(98 * K), int(70 * K)), 0)
    pd = ImageDraw.Draw(plate)
    pd.rounded_rectangle([1 * K, 1 * K, 97 * K, 69 * K], radius=3 * K, outline=255, width=int(1.4 * K))
    pd.rounded_rectangle([4 * K, 4 * K, 94 * K, 66 * K], radius=2 * K, outline=255, width=int(0.6 * K))
    for i, t in enumerate(("STACK", "FEEDBACK", "HOWLER")):
        f = font(FONT_BLOCK, 14.5)
        tw = pd.textlength(t, font=f)
        sx_ = min(1.0, 80 * K / tw)
        g = Image.new("L", (int(tw) + 4, int(22 * K)), 0)
        ImageDraw.Draw(g).text((2, 0), t, font=f, fill=255)
        g = g.crop(g.getbbox())
        g = g.resize((int(g.width * sx_), g.height), Image.LANCZOS)
        plate.paste(255, (int((98 * K - g.width) / 2), int((11 + 18 * i) * K)), g)
    plate = plate.rotate(9, Image.BICUBIC, expand=True)
    ink.m.paste(Image.new("L", plate.size, 0), (int(276 * K - plate.width / 2), int(503 * K - plate.height / 2)), plate)
    # the strip under the switch
    ink.rect([128, 561, 216, 579], v=0, r=2)
    ink.text((172, 570), "ENGAGE", 13.5, path=FONT_BLOCK, track=1.6)
    # scroll strokes either side of the switch ring
    for side in (-1, 1):
        ink.line([(fx + side * 44, fy - 22), (fx + side * 54, fy - 34), (fx + side * 62, fy - 32)], w=0.9, v=0)
        ink.line([(fx + side * 45, fy + 20), (fx + side * 52, fy + 34)], w=0.9, v=0)


def side_labels(ink):
    ink.text((14.5, G.JACK_V - 6), "OUT", 11, path=FONT_BLOCK, rot=90, track=0.6)
    ink.text((G.FW - 14.5, G.JACK_V + 30), "IN", 11, path=FONT_BLOCK, rot=-90, track=0.6)


# ----------------------------------------------------------------------------------------------------------------
# The metal
# ----------------------------------------------------------------------------------------------------------------
def brushed(w, h):
    """Brushed aluminium: fine streaks that sweep in long curves (the top is brushed in swirls), a soft sheen."""
    rng = np.random.default_rng(5)
    streak = value_noise(w, h, max(1, int(0.35 * K)), rng, sx=90.0) - 0.5
    streak2 = value_noise(w, h, max(1, int(1.2 * K)), rng, sx=40.0) - 0.5
    disp = (value_noise(w, h, 90 * K, rng) - 0.5) * 36 * K
    yy, xx = np.mgrid[0:h, 0:w]
    ys = np.clip(yy + disp.astype(np.int32), 0, h - 1)
    s = streak[ys, xx] * 1.0 + streak2[ys, xx] * 0.6
    cloud = value_noise(w, h, 55 * K, rng) - 0.5
    v = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    lum = 1.0 + 0.10 * s + 0.06 * cloud - 0.04 * v
    return np.array(ALU, np.float32)[None, None, :] * lum[..., None]


def paint():
    """The whole top face as an RGB image, FW*K x FH*K."""
    w, h = G.FW * K, G.FH * K
    metal = brushed(w, h)
    ink = Ink()
    frame_and_corners(ink)
    feedback_column(ink)
    wave_column(ink)
    wordmark(ink)
    banner(ink)
    centre_strip(ink)
    range_panel(ink)
    type_panel(ink)
    foot(ink)
    side_labels(ink)
    m = np.asarray(ink.m.filter(ImageFilter.GaussianBlur(0.18 * K)), np.float32)[..., None] / 255.0
    rng = np.random.default_rng(9)
    black = np.array(INK, np.float32)[None, None, :] * (0.9 + 0.2 * value_noise(w, h, 9 * K, rng))[..., None]
    col = metal * (1 - m) + black * m
    return Image.fromarray(np.clip(col, 0, 255).astype(np.uint8), "RGB")


if __name__ == "__main__":
    out_dir = os.path.join(HERE, "chassis")
    os.makedirs(out_dir, exist_ok=True)
    im = paint()
    im.save(os.path.join(out_dir, "face.png"), optimize=True)
    print("face_paint: %dx%d -> %s" % (im.width, im.height, os.path.join(out_dir, "face.png")))
