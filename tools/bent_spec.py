"""bent_spec.py - Howlz's BENT page: the feedback pedal's DSP board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Howlz's board).

The board is a small DSP pedal: a pitch-tracking DSP hears the note and runs the feedback loop, a 24-bit codec does the
converters, a crystal clocks them both, a RAM chip holds the loop's delay line, an op-amp drives the output jack and a
regulator feeds the lot from the 9 V jack. The bends:
  SLIP     a jumper on the tracker's input pin           -> the pitch tracker slips: octaves and fifths
  LEAK     a bodge wire from the output back to the DSP  -> the output leaks into the detector: the howl chases itself
  XTAL     a trimpot across the crystal                  -> the clock slowed: the howl drops in pitch
  BIT ROT  a data line on the loop RAM lifted, kapton    -> the loop's word cut short
  STARVE   a trimpot on the regulator's adjust pin       -> the supply starved: the howl sags and sputters
  FINGER   a brass screw wired in as a body contact      -> a fingertip on the board: hum and a wandering pitch
  CONE     three taped jumpers on the output stage       -> Stock, Torn, Blown speaker
  BEND     the toggle that switches all of it in (down = the stock pedal)
Tweed solder mask (a warm amp-cabinet tan, darkened so the white silkscreen reads), a wolf howling at a crescent moon
in the copper, REV GC-86.

Q-Links in COLUMNS (the house direction): left column (bank 1) Slip, Leak, Xtal, Bit Rot; right column (bank 2)
Starve, Finger, Cone, BEND. The two-column layout, the tweed mask and the wolf are registered here at import, so
bent_board.py stays identical to the master.
"""

import bent_board as bb

# ---- Howlz's own mask and mascot (added to the shared board's tables at import)
# Tweed: a lacquered amp-cabinet tan. The pour is kept dark enough (contrast about 4.5 : 1) that the white silkscreen
# and the marker notes stay readable on it.
bb.MASKS.setdefault("tweed", dict(sub=(60, 38, 16), pour=(146, 100, 50), hi=(164, 116, 62), hi2=(192, 144, 86),
                                  hatch=(176, 126, 66), panel=(30, 19, 9), line=(248, 236, 214),
                                  dim=(244, 228, 198), edge=(38, 23, 8), bevel=(180, 130, 70)))

_mascot_mask = bb.mascot_mask


def _wolf_mask(kind, x, y, s=1.0):
    """A wolf sitting on a rock, head thrown back, howling at a crescent moon; a few stars as vias, the rock's edge
    and the howl in gold."""
    if kind != "wolf":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        a = T(cx, cy)
        bb._ell(d, a[0], a[1], rx * s, ry * s, fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    # the wolf, side on, facing right, sitting; the snout points up at the moon
    poly([(40, 196), (30, 170), (34, 140), (50, 116), (72, 96), (90, 74), (98, 54), (100, 40), (96, 12), (114, 30),
          (126, 26), (146, 10), (172, -10), (176, -2), (154, 22), (170, 20), (164, 32), (144, 46), (132, 64), (128, 92),
          (132, 122), (134, 190), (150, 196), (114, 196), (112, 156), (100, 176), (104, 196)])
    ell(64, 160, 40, 36)                                   # the haunch
    ell(112, 96, 22, 30)                                   # the chest ruff
    poly([(36, 188), (0, 194), (-34, 184), (-30, 176), (-2, 180), (30, 176)])   # the tail along the rock
    ell(126, 38, 3.2, 2.6, 0)                              # the eye
    poly([(102, 44), (110, 48), (104, 56)], 0)             # a notch at the jaw line
    # the moon: a crescent (a disc with a disc cut out of it)
    ell(262, 30, 36, 36)
    ell(278, 20, 32, 32, 0)
    # the rock the wolf sits on (gold)
    extras.append(([T(-48, 200), T(10, 198), T(90, 202), T(180, 198), T(220, 204)], 2.4))
    for k in range(4):                                     # the howl, rising to the moon
        dots.append((T(188 + k * 14, -10 - k * 5)[0], T(188 + k * 14, -10 - k * 5)[1], (2.6 - k * 0.3) * s))
    for sx, sy, r in ((200, 60, 2.4), (318, 70, 2.0), (330, 6, 2.6), (226, 96, 1.8), (-20, 40, 2.0), (30, 10, 1.8)):
        dots.append((T(sx, sy)[0], T(sx, sy)[1], r * s))
    return m, extras, dots


bb.mascot_mask = _wolf_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
DSP = (610, 98)          # U1 the pitch-tracking DSP: hears the note, runs the feedback loop
RAM = (690, 478)         # U3 the loop's delay RAM (BIT ROT)
XTAL = (560, 470)        # Y1 the crystal (XTAL)
XTP = (490, 470)         # XTAL's trimpot across the crystal
CODEC = (846, 306)       # U2 the 24-bit codec
OPA = (430, 268)         # U4 the output op-amp
OUTP = (452, 318)        # the output pad (LEAK's bodge starts here)
REG = (742, 178)         # U5 the 9 V regulator (STARVE)
STV = (802, 178)         # STARVE's trimpot on the regulator's adjust pin
SUPC = (866, 112)        # C1 the supply cap
TRK = (560, 156)         # SLIP's jumper on the tracker input
TOUCH = (922, 240)       # FINGER's body-contact screw



def parts(d, lyr):
    _ = lyr
    bb.dip(d, DSP[0], DSP[1], 14, 140, 48, ["PITCH DSP", "TRACK+LOOP"], print_size=13)
    bb.silk_text(d, (DSP[0] - 96, DSP[1] - 14), "U1", 14)
    bb.dip(d, RAM[0], RAM[1], 8, 100, 40, ["LOOP RAM"], print_size=13)
    bb.silk_text(d, (RAM[0] - 82, RAM[1] - 32), "U3", 14)
    bb.crystal(d, XTAL[0], XTAL[1], "24.576")
    bb.silk_text(d, (XTAL[0] - 8, XTAL[1] - 34), "Y1", 13)
    bb.dip(d, CODEC[0], CODEC[1], 8, 92, 38, ["CODEC", "24-BIT"], print_size=12)
    bb.silk_text(d, (CODEC[0] - 72, CODEC[1] - 30), "U2", 13)
    bb.dip(d, OPA[0], OPA[1], 8, 80, 34, ["OP-AMP"], print_size=12)
    bb.silk_text(d, (OPA[0] - 66, OPA[1] - 8), "U4", 13)
    # U5: a TO-92 regulator from above (a flat-faced half round) on its three legs
    rx, ry = REG
    for k in (-1, 0, 1):
        bb.leads(d, (rx + k * 8, ry + 6), (rx + k * 8, ry + 22), 2)
        bb.solder_joint(d, rx + k * 8, ry + 24, 4)
    d.chord([bb.P(rx - 17), bb.P(ry - 22), bb.P(rx + 17), bb.P(ry + 12)], 180, 360, fill=(30, 30, 32), outline=(70, 70, 74))
    d.rectangle([bb.P(rx - 17), bb.P(ry - 6), bb.P(rx + 17), bb.P(ry + 8)], fill=(30, 30, 32), outline=(70, 70, 74))
    bb.silk_text(d, (rx, ry + 1), "REG", 10, anchor="mm")
    bb.silk_text(d, (rx - 44, ry - 10), "U5", 13)
    bb.electrolytic(d, SUPC[0], SUPC[1], 18, "", col=(30, 34, 80))
    bb.silk_text(d, (SUPC[0] + 26, SUPC[1] - 8), "C1", 12)
    bb.trimpot(d, STV[0], STV[1], 24, 60)
    bb.silk_text(d, (STV[0] - 18, STV[1] + 18), "VADJ", 12)
    bb.trimpot(d, XTP[0], XTP[1], 24, 30)
    bb.silk_text(d, (XTP[0] - 18, XTP[1] + 18), "XTAL", 12)
    bb.solder_joint(d, TRK[0], TRK[1], 6)
    bb.silk_text(d, (TRK[0] - 40, TRK[1] - 8), "TRK", 12)
    bb.solder_joint(d, OUTP[0], OUTP[1], 8)
    bb.silk_text(d, (OUTP[0] + 14, OUTP[1] - 8), "OUT", 12)
    bb.body_contact(d, TOUCH[0], TOUCH[1], 12)
    bb.silk_text(d, (TOUCH[0] - 22, TOUCH[1] + 20), "TOUCH", 12)


def on_tape(d, lyr):
    _ = lyr
    # CONE: three taped jumpers on the output stage (Stock, Torn, Blown)
    for x, label, col in ((800, "STK", (196, 120, 40)), (860, "TRN", (40, 60, 150)), (920, "BLN", (200, 60, 50))):
        bb.film_box(d, x, 452, 44, 22, label, col)
        bb.leads(d, (x - 12, 463), (x - 15, 474), 2)
        bb.leads(d, (x + 12, 463), (x + 15, 474), 2)


PRODUCT = "Howlz"
TABS = ["PEDAL", "BENT"]
ACTIVE = 1
DEMO = {"Slip": (0.3, "30 %"), "Leak": (0.0, "Off"), "Xtal": (0.25, "25 %"), "Bit Rot": (0.0, "Off"),
        "Starve": (0.4, "40 %"), "Finger": (0.2, "20 %"), "Cone": (1, ""), "Bend": (1, "")}

SPEC = dict(
    mask="tweed",
    title="HOWLZ",
    rev="REV GC-86",
    mascot=("wolf", 498, 236, 0.78),
    seed=86,
    top=[
        dict(kind="knob", param="Slip", name="Slip", pad_dx=LPAD, to=(TRK[0], TRK[1] + 6),
             path=bb.route_hv(lpad(0), (TRK[0], TRK[1] + 6))),
        dict(kind="knob", param="Leak", name="Leak", pad_dx=LPAD, to=(OUTP[0], OUTP[1]),
             path=bb.route_hv(lpad(1), (OUTP[0], OUTP[1]))),
        dict(kind="knob", param="Xtal", name="Xtal", pad_dx=LPAD, to=(XTP[0] - 14, XTP[1]),
             path=bb.route_hv(lpad(2), (XTP[0] - 14, XTP[1]))),
        dict(kind="knob", param="Bit Rot", name="Bit Rot", pad_dx=LPAD, to=(RAM[0] - 34, RAM[1] + 34),
             path=bb.route_hv(lpad(3), (RAM[0] - 34, RAM[1] + 34))),
    ],
    bottom=[
        dict(kind="knob", param="Starve", name="Starve", pad_dx=RPAD, to=(STV[0], STV[1] - 14),
             path=bb.route_hv(rpad(0), (STV[0], STV[1] - 14))),
        dict(kind="knob", param="Finger", name="Finger", pad_dx=RPAD, to=(TOUCH[0] + 10, TOUCH[1] - 14),
             path=bb.route_hv(rpad(1), (TOUCH[0] + 10, TOUCH[1] - 14))),
        dict(kind="seg", param="Cone", name="Cone", options=["Stock", "Torn", "Blown"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(DSP[0] + 72, DSP[1] - 10), (740, DSP[1] - 10), (740, 60), (SUPC[0], 60), (SUPC[0], SUPC[1] - 22)],   # supply
        [(DSP[0] + 72, DSP[1] + 14), (776, DSP[1] + 14), (776, 260), (CODEC[0] - 20, 260),
         (CODEC[0] - 20, CODEC[1] - 32)],                                                      # DSP <-> codec
        [(CODEC[0] - 48, CODEC[1] + 6), (770, CODEC[1] + 6), (770, 400), (760, RAM[1] - 40),
         (RAM[0] + 20, RAM[1] - 40), (RAM[0] + 20, RAM[1] - 32)],                              # loop RAM bus
        [(XTAL[0] + 30, XTAL[1]), (612, XTAL[1]), (612, RAM[1] + 6), (RAM[0] - 52, RAM[1] + 6)],   # crystal -> clock
        [(DSP[0] - 72, DSP[1] + 10), (500, DSP[1] + 10), (500, OPA[1]), (OPA[0] + 42, OPA[1])],  # DSP -> output op-amp
        [(REG[0], REG[1] - 22), (REG[0], DSP[1] - 10)],                                        # regulator -> supply rail
    ],
    parts=parts,
    tape=[(860, 458, 186, 40, -1.2, 86), (RAM[0] + 4, RAM[1] - 30, 66, 18, -5.0, 31)],
    on_tape=on_tape,
    wires=[
        ((OUTP[0] + 4, OUTP[1] - 4), (530, 290), (536, 180), (DSP[0] - 56, DSP[1] + 30), (226, 60, 60)),   # LEAK
        ((TRK[0] + 4, TRK[1] + 2), (600, 190), (640, 180), (DSP[0] + 40, DSP[1] + 30), (240, 200, 40)),   # SLIP jumper
        ((XTP[0] + 10, XTP[1] - 8), (510, 440), (530, 438), (XTAL[0] - 30, XTAL[1] - 2), (236, 236, 236)),  # XTAL pot
        ((TOUCH[0] - 6, TOUCH[1] + 10), (920, 290), (910, 310), (CODEC[0] + 48, CODEC[1] + 8), (60, 140, 220)),  # FINGER
    ],
    leads=[],
    glue=[(STV[0], STV[1] + 2, 26, 22), (TOUCH[0], TOUCH[1], 24, 22)],
    kapton=[(RAM[0] + 30, RAM[1] + 30, 40, 14, 8, 21)],
    notes=[],             # filled in below (the right-hand notes are measured and set flush right)
    arrows=[[(896, 590), (920, 580), (946, 566)]],
    skulls=[(920, 140, 9)],
    stars=[(372, 36), (488, 404)],
    tag=(780, 500),
    legend=(372, 544),
)


def _note_width(text, size):
    """Width in page pixels of a marker note (Sedgwick Ave), so a note can be set flush right against a panel."""
    from PIL import Image, ImageDraw
    f = bb._sedgwick(size)
    return ImageDraw.Draw(Image.new("L", (4, 4))).textlength(text, font=f) / bb.K


def _right(x_right, y, text, size, ang, *col):
    return (x_right - _note_width(text, size), y, text, size, ang) + tuple(col)


NOTE = 18
SPEC["notes"] = [
    (342, 56, "tracker slips:", NOTE, -2), (348, 76, "octaves and fifths", NOTE, -2),          # Slip
    (342, 184, "output wired back", NOTE, 2), (348, 203, "into the detector", NOTE, 2),        # Leak
    (342, 352, "crystal pot:", NOTE, -2), (348, 372, "clock slowed,", NOTE, -2),
    (354, 392, "pitch drops", NOTE, -2),                                                       # Xtal
    (342, 484, "loop RAM word", NOTE, -3), (348, 504, "cut short", NOTE, -3),                  # Bit Rot
    _right(944, 40, "supply starved:", NOTE, 2), _right(938, 60, "sags and sputters", NOTE, 2),             # Starve
    _right(892, 218, "fingertip on the board:", NOTE, -2), _right(886, 238, "hum and wander", NOTE, -2),     # Finger
    _right(944, 372, "Stock / Torn / Blown", NOTE, -3),
    _right(938, 392, "speaker", NOTE, -3),                                       # Cone
    (858, 584, "flip it", 20, -5),                                                             # BEND
]
