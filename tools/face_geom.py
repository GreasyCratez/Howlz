"""Howlz face geometry, shared by the painter (face_paint.py) and the 3D bake (render_pedal.py). No dependencies.

Face units: 340 wide x 595 tall, origin top left, laid out from the reference photo (briefs/Howlz-ref, never shipped):
the compact natural-feedback pedal, seen straight down.
Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
"""
FW, FH = 340, 595
PED_W = 2.75                         # inches across
PED_L = PED_W * FH / FW              # 4.81 long
PED_H = 1.30                         # box height
UNIT = PED_W / FW                    # inches per face unit

RANGE = (256, 128)                   # the concentric knob: outer ring GAIN, inner cap ONSET
TYPE = (256, 258)                    # the TYPE selector
KNOB_R = 31                          # TYPE's cap and the RANGE ring, face units
INNER_R = 21                         # the RANGE knob's inner cap (ONSET)
TOGGLES = {"Momentary": (166, 140), "Dry": (166, 248)}
LEDS = [(38, 94 + 22.2 * i) for i in range(10)]     # the feedback column, top to bottom
LED_R = 7.2
FS = (172, 516)                      # footswitch
SCREWS = [(25, 37), (315, 37), (25, 555), (315, 555)]
JACK_V = 368                         # the side jacks, face units from the top


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT
