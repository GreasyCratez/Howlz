#!/usr/bin/env python3
"""Howlz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The first screen is split between the pedal (left, upright, about 470 x 612 px) and its OUTBOARD panel (right).

The face is ours, not a copy of any pedal: a box covered in dark brown amp tolex, a thin cream piping round the edge,
cream print, one warm accent (valve-glow amber). Two cream bakelite knobs at the top (GAIN, ONSET), a dark selector
under GAIN for TYPE with its seven positions printed round it, two mini toggles (DRY, MOMENT) under ONSET, an amber
status LED in a chrome bezel and one round chrome footswitch (ENGAGE). A strip of dark grille cloth carries the
wordmark, "howlz", whose o is a speaker cone with an amber dust cap. A short arc of printed lamps under ONSET, dim at the
centre of the box and brighter outwards, hints at the howl blooming in (decoration only). The crate mark sits beside
the footswitch.

Tabs (function keys; PEDAL has two sub-tabs that show the same screen with different Q-Link banks):
  PEDAL     the face. Q-Link banks in columns: A Gain / Type, B Onset / Dry / Momentary, C the footswitch Engage.
  OUTBOARD  (second press of PEDAL) the panel of our extras, in columns: A Track / Root / Scale / Octave,
            B Sync / Hang / Sway / Sens, C Drive / Tone / Width / Level.
  BENT      the circuit-bent DSP board (tools/bent_board.py, shared by the family; tools/bent_spec.py).

One layout table drives both the TUI.json and the preview renders, so the previews show exactly the geometry the MPC
gets (text is approximate: the MPC draws value labels in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""

import argparse
import json
import math
import os
import shutil
import sys
import tempfile

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402  (registers Howlz's tweed mask and wolf mascot)

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")
FONT_ARCHIVO = os.path.join(HERE, "fonts", "ArchivoBlack-Regular.ttf")


def _font_shim():
    """bent_board.py draws its board text in Windows' Bahnschrift and Consolas (the family is built on Windows). Away
    from Windows those files are missing, so point the board at stand-ins from tools/fonts and the system: the BENT page
    then renders anywhere, and on Windows nothing changes."""
    if os.path.isfile(os.path.join(bent_board.SYS_FONTS, "bahnschrift.ttf")):
        return
    mono = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
    monob = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
    sub = {"bahnschrift.ttf": FONT_SEMI, "consola.ttf": mono if os.path.isfile(mono) else FONT_MED,
           "consolab.ttf": monob if os.path.isfile(monob) else FONT_SEMI}
    d = tempfile.mkdtemp(prefix="howlz_fonts_")
    for name, src in sub.items():
        shutil.copyfile(src, os.path.join(d, name))
    bent_board.SYS_FONTS = d


_font_shim()


# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/howl_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Gain", "Onset", "Type", "Dry", "Momentary", "Engage", "Track", "Root", "Scale", "Octave", "Sync",
          "Hang", "Drive", "Tone", "Sway", "Width", "Sens", "Slip", "Leak", "Xtal", "Bit Rot", "Starve", "Finger",
          "Cone", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
# Parameters with a list of choices (filled from build/params.json in main()). host_sim guesses "choice" for any knob
# whose text takes few values (Octave and Sens here: whole-number knobs whose text the plugin writes), so only these
# are taken as menus.
MENU_PARAMS = ["Type", "Track", "Root", "Scale", "Sync", "Cone"]
CHOICES = {}
BOOLS = ["Dry", "Momentary", "Engage", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette: dark brown amp tolex, cream print, one accent: valve-glow amber
# ------------------------------------------------------------------------------------------------------------------
TOLEX_HI = (62, 52, 45)         # tolex, lit (top left)
TOLEX_LO = (30, 25, 22)         # in shade (bottom right)
CREAM = (240, 228, 204)         # the print
CREAM_DIM = (178, 162, 136)
CREAM_SOFT = (214, 200, 174)
DARK = (24, 18, 14)
AMBER = (255, 168, 60)          # the accent: the LED, the lamps, the dust cap, the panel titles
AMBER_INK = (236, 168, 84)
BAKE_BASE, BAKE_LIT = (206, 192, 164), (250, 242, 222)      # cream bakelite knobs
BAKE_POINTER = (62, 38, 24)
SEL_BASE, SEL_LIT = (50, 45, 42), (120, 112, 104)           # the dark TYPE selector and the outboard knobs
GRILLE = (46, 37, 30)           # the grille cloth strip behind the wordmark
OUT_TOP, OUT_BOT = (40, 34, 30), (20, 17, 15)                # the OUTBOARD panel
BG_TOP, BG_BOT = (24, 21, 19), (10, 9, 8)
W, HT = 1280, 628
SS = 4

# Face geometry: the left of the screen.
FACE_X, FACE_Y, FACE_W, FACE_H = 16, 8, 470, 612
FACE_CX = FACE_X + FACE_W // 2
LCOL, RCOL = 138, 364            # the face's two columns
KNOB = 68                        # GAIN, ONSET
K1Y = 64                         # their centre
PDY1 = 30                        # knob bottom -> top of the value slot
NAME_DY1 = 48                    # knob centre -> printed name centre
TKNOB = 62                       # the TYPE selector
TYPE_Y = 252
TYPE_TOP = 24                    # room in TYPE's cell above the knob (its "3RD" label)
TYPE_PDY = 46
TYPE_R = 45                      # radius of TYPE's position labels
TYPE_LABELS = ["SUB", "1ST", "2ND", "3RD", "5TH", "NAT LO", "NAT HI"]
FCELL_W = 180                    # a face knob's cell: as wide as TYPE's labels
PILL_W, VAL_H = 104, 18
CELL_W = 110
TOG = 52                         # the mini toggles
TOG_X = RCOL + 12
DRY_Y, MOM_Y = 226, 318
ARC_Y = 170                      # the onset lamps
QGAP = 12                        # Q-Link frame gap round a column's controls
GRILLE_BOX = (34, 368, 468, 468)
WORD_BASE = 446                  # wordmark baseline
WORD_XH = 50                     # wordmark x-height
LED_Y, LEDS = 498, 38
FS_LABEL_Y = 526
FS_Y, FS = 578, 72
JACK_L = (300,)
JACK_R = (196, 300)
# OUTBOARD: the right part of the screen. Three columns of four items.
OUT_X, OUT_W = 506, 766
HCOLS = [634, 889, 1144]
HKNOB = 56
HID_TY = [62, 174, 286, 398]     # item tops (caption centre)
HID_PDY = 20
HCELL_W = 170                    # an outboard knob's cell: wide enough to hold its range words
HID_GAP = 18                     # Q-Link frame gap round each column's controls



def font(path, size):
    return ImageFont.truetype(path, size)


def mont(size, weight="Medium"):
    f = ImageFont.truetype(FONT_MONT, size)
    f.set_variation_by_name(weight)
    return f


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def linear(w, h, c1, c2, angle_deg=90):
    """Linear gradient; angle 90 = top to bottom, 0 = left to right."""
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    p = xx * dx + yy * dy
    t = (p - p.min()) / max(1e-6, p.max() - p.min())
    c1, c2 = np.array(c1, np.float32), np.array(c2, np.float32)
    arr = c1[None, None, :] + (c2 - c1)[None, None, :] * t[..., None]
    return Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "RGB")


def glaze(im, shape, box_or_pts, fill, width=0):
    """Composite a translucent ellipse / line / polygon over an RGBA image; returns the new image."""
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    if shape == "ellipse":
        od.ellipse(box_or_pts, fill=fill)
    elif shape == "line":
        od.line(box_or_pts, fill=fill, width=width)
    else:
        od.polygon(box_or_pts, fill=fill)
    return Image.alpha_composite(im, ov)


def hex_points(cx, cy, r, rot=0.0):
    return [(cx + r * math.cos(math.radians(60 * k + rot)), cy + r * math.sin(math.radians(60 * k + rot))) for k in range(6)]


def metal(big, cx, cy, r, base=168, amp=70, lobes=2, rot=-35.0, spin=True, seed=1, tint=(1.0, 1.0, 1.02)):
    """Polished or spun metal disc (RGBA, big x big): brightness swings round the angle (the room reflected in it),
    a lit top-left, fine concentric spin lines."""
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    b = base + amp * np.cos(lobes * (ang - math.radians(rot)))
    b += 22 * np.cos(ang - math.radians(-135))                         # top-left light
    if spin:
        rng = np.random.default_rng(seed)
        rings = rng.normal(0, 1, 4096).astype(np.float32)
        idx = np.clip((rr / max(r, 1) * 4000).astype(np.int32), 0, 4095)
        b += 7 * rings[idx]
    b = np.clip(b, 0, 255)
    rgb = np.stack([b * tint[0], b * tint[1], b * tint[2]], -1)
    a = np.clip((r - rr) * 1.5, 0, 1) * 255
    arr = np.concatenate([np.clip(rgb, 0, 255), a[..., None]], -1).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")




# ------------------------------------------------------------------------------------------------------------------
# Hardware
# ------------------------------------------------------------------------------------------------------------------
def knob_strip(size, base, lit, frames=127, sweep=300.0, pointer=(252, 252, 250)):
    """The pedal's anodised-aluminium knob from above, lit from the top left: a knurled skirt (a fine diamond knurl with
    bright ticks on the lit side), a bevel, a smooth spun top with a concentric sheen and a white line pointer from the
    centre across the rim (the pointer's colour is a parameter: dark on the cream knobs, cream on the dark ones). Height map style: every pixel gets a shade from the light, then a colour from the shade."""
    big = size * SS
    c = big / 2
    R = big * 0.455
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - c, yy - c
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    rn = rr / R
    L = np.cos(ang - math.radians(-135))                       # +1 towards the light (top left)
    # skirt
    n_k = 54
    pat = 0.5 * (np.cos(n_k * ang + 24 * rn) + np.cos(n_k * ang - 24 * rn))
    lit_w = np.clip(L * 0.5 + 0.55, 0, 1.2)
    s_sk = 0.78 + 0.26 * L + 0.17 * pat * (0.55 + 0.45 * lit_w)
    s_sk += 0.34 * np.clip(pat - 0.50, 0, 1) * lit_w                       # bright ticks catch the light
    s_sk -= 0.30 * np.clip((rn - 0.93) / 0.07, 0, 1) * (1.15 - 0.6 * lit_w)    # rolled-off outer edge
    # top face
    t = np.clip(rn / 0.80, 0, 1)
    rng = np.random.default_rng(7)
    rings = rng.normal(0, 1, 2048).astype(np.float32)
    ridx = np.clip((rn * 2000).astype(np.int32), 0, 2047)
    s_top = 1.0 + 0.20 * L * t + 0.11 * np.cos(2 * (ang + math.radians(38))) * t ** 2 + 0.018 * rings[ridx]
    s_top += 0.018 * np.cos(rn * 60)
    bevel = np.clip((rn - 0.725) / 0.075, 0, 1)                           # the chamfer between top and skirt
    s_top += bevel * (0.46 * L - 0.04)
    shade = np.where(rn > 0.80, s_sk, s_top)
    shade = np.where(np.abs(rn - 0.80) < 0.012, 0.50, shade)               # the gap line between top and skirt
    base_a = np.array(base, np.float32)
    lit_a = np.array(lit, np.float32)
    dark_a = base_a * 0.18
    sh = shade[..., None]
    col = np.where(sh < 1.0, dark_a + (base_a - dark_a) * np.clip((sh - 0.2) / 0.8, 0, 1),
                   base_a + (lit_a - base_a) * np.clip((sh - 1.0) / 0.45, 0, 1))
    col += np.clip(sh - 1.45, 0, 1) * 160                                  # specular
    a = np.clip((R - rr) * 1.4, 0, 1) * 255
    body = Image.fromarray(np.concatenate([np.clip(col, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA")
    shadow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse([c - R + big * 0.025, c - R + big * 0.06, c + R + big * 0.045, c + R + big * 0.085],
                                   fill=(30, 24, 16, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(big * 0.03))
    ground = Image.alpha_composite(shadow, body)
    d0 = ImageDraw.Draw(ground)
    d0.ellipse([c - R, c - R, c + R, c + R], outline=tuple(int(v * 0.35) for v in base) + (200,), width=max(1, int(SS * 0.8)))
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        an = math.radians(-90 - sweep / 2 + sweep * v)
        im = ground.copy()
        ux, uy = math.cos(an), math.sin(an)
        px, py = -uy, ux
        half = big * 0.036

        def quad(r0, r1, hw, ox=0.0, oy=0.0):
            return [(c + ux * r0 + px * hw + ox, c + uy * r0 + py * hw + oy), (c + ux * r1 + px * hw + ox, c + uy * r1 + py * hw + oy),
                    (c + ux * r1 - px * hw + ox, c + uy * r1 - py * hw + oy), (c + ux * r0 - px * hw + ox, c + uy * r0 - py * hw + oy)]
        dd = ImageDraw.Draw(im)
        dd.polygon(quad(R * 0.02, R * 0.90, half + SS * 0.9, SS * 0.7, SS * 0.9), fill=tuple(int(v * 0.30) for v in base) + (150,))   # slot shade
        dd.polygon(quad(R * 0.02, R * 0.90, half), fill=tuple(pointer) + (255,))                                                    # the white pointer
        dd.line([(c + ux * R * 0.04 + px * half * 0.55, c + uy * R * 0.04 + py * half * 0.55),
                 (c + ux * R * 0.88 + px * half * 0.55, c + uy * R * 0.88 + py * half * 0.55)], fill=tuple(min(255, v + 30) for v in pointer) + (255,), width=max(1, SS // 2))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip



def stomp(size, pressed=False):
    """A round chrome footswitch from above, as on the pedal: a washer, a knurled collar, a dark gap, a polished bezel and a
    brushed, slightly domed cap. (The real pedal's collar is a hex nut; the brief asks for round.)"""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - big * 0.47 + SS * 2, c - big * 0.47 + SS * 5, c + big * 0.47 + SS * 2, c + big * 0.47 + SS * 5],
                               fill=(40, 32, 20, 130))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.485, base=160, amp=54, lobes=2, rot=-40, spin=False))   # washer
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.485, c - big * 0.485, c + big * 0.485, c + big * 0.485], outline=(96, 94, 92, 255), width=SS)
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.43, base=196, amp=60, lobes=3, rot=-30, spin=False))     # collar
    d = ImageDraw.Draw(im)
    for k in range(72):                                                                                              # its knurl
        a = 2 * math.pi * k / 72
        lit = math.cos(a + math.radians(135))
        col = (255, 255, 255, int(40 + 90 * max(0.0, lit))) if k % 2 == 0 else (60, 60, 64, int(60 + 60 * max(0.0, -lit)))
        d.line([(c + math.cos(a) * big * 0.395, c + math.sin(a) * big * 0.395), (c + math.cos(a) * big * 0.428, c + math.sin(a) * big * 0.428)],
               fill=col, width=max(1, int(SS * 0.7)))
    d.ellipse([c - big * 0.43, c - big * 0.43, c + big * 0.43, c + big * 0.43], outline=(90, 90, 94, 255), width=SS)
    d.ellipse([c - big * 0.375, c - big * 0.375, c + big * 0.375, c + big * 0.375], fill=(44, 44, 48, 255))          # the gap
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.355, base=158, amp=74, lobes=2, rot=140, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.355, c - big * 0.355, c + big * 0.355, c + big * 0.355], outline=(84, 84, 90, 255), width=SS)
    dy = SS * 2 if pressed else 0
    capr = big * (0.285 if not pressed else 0.27)
    d.ellipse([c - capr - SS * 2, c - capr - SS * 2 + dy, c + capr + SS * 2, c + capr + SS * 2 + dy], fill=(80, 80, 86, 255))
    im = Image.alpha_composite(im, metal(big, c, c + dy, capr, base=216, amp=30, lobes=2, rot=-40, spin=True, seed=3))
    sheen = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sheen).ellipse([c - capr * 0.62, c - capr * 0.70 + dy, c + capr * 0.05, c - capr * 0.10 + dy], fill=(255, 255, 255, 70))
    im = Image.alpha_composite(im, sheen.filter(ImageFilter.GaussianBlur(capr * 0.12)))
    return downsample(im, size, size)




def toggle_disc(big, c, pos, cy=None, vertical=False):
    """Mini toggle from above: knurled ring nut, hex nut, bushing, chrome bat (pos -1 / 0 / 1; vertical: +1 = up)."""
    cy = c if cy is None else cy
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - big * 0.44 + SS * 2, cy - big * 0.44 + SS * 4, c + big * 0.44 + SS * 2, cy + big * 0.44 + SS * 4],
                               fill=(30, 24, 16, 110))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(SS * 3)))
    ring_r = big * 0.44
    im = Image.alpha_composite(im, metal(big, c, cy, ring_r, base=150, amp=45, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    for k in range(64):                                   # the knurl
        a = 2 * math.pi * k / 64
        lit = math.cos(a + math.radians(135))
        col = (255, 255, 255, int(50 + 70 * max(0.0, lit))) if k % 2 == 0 else (30, 30, 34, int(80 + 60 * max(0.0, -lit)))
        d.line([(c + math.cos(a) * ring_r * 0.78, cy + math.sin(a) * ring_r * 0.78),
                (c + math.cos(a) * ring_r * 0.99, cy + math.sin(a) * ring_r * 0.99)], fill=col, width=max(1, int(SS * 0.9)))
    d.ellipse([c - ring_r, cy - ring_r, c + ring_r, cy + ring_r], outline=(40, 40, 44, 220), width=SS)
    hx = hex_points(c, cy, big * 0.34, 0)
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(hx, fill=255)
    nut = metal(big, c, cy, big * 0.34, base=180, amp=55, lobes=1, rot=-135, spin=False)
    nut.putalpha(ImageChops.multiply(nut.getchannel("A"), m))
    im = Image.alpha_composite(im, nut)
    d = ImageDraw.Draw(im)
    d.polygon(hx, outline=(70, 70, 76, 255))
    im = Image.alpha_composite(im, metal(big, c, cy, big * 0.20, base=170, amp=60, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.12, cy - big * 0.12, c + big * 0.12, cy + big * 0.12], fill=(34, 32, 36, 255))
    tip = (c, cy - pos * big * 0.27) if vertical else (c + pos * big * 0.27, cy)
    if pos:
        for k in range(16, 0, -1):
            t = k / 16
            w_ = big * (0.06 + 0.035 * (1 - t))
            px_ = c + (tip[0] - c) * t
            py_ = cy + (tip[1] - cy) * t
            col = mix((252, 252, 252), (120, 120, 128), 0.2 + 0.55 * (1 - t))
            d.ellipse([px_ - w_, py_ - w_, px_ + w_, py_ + w_], fill=rgba(col))
    ball = metal(big, tip[0], tip[1], big * (0.095 if pos else 0.125), base=200, amp=50, lobes=1, rot=-135, spin=False)
    im = Image.alpha_composite(im, ball)
    return glaze(im, "ellipse", [tip[0] - big * 0.05, tip[1] - big * 0.065, tip[0] + big * 0.0, tip[1] - big * 0.02], (255, 255, 255, 210))




def led_strip(size, colours):
    """LED: chrome bezel and a lens per frame (None = dark)."""
    big = size * SS
    c = big / 2
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    for fi, col in enumerate(colours):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        if col:
            glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([c - big * 0.48, c - big * 0.48, c + big * 0.48, c + big * 0.48], fill=rgba(col, 150))
            im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.10)))
        sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(sh).ellipse([c - big * 0.34, c - big * 0.30, c + big * 0.38, c + big * 0.40], fill=(0, 0, 0, 140))
        im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(SS * 2)))
        im = Image.alpha_composite(im, metal(big, c, c, big * 0.34, base=178, amp=62, lobes=2, rot=-40, spin=False))
        d = ImageDraw.Draw(im)
        d.ellipse([c - big * 0.22, c - big * 0.22, c + big * 0.22, c + big * 0.22], fill=(30, 30, 34, 255))
        lens = col if col else (112, 116, 112)
        d.ellipse([c - big * 0.17, c - big * 0.17, c + big * 0.17, c + big * 0.17], fill=rgba(lens))
        if col:
            d.ellipse([c - big * 0.09, c - big * 0.09, c + big * 0.09, c + big * 0.09], fill=rgba(mix(col, (255, 255, 255), 0.6)))
        im = glaze(im, "ellipse", [c - big * 0.10, c - big * 0.13, c - big * 0.01, c - big * 0.06], (255, 255, 255, 150))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip




def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))




# ------------------------------------------------------------------------------------------------------------------
# Enclosure, jacks, the crate mark
# ------------------------------------------------------------------------------------------------------------------

def enclosure(im, x0, y0, w, h, top, bot, radius=24, grain=None, seed=1, edge=(60, 26, 12, 235), hl=(255, 236, 200, 90),
              shadow=170, noise=1.0):
    """Rounded box: soft drop shadow, lacquered body (wood grain when given), a faint top-left edge light."""
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 4, y0 + 7, x0 + w + 4, y0 + h + 7], radius=radius, fill=(0, 0, 0, shadow))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    body = np.array(linear(w, h, top, bot, 62), np.float32)
    rng = np.random.default_rng(seed)
    body += rng.normal(0, noise, (h, w)).astype(np.float32)[..., None]
    if grain is not None:
        body += grain[..., None] * np.array([1.0, 0.62, 0.40], np.float32)[None, None, :]
    body_im = Image.fromarray(np.clip(body + 0.5, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    im.paste(body_im, (x0, y0), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=radius, outline=edge, width=2)
    hlim = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(hlim).rounded_rectangle([x0 + 2, y0 + 2, x0 + w - 3, y0 + h - 3], radius=radius - 2, outline=hl, width=2)
    hm = Image.new("L", im.size, 0)
    ImageDraw.Draw(hm).polygon([(x0, y0), (x0 + w * 0.8, y0), (x0, y0 + h * 0.6)], fill=255)
    hlim.putalpha(ImageChops.multiply(hlim.getchannel("A"), hm.filter(ImageFilter.GaussianBlur(40))))
    im.alpha_composite(hlim)
    # a clear-coat sheen down the lit side
    sheen = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sheen).rounded_rectangle([x0 + w * 0.06, y0 + 14, x0 + w * 0.20, y0 + h - 14], radius=30, fill=(255, 230, 200, 26))
    sm = Image.new("L", im.size, 0)
    sm.paste(m, (x0, y0))
    sheen.putalpha(ImageChops.multiply(sheen.getchannel("A"), sm))
    im.alpha_composite(sheen.filter(ImageFilter.GaussianBlur(18)))
    return m


def side_jack(im, x, y, left, h=46):
    """A jack on the box side, seen edge-on: a black block standing out past the edge, a sliver of chrome at the nut."""
    w = 13
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    yy, xx = np.mgrid[0:h * SS, 0:w * SS].astype(np.float32)
    u = xx / (w * SS) if left else 1 - xx / (w * SS)
    b = 20 + 30 * np.sin(np.clip(u, 0, 1) * math.pi * 0.8) + 16 * np.cos((yy / (h * SS) - 0.2) * math.pi)
    arr = np.clip(np.stack([b, b, b * 1.04], -1), 0, 255)
    m = Image.new("L", big.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=4 * SS, fill=255)
    big = Image.fromarray(arr.astype(np.uint8), "RGB").convert("RGBA")
    big.putalpha(m)
    ImageDraw.Draw(big).line([(3 * SS, SS), (w * SS - 3 * SS, SS)], fill=(120, 120, 126, 200), width=SS)
    nut = downsample(big, w, h)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    x0 = x - w + 5 if left else x - 5
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 2, y - h // 2 + 4, x0 + w + 2, y + h // 2 + 4], radius=3, fill=(0, 0, 0, 130))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3)))
    im.alpha_composite(nut, (x0, y - h // 2))


def crate_mark(d, cx, cy, s, col, fill):
    """Our record crate: an open slatted box seen from the front, a record peeking out."""
    w, h = 26 * s, 17 * s
    d.ellipse([cx - 9 * s, cy - h / 2 - 9 * s, cx + 9 * s, cy - h / 2 + 9 * s], outline=rgba(col), width=max(1, int(1.6 * s)))
    d.ellipse([cx - 2.4 * s, cy - h / 2 - 2.4 * s, cx + 2.4 * s, cy - h / 2 + 2.4 * s], fill=rgba(col))
    d.rectangle([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2], fill=rgba(fill), outline=rgba(col), width=max(1, int(1.8 * s)))
    for k in (-1, 1):
        d.line([(cx + k * w / 6, cy - h / 2), (cx + k * w / 6, cy + h / 2)], fill=rgba(col), width=max(1, int(1.4 * s)))
    d.line([(cx - w / 2, cy), (cx + w / 2, cy)], fill=rgba(col), width=max(1, int(1.2 * s)))



def toggle_strip(size):
    """A mini toggle from above, bat up (on) and bat down (off): [off, on] images."""
    big = size * SS
    return [downsample(toggle_disc(big, big / 2, p, vertical=True), size, size) for p in (-1, 1)]


# ------------------------------------------------------------------------------------------------------------------
# The wordmark: "howlz" in a heavy face, lowercase, cream with a dark keyline. The o is a speaker cone seen from the
# front: the cream ring is its surround, the cone in shade with a few ridges, and an amber dust cap.
# ------------------------------------------------------------------------------------------------------------------
WORD = "howlz"
WORD_SQUEEZE = 0.86
WORD_TRACK = 0.05              # gap between letters, as a share of the x-height


def wordmark_image(xh=WORD_XH):
    """Returns (RGBA image at 1x, (o centre x, o centre y, o outer radius)) in the image."""
    K3 = 3
    f = ImageFont.truetype(FONT_ARCHIVO, 600)
    glyphs = []
    for ch in WORD:
        m = Image.new("L", (900, 900), 0)
        ImageDraw.Draw(m).text((100, 700), ch, font=f, fill=255, anchor="ls")
        bb_ = m.getbbox()
        glyphs.append((m.crop(bb_), 700 - bb_[3]))
    ref_h = glyphs[WORD.index("w")][0].height                     # the 'w' sets the x-height
    sv = xh * K3 / ref_h
    pad = 10 * K3
    asc = int(round(xh * K3 * 0.42))                              # room for the h's and l's ascenders
    items, x = [], float(pad)
    o_r = xh * K3 * 0.56                                         # the cone: a touch bigger than the x-height
    for ch, (g, below) in zip(WORD, glyphs):
        if ch == "o":
            items.append((ch, None, x, 0))
            x += 2 * o_r + xh * K3 * WORD_TRACK
            continue
        gw, gh = max(1, int(round(g.width * sv * WORD_SQUEEZE))), max(1, int(round(g.height * sv)))
        gi = g.resize((gw, gh), Image.LANCZOS)
        items.append((ch, gi, x, int(round(below * sv))))
        x += gw + xh * K3 * WORD_TRACK
    cw = int(x + pad)
    base_y = pad + asc + int(xh * K3)
    ch_ = base_y + pad
    mask = Image.new("L", (cw, ch_), 0)
    o_c = (0, 0)
    for ch, gi, gx, below in items:
        if gi is None:
            o_c = (gx + o_r, base_y - xh * K3 / 2)
            continue
        mask.paste(ImageChops.lighter(mask.crop((int(gx), base_y - below - gi.height, int(gx) + gi.width, base_y - below)), gi),
                   (int(gx), base_y - below - gi.height))
    # the o's surround: a ring as thick as the letters' strokes
    ring = o_r * 0.30
    md = ImageDraw.Draw(mask)
    md.ellipse([o_c[0] - o_r, o_c[1] - o_r, o_c[0] + o_r, o_c[1] + o_r], fill=255)
    md.ellipse([o_c[0] - o_r + ring, o_c[1] - o_r + ring, o_c[0] + o_r - ring, o_c[1] + o_r - ring], fill=0)
    # cream, a little warmer at the foot of the letters
    yy = np.mgrid[0:ch_, 0:cw][0].astype(np.float32)
    t = np.clip((yy - (base_y - xh * K3 * 1.4)) / (xh * K3 * 1.4), 0, 1)
    top, foot = np.array((250, 242, 222), np.float32), np.array((222, 202, 166), np.float32)
    rgb = top[None, None, :] * (1 - t[..., None]) + foot[None, None, :] * t[..., None]
    a = np.asarray(mask, np.float32)
    edge = np.asarray(mask.filter(ImageFilter.MaxFilter(2 * K3 + 1)), np.float32)
    out_a = np.maximum(a, edge)
    keyline = np.array((16, 11, 8), np.float32)
    w_ = (a / 255.0)[..., None]
    rgb = rgb * w_ + keyline[None, None, :] * (1 - w_)
    big = Image.fromarray(np.concatenate([np.clip(rgb, 0, 255), out_a[..., None]], -1).astype(np.uint8), "RGBA")
    # the cone inside the surround: dark paper with a few ridges, lit from the top left, and the amber dust cap
    cone = Image.new("RGBA", big.size, (0, 0, 0, 0))
    cd = ImageDraw.Draw(cone)
    rin = o_r - ring
    cd.ellipse([o_c[0] - rin, o_c[1] - rin, o_c[0] + rin, o_c[1] + rin], fill=(40, 32, 27, 255))
    for k, rr in enumerate((0.86, 0.68, 0.52)):
        r_ = rin * rr
        cd.ellipse([o_c[0] - r_, o_c[1] - r_, o_c[0] + r_, o_c[1] + r_], outline=(70, 58, 48, 255), width=max(1, K3))
        cd.arc([o_c[0] - r_, o_c[1] - r_, o_c[0] + r_, o_c[1] + r_], 190, 280, fill=(104, 88, 72, 255), width=max(1, K3))
    cap = rin * 0.34
    glow = Image.new("RGBA", big.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([o_c[0] - cap * 1.9, o_c[1] - cap * 1.9, o_c[0] + cap * 1.9, o_c[1] + cap * 1.9],
                                 fill=rgba(AMBER, 110))
    cone = Image.alpha_composite(cone, glow.filter(ImageFilter.GaussianBlur(cap * 0.5)))
    cd = ImageDraw.Draw(cone)
    cd.ellipse([o_c[0] - cap, o_c[1] - cap, o_c[0] + cap, o_c[1] + cap], fill=rgba(mix(AMBER, (120, 60, 10), 0.25)))
    cd.ellipse([o_c[0] - cap * 0.7, o_c[1] - cap * 0.75, o_c[0] + cap * 0.55, o_c[1] + cap * 0.5], fill=rgba(AMBER))
    cd.ellipse([o_c[0] - cap * 0.5, o_c[1] - cap * 0.6, o_c[0] - cap * 0.05, o_c[1] - cap * 0.2],
               fill=(255, 236, 190, 200))
    cmask = Image.new("L", big.size, 0)
    ImageDraw.Draw(cmask).ellipse([o_c[0] - rin, o_c[1] - rin, o_c[0] + rin, o_c[1] + rin], fill=255)
    cone.putalpha(ImageChops.multiply(cone.getchannel("A"), cmask))
    big = Image.alpha_composite(big, cone)
    img = downsample(big, cw // K3, ch_ // K3)
    return img, base_y / K3


def tolex(w, h, seed=5):
    """Amp tolex: a fine pebble grain (noise, lit from the top left by an emboss) and a faint mottle."""
    rng = np.random.default_rng(seed)
    n = np.clip(128 + rng.normal(0, 1, (h, w)) * 40, 0, 255).astype(np.uint8)
    n = (np.asarray(Image.fromarray(n, "L").filter(ImageFilter.GaussianBlur(0.8)), np.float32) - 128) / 40.0
    emb = n - np.roll(np.roll(n, 1, 0), 1, 1)
    mott = np.asarray(Image.fromarray(rng.normal(0, 1, (max(2, h // 40), max(2, w // 40))).astype(np.float32))
                      .resize((w, h), Image.BICUBIC), np.float32)
    return emb * 9.0 + mott * 2.0


def piping(im, x0, y0, w, h, inset=10, radius=14, alpha=120):
    """The cream piping: a thin line round the face, as on an amp's baffle."""
    ov = Image.new("RGBA", (W * SS, HT * SS), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    k = SS
    od.rounded_rectangle([(x0 + inset) * k, (y0 + inset) * k, (x0 + w - inset) * k, (y0 + h - inset) * k], radius=radius * k,
                         outline=(12, 8, 6, 140), width=int(2.6 * k))
    od.rounded_rectangle([(x0 + inset) * k, (y0 + inset) * k, (x0 + w - inset) * k, (y0 + h - inset) * k], radius=radius * k,
                         outline=rgba(CREAM, alpha), width=int(1.3 * k))
    im.alpha_composite(downsample(ov, W, HT))


def grille(im, box):
    """A strip of dark grille cloth: a fine twill of threads (each a little different), shaded inwards from its edge as
    if it sat behind the baffle, framed by the cream piping."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    K2 = 2
    yy, xx = np.mgrid[0:h * K2, 0:w * K2].astype(np.float32)
    rng = np.random.default_rng(31)
    warp = rng.normal(0, 1, w * K2 // 3 + 2).astype(np.float32)
    weft = rng.normal(0, 1, h * K2 // 3 + 2).astype(np.float32)
    xi, yi = (xx // 3).astype(np.int32), (yy // 3).astype(np.int32)
    up = ((xi + yi) % 3) == 0                                   # a 2/1 twill: the diagonal of the cloth
    thread = np.where(up, 9.0 + 3.0 * warp[xi], -6.0 + 3.0 * weft[yi])
    edge_x, edge_y = np.minimum(xx, w * K2 - 1 - xx) / K2, np.minimum(yy, h * K2 - 1 - yy) / K2
    inset = -16.0 * np.exp(-np.minimum(edge_x, edge_y) / 5.0)
    light = 6.0 * np.exp(-(((xx / K2 - w * 0.3) / (w * 0.6)) ** 2 + ((yy / K2 - h * 0.1) / h) ** 2))
    b = thread + inset + light
    arr = np.array(GRILLE, np.float32)[None, None, :] + b[..., None] * np.array([1.0, 0.86, 0.72], np.float32)
    cloth = downsample(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB"), w, h).convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=8, fill=255)
    im.paste(cloth, (x0, y0), m)
    piping(im, x0 - 4, y0 - 4, w + 8, h + 8, inset=0, radius=11, alpha=140)


def onset_lamps(im, y):
    """The onset hint: seven small printed lamps in a gentle arc from the middle of the box outwards under ONSET,
    each larger and warmer than the last (decoration only)."""
    ov = Image.new("RGBA", (W * SS, HT * SS), (0, 0, 0, 0))
    glow = Image.new("RGBA", (W * SS, HT * SS), (0, 0, 0, 0))
    od, gd = ImageDraw.Draw(ov), ImageDraw.Draw(glow)
    k = SS
    n = 7
    x0, x1 = FACE_CX + 26, RCOL + 88
    for i in range(n):
        t = i / (n - 1)
        x = x0 + (x1 - x0) * t
        yy = y - 9 * t * t                                      # the arc lifts towards the outer end
        r = 2.0 + 1.6 * t
        col = mix((84, 62, 40), AMBER, t ** 1.4)
        if t > 0.2:
            gd.ellipse([(x - r * 2.6) * k, (yy - r * 2.6) * k, (x + r * 2.6) * k, (yy + r * 2.6) * k], fill=rgba(AMBER, int(70 * t)))
        od.ellipse([(x - r - 1.2) * k, (yy - r - 1.2) * k, (x + r + 1.2) * k, (yy + r + 1.2) * k], fill=(12, 9, 7, 220))
        od.ellipse([(x - r) * k, (yy - r) * k, (x + r) * k, (yy + r) * k], fill=rgba(col))
        if t > 0.3:
            od.ellipse([(x - r * 0.45) * k, (yy - r * 0.55) * k, (x + r * 0.1) * k, (yy - r * 0.05) * k],
                       fill=(255, 236, 196, int(160 * t)))
    im.alpha_composite(downsample(glow.filter(ImageFilter.GaussianBlur(3 * k)), W, HT))
    im.alpha_composite(downsample(ov, W, HT))


def type_labels(d, cx, cy):
    """TYPE's seven positions round the selector, each where the pointer stops (the 300 degree sweep in 6 steps), with a
    small tick between knob and word."""
    f = font(FONT_SEMI, 14)
    for i, t in enumerate(TYPE_LABELS):
        th = math.radians(-150 + 50 * i)                       # from straight up, clockwise
        sx, sy = math.sin(th), -math.cos(th)
        tx, ty = cx + sx * (TKNOB / 2 + 4), cy + sy * (TKNOB / 2 + 4)
        d.ellipse([tx - 1.6, ty - 1.6, tx + 1.6, ty + 1.6], fill=rgba(CREAM_DIM))
        lx, ly = cx + sx * TYPE_R, cy + sy * TYPE_R
        anchor = "rm" if sx < -0.3 else ("lm" if sx > 0.3 else "mm")
        tracked(d, (lx, ly), t, f, rgba(CREAM_SOFT), track=0.6, anchor=anchor)


def toggle_print(d, x, y, name, up, down):
    """A mini toggle's print: its name to the left, its two positions to the right (up, down)."""
    tracked(d, (x - TOG / 2 - 8, y), name, mont(15, "Bold"), rgba(CREAM), track=0.9, anchor="rm")
    note = font(FONT_SEMI, 14)
    tracked(d, (x + TOG / 2 + 4, y - 13), up, note, rgba(CREAM_SOFT), track=0.6, anchor="lm")
    tracked(d, (x + TOG / 2 + 4, y + 13), down, note, rgba(CREAM_DIM), track=0.6, anchor="lm")
    d.line([(x + TOG / 2 - 2, y - 13), (x + TOG / 2 + 1, y - 13)], fill=rgba(CREAM_DIM, 160), width=1)
    d.line([(x + TOG / 2 - 2, y + 13), (x + TOG / 2 + 1, y + 13)], fill=rgba(CREAM_DIM, 160), width=1)


def draw_face(im):
    x0, y0, w, h = FACE_X, FACE_Y, FACE_W, FACE_H
    cx = FACE_CX
    enclosure(im, x0, y0, w, h, TOLEX_HI, TOLEX_LO, radius=20, grain=tolex(w, h, 11), seed=11, edge=(8, 6, 4, 240),
              hl=(255, 236, 210, 60))
    piping(im, x0, y0, w, h)
    for jy in JACK_L:
        side_jack(im, x0, jy, True)
    for k, jy in enumerate(JACK_R):
        side_jack(im, x0 + w, jy, False, h=30 if k == 0 else 46)
    d = ImageDraw.Draw(im, "RGBA")
    lab = mont(16, "SemiBold")
    tracked(d, (LCOL, K1Y + NAME_DY1), "GAIN", lab, rgba(CREAM), track=1.2)
    tracked(d, (RCOL, K1Y + NAME_DY1), "ONSET", lab, rgba(CREAM), track=1.2)
    note = font(FONT_SEMI, 14)
    for col, (lo, hi) in ((LCOL, ("LOW", "HIGH")), (RCOL, ("FAST", "SLOW"))):
        tracked(d, (col - KNOB / 2 - 4, K1Y + 24), lo, note, rgba(CREAM_DIM), track=0.5, anchor="rm")
        tracked(d, (col + KNOB / 2 + 4, K1Y + 24), hi, note, rgba(CREAM_DIM), track=0.5, anchor="lm")
    type_labels(d, LCOL, TYPE_Y)
    tracked(d, (LCOL, TYPE_Y + TKNOB / 2 + 30), "TYPE", lab, rgba(CREAM), track=1.2)
    toggle_print(d, TOG_X, DRY_Y, "DRY", "ON", "OFF")
    toggle_print(d, TOG_X, MOM_Y, "MOMENT", "HOLD", "LATCH")
    onset_lamps(im, ARC_Y)
    # the grille cloth and the wordmark on it
    grille(im, GRILLE_BOX)
    wm, base = wordmark_image()
    wx = int(cx - wm.width / 2)
    wy = int(WORD_BASE - base)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sh.alpha_composite(wm, (wx + 2, wy + 3))
    shadow = Image.new("RGBA", im.size, (8, 4, 2, 0))
    shadow.putalpha(sh.getchannel("A").point(lambda v: v * 0.6))
    im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(2)))
    im.alpha_composite(wm, (wx, wy))
    d = ImageDraw.Draw(im, "RGBA")
    # the footswitch caption, the maker's mark and a small line of print
    tracked(d, (cx, FS_LABEL_Y), "ENGAGE", mont(15, "Bold"), rgba(CREAM), track=1.6)
    crate_mark(d, LCOL - 12, FS_Y - 2, 0.9, CREAM, mix(TOLEX_HI, TOLEX_LO, 0.75))
    tracked(d, (LCOL - 12, FS_Y + 22), "GREASYCRATEZ", font(FONT_SEMI, 14), rgba(CREAM, 225), track=1.5)
    small = font(FONT_SEMI, 14)
    tracked(d, (RCOL + 12, FS_Y - 8), "FEEDBACK", small, rgba(CREAM_SOFT), track=2.2)
    tracked(d, (RCOL + 12, FS_Y + 10), "GENERATOR", small, rgba(CREAM_SOFT), track=2.2)


# OUTBOARD: our extras.  item: (name, param, caption, range words or None)
OUT_COLS = [
    dict(title="FOLLOW",
         items=[("TRACK", "Track", "what the howl follows", None),
                ("ROOT", "Root", "the key's root", None),
                ("SCALE", "Scale", "the notes it lands on", None),
                ("OCTAVE", "Octave", "where the root sits", ("LOW", "HIGH"))]),
    dict(title="BLOOM",
         items=[("SYNC", "Sync", "onset at the tempo", None),
                ("HANG", "Hang", "after the note stops", ("SHORT", "HOLD")),
                ("SWAY", "Sway", "the player moving", ("STILL", "ROAM")),
                ("SENS", "Sens", "how quiet it hears", ("-60", "-20"))]),
    dict(title="AMP",
         items=[("DRIVE", "Drive", "the loop's drive", ("CLEAN", "BUZZ")),
                ("TONE", "Tone", "the amp's tone", ("DARK", "BRIGHT")),
                ("WIDTH", "Width", "two speakers apart", ("MONO", "WIDE")),
                ("LEVEL", "Level", "the output", ("-30", "+6"))]),
]
OUT_LINES = ["Hold a note: the howl grows in at the harmonic TYPE picks, over the ONSET time.",
             "TRACK follows the note you play, SCALE snaps it to ROOT + SCALE, KEY howls the ROOT for drums.",
             "SYNC sets the onset in note values at the MPC's tempo. HANG at the top holds the howl."]


def outboard_panel(im):
    """The right part: a darker tolex-brown panel, a cream piping line, three columns of four."""
    x0, y0, w, h = OUT_X, FACE_Y, OUT_W, FACE_H
    enclosure(im, x0, y0, w, h, OUT_TOP, OUT_BOT, radius=20, grain=tolex(w, h, 23) * 0.5, seed=23, edge=(8, 6, 4, 255),
              hl=(255, 236, 210, 34), shadow=190, noise=1.0)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0 + 8, y0 + 8, x0 + w - 9, y0 + h - 9], radius=14, outline=rgba(CREAM, 70), width=1)
    head = mont(17, "Bold")
    lab = mont(16, "Bold")
    note = font(FONT_SEMI, 15)
    for col, spec in enumerate(OUT_COLS):
        cx = HCOLS[col]
        tracked(d, (cx, 32), spec["title"], head, rgba(AMBER_INK), track=4.0)
        for item, ty in enumerate(HID_TY):
            name, param, cap, ends = spec["items"][item]
            tracked(d, (cx, ty), cap, note, rgba(CREAM_DIM), track=0.8)
            ky = ty + 8 + HKNOB // 2
            tracked(d, (cx, ty + 75), name, lab, rgba(CREAM), track=0.9)
            if ends:
                for sgn, word, anc in ((-1, ends[0], "rm"), (1, ends[1], "lm")):
                    tracked(d, (cx + sgn * (HKNOB / 2 + 4), ky + 16), word, note, rgba(CREAM_SOFT), track=0.5, anchor=anc)
    for dx in ((HCOLS[0] + HCOLS[1]) // 2, (HCOLS[1] + HCOLS[2]) // 2):          # dotted dividers
        for yy in range(52, 516, 9):
            d.ellipse([dx - 1, yy, dx + 1, yy + 2], fill=rgba(CREAM, 50))
    for xx in range(x0 + 26, x0 + w - 24, 9):
        d.ellipse([xx, 528, xx + 2, 530], fill=rgba(CREAM, 50))
    for i, t in enumerate(OUT_LINES):
        tracked(d, (x0 + w / 2, 552 + i * 24), t, font(FONT_MED, 16), rgba(CREAM_SOFT), track=0.3)


def draw_pedal_tab():
    im = Image.new("RGBA", (W, HT), BG_BOT + (255,))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    draw_face(im)
    outboard_panel(im)
    return im


# ------------------------------------------------------------------------------------------------------------------
# Widgets
# ------------------------------------------------------------------------------------------------------------------
def face_widgets(outboard=True):
    """PEDAL tab (both sub-tabs show the same screen)."""
    wg = [dict(kind="knob", param="Gain", cx=LCOL, cy=K1Y, size=KNOB, strip="knob_cream.png", pdy=PDY1, cw=FCELL_W),
          dict(kind="knob", param="Onset", cx=RCOL, cy=K1Y, size=KNOB, strip="knob_cream.png", pdy=PDY1, cw=FCELL_W),
          dict(kind="knob", param="Type", cx=LCOL, cy=TYPE_Y, size=TKNOB, strip="knob_type.png", pdy=TYPE_PDY, cw=FCELL_W,
               ktop=TYPE_TOP),
          dict(kind="toggle", param="Dry", cx=TOG_X, cy=DRY_Y, size=TOG),
          dict(kind="toggle", param="Momentary", cx=TOG_X, cy=MOM_Y, size=TOG),
          dict(kind="led", param="Engage", cx=FACE_CX, cy=LED_Y, size=LEDS, strip="led_amber.png", frames=2),
          dict(kind="stomp", param="Engage", cx=FACE_CX, cy=FS_Y, size=FS)]
    if outboard:
        for col, spec in enumerate(OUT_COLS):
            for item, ty in enumerate(HID_TY):
                name, param, cap, ends = spec["items"][item]
                wg.append(dict(kind="knob", param=param, cx=HCOLS[col], cy=ty + 8 + HKNOB // 2, size=HKNOB, strip="knob_out.png",
                               pdy=HID_PDY, cw=HCELL_W))
    return wg




# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a



def vcolour(_tag=None):
    return CREAM


def knob_cell_name(wd):
    return "knob_%s_%d_%d_%d_%d" % (wd["strip"].split(".")[0], wd["size"], wd["pdy"], wd.get("cw", CELL_W), wd.get("ktop", 0))


def knob_cell_def(wd):
    """Knob + value readout. The cell is the knob plus a value strip below it (the printed name is in the background);
    ktop leaves room above the knob inside the cell (TYPE's top position label)."""
    size, pdy, top = wd["size"], wd["pdy"], wd.get("ktop", 0)
    w, h = wd.get("cw", CELL_W), top + size + pdy + VAL_H
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d %d %d %d" % (kx, top, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(vcolour()), 17.0),
                      "%d %d %d %d" % ((w - PILL_W) // 2, top + size + pdy, PILL_W, VAL_H), "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        cw, top = wd.get("cw", CELL_W), wd.get("ktop", 0)
        return wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2 - top, cw, top + wd["size"] + wd["pdy"] + VAL_H
    s = wd["size"]
    return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s


def value_slot_xy(wd):
    return wd["cx"] - PILL_W // 2, wd["cy"] - wd["size"] // 2 + wd["size"] + wd["pdy"]


def build_tui(face, cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff100d0b"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))

    def children_for(widgets):
        ch = []
        for wd in widgets:
            p = wd["param"]
            remap = [("Data", H(p))]
            k = wd["kind"]
            x, y, w, h = widget_box(wd)
            if k == "knob":
                ch.append(entry(p, knob_cell_name(wd), obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
            elif k == "toggle":
                ch.append(entry(p, "Button", button_data("toggle_on.png", "toggle_off.png", 1, 1), "%d %d %d %d" % (x, y, w, h),
                                "No", "Hide", "Always", remap=remap))
            elif k == "stomp":
                ch.append(entry(p, "Button", button_data("stomp_on.png", "stomp_off.png", 1, 1), "%d %d %d %d" % (x, y, w, h), "No",
                                "Hide", "Always", remap=remap))
            elif k == "led":
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                            ("numFrames", wd["frames"]), ("handleName", "Data"))
                ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
        return ch

    tabs = []
    for name, fk, sub, rects in (("PEDAL", 0, 0, pedal_qrects()), ("OUTBOARD", 0, 1, outboard_qrects())):
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", sub),
                        ("componentDefinition", component_definition([], children_for(face), bgc, bg_image="bg_pedal.png")),
                        ("qlinkBoundsData", rects)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 1), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, ch in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(ch))))
    for n in BOOLS:
        if n not in CHOICES:
            replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


# Q-Link columns (one bank per column, Bank Direction "Column": each column read top to bottom)
FACE_COLS = [["Gain", "Type"], ["Onset", "Dry", "Momentary"], ["Engage"]]
OUT_QCOLS = [[it[1] for it in spec["items"]] for spec in OUT_COLS]


def frame_round(params, gap, widgets=None):
    """One Q-Link frame round the controls of these parameters, the same gap on every side (the SDK validator's
    even-gap rule)."""
    boxes = [widget_box(wd) for wd in (widgets or face_widgets()) if wd["param"] in params]
    l, t = min(b[0] for b in boxes), min(b[1] for b in boxes)
    r, btm = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
    return "%d %d %d %d" % (l - gap, t - gap, r - l + 2 * gap, btm - t + 2 * gap)


def pedal_qrects():
    """The face: the GAIN / TYPE column, the ONSET / DRY / MOMENT column (both end above the grille cloth) and the
    footswitch with its LED."""
    return [frame_round(FACE_COLS[0], QGAP), frame_round(FACE_COLS[1], QGAP), frame_round(FACE_COLS[2], 6)]


def outboard_qrects():
    return [frame_round(cols, HID_GAP) for cols in OUT_QCOLS]


def build_qlinks():
    def qmap_cols(cols):
        """Column c of the 4 x 4 grid, read top to bottom (Q-Links 13, 9, 5, 1 for the first)."""
        m = {}
        for c, params in enumerate(cols):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(FACE_COLS))),
               obj(("Tab", 1), ("SubTab", 2), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(OUT_QCOLS))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap_cols(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap_cols([["Gain", "Onset", "Type", "Engage"], ["Drive", "Tone", "Hang", "Level"],
                      ["Track", "Root", "Scale", "Octave"], ["Sync", "Sway", "Width", "Dry"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews: the defaults the plugin reports (build/params.json)
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 0.833333, "Gain": 0.6, "Onset": 0.596306, "Type": 2, "Dry": 1, "Momentary": 0, "Engage": 1, "Track": 0,
        "Root": 0, "Scale": 1, "Octave": 0.4, "Sync": 0, "Hang": 0.2, "Drive": 0.35, "Tone": 0.6, "Sway": 0.15,
        "Width": 0.4, "Sens": 0.375}
DEMO_TEXT = {"Level": "+0.0 dB", "Gain": "60 % (-3 dB)", "Onset": "600 ms", "Octave": "Oct 2", "Hang": "400 ms",
             "Drive": "35 %", "Tone": "3.4 kHz", "Sway": "15 %", "Width": "40 %", "Sens": "-45 dB"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    return float(v)


def render_preview(bg, widgets, assets, qrects=()):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        x, y, w, h = widget_box(wd)
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            txt = DEMO_TEXT.get(p) or (CHOICES[p][DEMO.get(p, 0)] if p in CHOICES else str(DEMO.get(p, "")))
            sx, sy = value_slot_xy(wd)
            tracked(d, (wd["cx"], sy + VAL_H / 2), txt, vf, rgba(vcolour()), track=0.5)
        elif k == "toggle":
            im.alpha_composite(assets["toggle_on.png" if norm_of(p) >= 0.5 else "toggle_off.png"], (x, y))
        elif k == "stomp":
            im.alpha_composite(assets["stomp_on.png" if norm_of(p) >= 0.5 else "stomp_off.png"], (x, y))
        elif k == "led":
            n = wd["frames"]
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * (n - 1))), n), (x, y))
    for qr in qrects:
        x, y, w, h = map(int, qr.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------



def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in MENU_PARAMS:
            if not p.get("choices"):
                sys.exit('make_skin: "%s" should list its choices in params.json' % p["name"])
            CHOICES[p["name"]] = list(p["choices"])



def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_cream.png", knob_strip(KNOB, BAKE_BASE, BAKE_LIT, pointer=BAKE_POINTER))
    save("knob_type.png", knob_strip(TKNOB, SEL_BASE, SEL_LIT, pointer=CREAM))
    save("knob_out.png", knob_strip(HKNOB, SEL_BASE, SEL_LIT, pointer=CREAM))
    save("stomp_off.png", stomp(FS))
    save("stomp_on.png", stomp(FS, pressed=True))
    save("led_amber.png", led_strip(LEDS, [None, AMBER]))
    tog_off, tog_on = toggle_strip(TOG)
    save("toggle_off.png", tog_off)
    save("toggle_on.png", tog_on)

    def slot_img():
        big = Image.new("RGBA", (PILL_W * SS, VAL_H * SS), (0, 0, 0, 0))
        dd = ImageDraw.Draw(big)
        dd.rounded_rectangle([0, 0, PILL_W * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=(6, 4, 3, 160))
        dd.arc([0, 0, PILL_W * SS - 1, VAL_H * SS - 1], 195, 345, fill=(0, 0, 0, 110), width=SS)
        return downsample(big, PILL_W, VAL_H)

    bg_pedal = draw_pedal_tab()
    # Value slots are printed into the background (an Image widget under the value label was not drawn on the MPC)
    for wd in face_widgets():
        if wd["kind"] == "knob":
            x, y = value_slot_xy(wd)
            bg_pedal.alpha_composite(slot_img(), (x, y))
            ImageDraw.Draw(bg_pedal, "RGBA").line([(x + 8, y + VAL_H), (x + PILL_W - 8, y + VAL_H)], fill=(255, 236, 210, 30), width=1)
    bg_pedal.convert("RGB").save(os.path.join(a.out, "bg_pedal.png"), optimize=True)

    # BENT page: the circuit-bent board (tools/bent_board.py + tools/bent_spec.py)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in face_widgets():
        if wd["kind"] == "knob":
            cell_defs.setdefault(knob_cell_name(wd), knob_cell_def(wd))
    tui = build_tui(face_widgets(), cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, qr in (("PEDAL", pedal_qrects()), ("OUTBOARD", outboard_qrects())):
            render_preview(bg_pedal, face_widgets(), assets, qr).convert("RGB").save(os.path.join(a.preview, "Howlz - %s.png" % name))
        render_preview(bg_pedal, face_widgets(), assets).convert("RGB").save(os.path.join(a.preview, "Howlz - PEDAL (clean).png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Howlz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
