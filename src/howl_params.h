// howl_params.h - Howlz parameter list.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX mapping
// depend on it). Only ever append.
//
// The pedal type this is modelled on has GAIN, ONSET and TYPE knobs, a DRY switch, a MOMENTARY switch and the
// footswitch. Everything after ENGAGE is ours.

#pragma once

namespace hwp {

enum P
{
    // --- param 0: LEVEL (ours; the host nudges parameter 0 on every load: an output level is harmless) ------------
    kLevel,
    // --- the pedal face ---------------------------------------------------------------------------------------------
    kGain, kOnset, kType,                      // GAIN, ONSET, TYPE (Sub, 1st, 2nd, 3rd, 5th, Nat Low, Nat High)
    kDry, kMomentary, kEngage,                 // DRY switch, MOMENTARY switch, the footswitch
    // --- outboard: ours --------------------------------------------------------------------------------------------
    kTrack, kRoot, kScale, kOctave,            // what the howl follows: the note played, snapped to a scale, or a key
    kSync, kHang,                              // onset in note values at the MPC's tempo; how long the howl hangs on
    kDrive, kTone, kSway, kWidth, kSens,       // the amp: loop drive, tone, the player moving, two speakers, threshold
    // --- BENT page: bends on the DSP board, all inert while Bend is down ------------------------------------------
    kBSlip, kBLeak, kBXtal, kBBitRot, kBStarve, kBFinger, kBCone, kBend,
    kNumParams
};

}  // namespace hwp
