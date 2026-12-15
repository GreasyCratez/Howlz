# Howlz: design notes

A controlled-feedback generator modelled on the **DigiTech FreqOut** "natural feedback creator" type of pedal (2017):
it listens to the note you play and grows amp-style feedback out of it at a harmonic you choose, over an onset time
you choose, with no volume and no risk of it running away. Asked for by the user on 2026-12-14 ("suggest some effect
that is not currently listed on OpenMPC or SampleMod that is popular and unique ... then build it, follow our
handbook"). Name **Howlz** proposed by Claude, **not yet confirmed by the user**. uid `Hwlz`, BENT REV **GC-86**
(tweed mask, a wolf howling at the moon in the copper). Same shell as the family: no threads, no host calls, deferred
prepare / reset on the audio thread.

A note on the original: an early brief called it an Electro-Harmonix pedal. It is DigiTech's (Harman), per its manual
and both reviews below. Nothing of either maker's name, panel or artwork is used in the plugin.

## Why this effect

Checked 2026-12-14: the OpenMPC catalog (open-mpc/mpc-vst-plugins main, 524 entries), SampleMods and the Z-Series FX
pack listed there, and all 66 GreasyCratez repos. Feedback of a sort exists (OpenMPC's spring reverb, an OP-1 style
effect and the house Bipolar Feedback; the house Squealz and Swellz), but those feed the signal back on itself or swell
its volume. **None hears the note's pitch and grows a held harmonic of it**, which is what the pedal does and what
makes it musical. The Z-Series "sustainer" is a pedal-point loop, not feedback. "Howlz" and the uid `Hwlz` are not
used anywhere in the catalog.

Popular: a pedal still talked about years after release because it does one thing nobody else did in a box (Sound On
Sound, November 2017, Paul White; MusicRadar, 2017-06-20). Feedback is a guitar sound beatmakers cannot get from a
sample without it sounding pasted on; on an MPC insert it lands on chopped guitar, bass lines, Rhodes, synth leads and,
with Key mode, on drums.

## Sources

- The maker's manual (DTFREQOUT.pdf, as hosted by Adorama): controls, the seven types, momentary and dry behaviour.
  Reference only; nothing copied.
- Sound On Sound, November 2017 (review by Paul White) and MusicRadar, 2017-06-20 (review): how it sounds and is used.
- **TONE3000**: not useful here. The effect is a loop that grows over time and follows the note: time-varying and
  pitch-dependent, so neither an IR (linear, time-invariant) nor a NAM capture (a near-static nonlinearity) can hold it.
- All DSP is original.

## What the manual says, and what we did with it

| Pedal | Manual | Howlz |
|---|---|---|
| GAIN | how loud the feedback gets | 0..100, square law (2 t² of the reference level), Off at 0 (the input bit for bit with DRY on). The display shows the dB |
| ONSET | how long the feedback takes to come in; LEDs light from the inside out as it grows | 20 ms .. 6 s, log taper, default 0.6 s. The howl's level follows an exponential curve (e^5u - 1)/(e^5 - 1) over the onset, so it creeps in and then blooms, the way real feedback does |
| TYPE | SUB, 1ST, 2ND, 3RD, 5TH, NAT LOW, NAT HIGH; NAT LOW stays below the 5th harmonic | the same seven: x0.5, x1, x2, x3, x5. **Nat Low / Nat High**: at each note, Goertzel energies of the candidate harmonics in the input (384 samples) weight a random pick; Nat Low draws from the 1st to 4th, Nat High from 2, 3, 4, 5, 6 and 8. While a note holds, every 1.5 to 4 s it may hop (40 %), as feedback hops between modes when you move |
| DRY | on: dry + feedback; off: feedback only | the same, a switch |
| MOMENTARY | on: feedback only while the footswitch is held (buffered); off: latching, true bypass | MOMENT HOLD / LATCH. HOLD: the howl grows while ENGAGE is on and releases when it goes off, then the output is the input bit for bit. A touch screen cannot hold a switch, so ENGAGE is the thing to put on a pad or Q-Link |
| footswitch | bypass | ENGAGE, a 10 ms fade to an exact bypass |

Ours, not on the pedal: **TRACK** (Track / Scale / Key), **ROOT**, **SCALE**, **OCTAVE**, **SYNC** (onset as a note
value at the host tempo, 1/16 to 2 bars; ONSET when no tempo), **HANG** (0..10 s, Hold at the top), **DRIVE**, **TONE**,
**SWAY**, **WIDTH**, **SENS** and **LEVEL** (param 0, -30..+6 dB).

## How it works

- **Detection.** Mono sum, high-passed at 40 Hz. A fast envelope (0.5 / 30 ms) against a slow one (20 / 250 ms):
  fast > 2.2 x slow plus the SENS floor is a new note, with a 60 ms holdoff. The note's peak is taken over 15 ms; the
  howl starts 40 ms later (12 ms in Key mode) so the pitch is known first. A separate gate (2 / 40 ms) says when the
  note has stopped.
- **Pitch.** YIN on a 12 kHz copy every 10 ms (window 192, lags 11..240, threshold 0.18), refined at full rate. Scale
  snaps to the nearest note of ROOT and SCALE; Key ignores the input and uses ROOT in OCTAVE.
- **The amp.** Two voices (so a new note crossfades over the old one). Each is a real feedback loop: a delay of one
  period of the target, a band-pass (Q 2.5) round the harmonic, and a saturator that the loop's own output and a little
  of the input (band-passed, Q 6) run into; the result is written back. DRIVE sets the loop's gain, 1.1 + 3 t^1.5, so
  the loop always sustains and DRIVE only chooses how hard it clips. Each voice starts from a sine so it never
  waits for noise.
- **Tuning lock.** A saturating loop drifts flat as it clips harder. Howlz counts the loop's zero crossings and trims
  the delay towards the wanted period (a gentle 0.15 power, clamped 0.75..1.33), so the howl stays in tune at any
  DRIVE: worst 2.0 cents off in the tests.
- **Level.** The loop's own level is normalised to a reference (RMS 0.3 of the note's peak), then shaped by GAIN, the
  onset curve, HANG and the release (250 ms to -60 dB; 80 ms when a new note takes over). SWAY wanders the pitch
  (±12 cents) and level (±4 dB) at 0.25..0.85 Hz.
- **Never runs away.** The howl's bus goes through TONE (a 2-pole low-pass, 500 Hz x 24^tone), a 70 Hz high-pass (the
  cab) and a peak limiter at 0.85 (-1.4 dBFS, 150 ms release); the final sum gets a soft ceiling above 0.9. No path
  from the output goes back into the detector (except the Leak bend, which is bounded by the same limiter).
- **Width.** The right side reads the loop at a second tap, WIDTH x 0.2 of a period later: the second speaker.

## BENT (REV GC-86)

The pedal's DSP board after a circuit bender got to it. Bend off = the stock pedal, bit for bit (tested for every
type and track mode). The bends use their own random source, so the stock path's randomness is untouched.

| Bend | Board | What it does |
|---|---|---|
| Slip | jumper on the tracker's output latch | at a new howl, a chance (up to 80 %) of a jump to x0.5, x2, x1.5, x0.75 or x3; at full, about one more jump every 2 s while it holds |
| Leak | bodge wire from the output to the detector | the bus fed back into the detector at up to 0.6: the howl hears itself and climbs; above 2.5 kHz it folds down two octaves |
| Xtal | trimpot across the crystal | the howl drops up to 0.6 octave, with a sample-and-hold of 1..8 samples: grain and aliasing |
| Bit Rot | lifted data lines | the loop quantised to 15 down to 2.5 bits |
| Starve | pot in the supply | the rail sags with the level and sputters every 4 ms |
| Finger | a finger on the board | 60 Hz hum and its harmonics, and up to ±45 cents of wander |
| Cone | the speaker | Stock, Torn (a rattle of noise riding the howl), Blown (an asymmetric clip) |

## Levels (house rule)

`tests/dsp_test.cpp` against bypass, at the loudest 400 ms of a guitar phrase, a drum loop and a synth line: defaults
+1.5 / +0.1 / +1.8 dB; every program -4.5 .. +2.4 dB (Bowed String, DRY off, is the low one on drums and synth), each
finite, under full scale (peak under 0.98) and not silent. Many programs read about 0 dB because the note's attack is
still the loudest moment; the howl sits under it, as real feedback does. The fuzz (30 s of random settings, input at
0.98) peaks at 0.972.

## CPU

PC: about 1 % of one core at 48 kHz. host_sim: about 0.8 % of a block on average. The tracker runs every 10 ms on a
12 kHz copy; everything else is per sample. Not measured on the MPC yet.

## Face

Drawn in `tools/make_skin.py`; the BENT board in `tools/bent_spec.py` with the family's `tools/bent_board.py`. Ours,
not a copy of the pedal's panel:

- a black tolex amp face, cream knobs (GAIN large, ONSET and TYPE beside it), one amber LED;
- the wordmark "howlz" with a speaker cone for the o;
- DRY and MOMENT (HOLD / LATCH) toggles and the footswitch with its LED (lit with `tools/led_glow.py`);
- OUTBOARD (second press of PEDAL): FOLLOW (Track, Root, Scale, Octave), BLOOM (Sync, Hang, Sway, Sens) and AMP
  (Drive, Tone, Width, Level), one Q-Link column each;
- BENT: a tweed board, REV GC-86, a wolf howling at the moon.

## Reskin 2026-12-14 (0.2.0): the real pedal, in 3D

Asked for by the user on 2026-12-14: "redo the UI on Howlz, follow the junkz formula and also add the new logo ...
try to replicate the original pedal as best as you can". The 0.1.0 face above (tolex, cream knobs) was our own
design; 0.2.0 replaces it with the real box, drawn by the route of Junkz 0.2.0 (handbook
`references/pedal-3d-process.md`). Skin only: no DSP, parameter or Q-Link change (`skins/Q-Links.json` is
byte-identical to 0.1.0, checked with `cmp`).

Reference: the maker's straight-down product photo, viewed in a browser and kept as a screenshot in
`briefs/Howlz-ref/photo_front.jpg` (never shipped). Files: `tools/face_geom.py` (positions, measured off the photo),
`tools/face_paint.py` (the flat print), `tools/render_pedal.py` (Blender 5.1, own model), `tools/chassis/` (the
checked-in plate, anchors and toggle patches), `tools/make_skin.py` (live parts + the control deck).

| Part | Real pedal | Howlz 0.2.0 |
|---|---|---|
| Enclosure | compact die-cast box, brushed aluminium top, black screen print | the same: brushed aluminium (anisotropic metal, a big overhead reflector so it reads bright), ink non-metallic with little sheen |
| Frame | heavy black border, screw rosettes with scrollwork in the corners | the same, simpler scrolls |
| Top banner | black plate with the maker's name | black plate, **the Greasy.wtf mark knocked out of it** (104 face units wide, about 100 px on screen) |
| Feedback LEDs | ten red LEDs in a column, a scale line with arrows, FEEDBACK printed sideways | the same; live: the whole column lights while ENGAGE is on, hottest at the bottom |
| Waves | a column of engraved waves | the same, tight at the top, wide at the bottom |
| Centre strip | black, MOMENTARY and DRY toggles, ON / OFF | the same; both toggles are rendered in each position and swap live |
| RANGE | concentric knob: GAIN ring, ONSET cap, ring / cap icons | the same; GAIN pointer on the ring (hidden where the cap stands in front of it), ONSET pointer on the cap |
| TYPE | knurled black knob, SUB 1ST 2ND 3RD 5TH NAT LOW NAT HI round it | the same |
| Wordmark | the product name in tall condensed black letters on a rising ribbon between engraved bands | **HOWLZ** in the same manner (Archivo Black squeezed and sheared, solid black) |
| Foot | black field with etched ornament, the footswitch in a ring, a tilted tag-line plate, TRUE BYPASS | black field; **our spin: a wolf howling at the full moon** etched on the left (the BENT page's mascot); the plate says STACK / FEEDBACK / HOWLER; ENGAGE under the switch |
| Footswitch | chrome, big hex nut | the same |

Still different, on purpose or for now: the real foot ornament is a denser etching than ours; the real wordmark ribbon
curves, ours is a straight rise; the real LEDs show the feedback rising, ours show ENGAGE (the plugin has no output
meter parameter). Our marks and lettering replace the maker's.

Screen: the pedal on the left of both PEDAL screens, a black CONTROL DECK on the right in the same Q-Link columns
as before (PEDAL: Gain / Type, Onset / Dry / Moment, Engage; second press of PEDAL, OUTBOARD: Follow, Bloom, Amp),
with a brushed-aluminium card that explains the TYPE harmonics (PEDAL) or our extras (OUTBOARD). BENT untouched.
Built 2026-12-14: build_all clean (validator 0 / 0, host_sim 20 PASS), desktop snap OK. Not yet seen on an MPC screen.

