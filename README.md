# Howlz

![Howlz](docs/screenshots/howlz.png)

Howlz is a controlled-feedback insert effect for standalone Akai MPCs, in the style of a natural-feedback pedal. Play
a note into it (a guitar, a bass line, a sample, a synth, even a drum hit) and Howlz grows the sound of an amp feeding
back out of that note, the way a guitarist gets it by standing in front of a loud stack: it blooms in after the ONSET
time you set, at the harmonic you pick, and holds as long as you hold the note. You never need volume, and it can
never run away.

![Howlz, PEDAL page](docs/skin-preview/Howlz%20-%20PEDAL%20(clean).png)

The first screen is the pedal face: GAIN, ONSET and TYPE, the DRY switch, the MOMENT switch (hold or latch) and the
footswitch. Press PEDAL again for OUTBOARD: the things a pedal cannot do inside an MPC (follow a key or a scale so
drums and samples howl in tune, set the onset to a note value at the MPC's tempo, hang the howl on after the note)
plus the amp itself (Drive, Tone, Sway, Width). The BENT page holds seven circuit bends.

Not affiliated with or endorsed by the makers of the original hardware.

**Status:** 0.2.0 (2026-12-14): built and tested offline (DSP tests pass, validator clean on the skin and Q-Links,
host_sim PASS) and tried on an MPC Key 61 (firmware 3.10.1.12). First public release.

## Requirements

* An MPC with MPC OS 3.10.1 or later.
* On the MPC, set **Preferences > Enhancements (Beta) > Enable Enhancements** and **External Plugin Support**.

## Install

1. Copy the folder `GreasyCratez - VST - Howlz` into the folder `VST2 Plugins` at the root of an MPC drive.
2. Restart the MPC.
3. Add Howlz as an insert effect: **External VST Plugins > GreasyCratez > Howlz**.

To remove Howlz, delete the folder.

## MPC Sample (Knob FX)

Howlz also runs on the MPC Sample as a Knob FX. You need firmware 1.4.0 or later. Set **MIDI Config > Dev
Enhancements (Beta) > Custom Plug-In Support**. Install Howlz through the microSD card in SD Card Access mode. The
MPC Sample shows no plugin pages. The other controls keep the values of the loaded program.

| Knob | Without Shift | With Shift |
|---|---|---|
| 1 | Type | Hang |
| 2 | Onset | Drive |
| 3 | Gain (the howl's amount) | Tone |

## The controls

| Control | What it does |
|---|---|
| GAIN | How loud the feedback grows against the note, Off at the left. The display shows the level in dB. At 0 with DRY on, Howlz is your input bit for bit. |
| ONSET | How long the feedback takes to bloom in after you play, 20 ms to 6 s (log taper; default 0.6 s). A slow onset is a long, rising swell, the way feedback creeps up when you lean into the amp. |
| TYPE | Which harmonic howls: **Sub** (an octave down), **1st** (the note itself), **2nd** (an octave up, the default), **3rd** (an octave and a fifth), **5th** (two octaves and a major third), **Nat Low** and **Nat High** (natural feedback: Howlz listens to the note and picks a harmonic the way a real amp does, and now and then hops to another while you hold it; Nat Low stays at the 4th harmonic or below, Nat High goes up to the 8th). |
| DRY | On: your input plus the howl. Off: the howl alone, for a bowed, swelling sound with no attack. |
| MOMENT | LATCH (the default): every note you play howls. HOLD: the howl only grows while the footswitch is held on, and lets go when you release it; with the footswitch off the input passes through untouched. On a touch screen, map ENGAGE to a pad or a Q-Link to play it. |
| ENGAGE | The footswitch. Off is a clean bypass (after a 10 ms fade). |
| TRACK (ours) | **Track**: the howl follows the note you play, exactly. **Scale**: it follows the note but snaps to ROOT and SCALE. **Key**: it ignores the input's pitch and howls at ROOT in OCTAVE, so a drum hit or a noisy sample howls in key. |
| ROOT, SCALE, OCTAVE (ours) | The key for Scale and Key. Scales: Major, Minor, Dorian, Penta Maj, Penta Min, Blues, Chromatic. |
| SYNC (ours) | Free (the ONSET knob) or a note value at the MPC's tempo: 1/16, 1/8, 1/4, 1/2, 1 Bar, 2 Bars. With no tempo from the host, ONSET is used. |
| HANG (ours) | How long the howl holds on after the note stops, 0 to 10 s, and **Hold** at the top: it holds until the next note or until you switch it off. Then it dies away over a quarter of a second. |
| DRIVE (ours) | How hard the loop is pushed: clean and singing at the left, buzzing and torn at the right. The level stays put. |
| TONE (ours) | The amp's top end, dark to bright. |
| SWAY (ours) | The player moving about in front of the amp: the howl drifts a few cents and a few dB. 0 = dead still. |
| WIDTH (ours) | One speaker to two: the right side hears the amp from another spot. Mono-safe. |
| SENS (ours) | The gate: how loud a note must be to start a howl, -60 to -20 dB. Raise it for busy loops so only the hits howl. |
| LEVEL (ours) | Output level, 0 dB = unity. |

25 programs: Init, Front Of The Stack, Unison Sustain, Bowed String, Twelfth Scream, Stadium Squeal, Sub Floor,
Natural Wander, High Wire, Kick Into Key, Snare Howl, Bar Swell, Loop Halo, Hold The Room, Drone Lock, Fuzz Wall,
Soft Glow, Dusty Hum, Synth Lead Halo, and six Bent programs (Slippery Amp, Climbing Leak, Slow Crystal, Rotten Bits,
Dying Battery, Hand On The Board). Every program is level-matched to the dry signal at its loudest moment on guitar,
drums and synth (-4.5 to +2.4 dB). Picking a program moves the knobs on the screen to its values.

## Pages and Q-Links

Touch a control to put its Q-Link bank on the four Q-Link knobs. Each bank is one column of the screen, top to bottom.

| Page | Banks |
|---|---|
| PEDAL | Gain, Type · Onset, Dry, Moment · Engage |
| OUTBOARD (press PEDAL again) | Track, Root, Scale, Octave · Sync, Hang, Sway, Sens · Drive, Tone, Width, Level |
| BENT | Slip, Leak, Xtal, Bit Rot · Starve, Finger, Cone, Bend |

## What works, what does not

* Works (tested on the computer, `tests/dsp_test.cpp`): every TYPE howls at its harmonic, at worst 2.0 cents off,
  at 44.1, 48 and 96 kHz; ONSET 0.3 s and 1.5 s reach half level on time, and SYNC 1/2 at 120 BPM blooms in about 1 s;
  Scale snaps a sharp note to the key and Key makes a drum hit howl at the root; the natural types pick only their own
  harmonics, and more than one; HANG holds and lets go; MOMENT HOLD howls only while held and is the exact input before
  and after; with a hot input at full drive the howl stays under -1.4 dBFS and the output under full scale; bypass, GAIN
  0 and Bend off are bit-exact; 30 s of random settings with no NaN or overs (peak 0.97). host_sim PASS on a PC build.
* Not like the pedal: on the pedal, holding the footswitch in momentary mode is the only way to howl on demand; here
  that switch is a parameter, so put ENGAGE on a pad or a Q-Link. The pedal has no tempo, key or hang; those are ours.
* The howl follows one note at a time. A chord howls on its strongest note.
* Every time constant the pedal's manual does not give is our reading; `docs/DESIGN.md` lists them.

## CPU

About 1 % of one PC core at 48 kHz (10 s in 0.10 to 0.12 s); host_sim measures 0.8 % of a block on average. Not
measured on the MPC yet.

## BENT

The pedal's DSP board after a circuit bender got to it (REV GC-86). Bend down = the stock pedal, bit for bit.

| Bend | What it does |
|---|---|
| Slip | The pitch tracker slips: a howl jumps an octave, a fifth or a twelfth, at the start and now and then while it holds. |
| Leak | The output leaks into the detector: the howl hears itself and climbs to its own harmonics. |
| Xtal | The clock pot: the howl drops in pitch and goes grainy and aliased. |
| Bit Rot | The loop's word length cut, down to two or three bits. |
| Starve | The supply starved: the howl sags and sputters like a dying battery. |
| Finger | A finger on the board: mains hum creeps in and the pitch wanders. |
| Cone | The speaker: Stock, Torn (a rattle on top) or Blown (a lopsided, farty clip). |

## Look

0.2.0: the pedal as a 3D object, after the real natural-feedback pedal: a brushed aluminium box under a black
screen print, the feedback LED column (lit while engaged), the concentric RANGE knob (GAIN ring, ONSET cap), the TYPE
selector, two chrome toggles and the footswitch, with the Greasy.wtf mark in the top banner and a wolf howling at the
moon at its foot. A black control deck beside it holds the Q-Link columns and their values; press PEDAL again for
OUTBOARD (FOLLOW, BLOOM, AMP). The BENT page is a tweed board with a wolf howling at the moon in the copper.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Licence

MIT, Copyright (c) 2026 GreasyCratez. Fonts: OFL (`tools/fonts/`). All DSP is original; the original pedal's manual
was used as a reference only.

## Changes

* **0.2.1** (2026-12-31): skin only: the pedal and its control deck lie on a butcher-block desk.
* **0.2.0** (2026-12-14): first public release. A new 3D pedal skin (the route of Junkz); the DSP, parameters and
  Q-Links are unchanged from the 0.1.0 test build.
* **0.1.0** (2026-12-14): first build (internal test build, never released).
