// howl_programs.h - Howlz parameter defaults and factory programs, and how a full set of parameter values becomes engine
// settings. Shared by the plugin (src/Howlz.cpp) and the tests, so the tests render the programs that ship.
//
// SPDX-License-Identifier: MIT

#pragma once

#include "howl_engine.h"
#include "howl_params.h"

#include <algorithm>
#include <cmath>
#include <vector>

namespace hwp {

// Every parameter's default, on its plain scale (dB, %, seconds; choices and ints as their index; toggles 0 / 1).
inline float defaultValue(int i)
{
    switch (i)
    {
        case kLevel: return 0.0f;        // dB
        case kGain: return 60.0f;        // %
        case kOnset: return 0.6f;        // s
        case kType: return 2.0f;         // 2nd: the octave, the classic howl
        case kDry: return 1.0f;
        case kMomentary: return 0.0f;
        case kEngage: return 1.0f;
        case kTrack: return 0.0f;        // Track
        case kRoot: return 0.0f;         // C
        case kScale: return 1.0f;        // Minor
        case kOctave: return 2.0f;       // C2
        case kSync: return 0.0f;         // Free
        case kHang: return 0.4f;         // s
        case kDrive: return 35.0f;
        case kTone: return 60.0f;
        case kSway: return 15.0f;
        case kWidth: return 40.0f;
        case kSens: return -45.0f;       // dBFS
        default: return 0.0f;            // BENT: all off
    }
}

struct KV { int p; float v; };
struct ProgDef { const char* name; std::vector<KV> kv; };

// Type 0 Sub, 1 1st, 2 2nd, 3 3rd, 4 5th, 5 Nat Low, 6 Nat High. Track 0 Track, 1 Scale, 2 Key. Root 0 C .. 11 B.
// Scale 0 Major, 1 Minor, 2 Dorian, 3 Penta Maj, 4 Penta Min, 5 Blues, 6 Chromatic. Sync 0 Free, 1 1/16, 2 1/8, 3 1/4,
// 4 1/2, 5 1 Bar, 6 2 Bars. Hang 10 = Hold. Program 0 works with only the six Knob FX knobs.
inline const std::vector<ProgDef>& programs()
{
    static const std::vector<ProgDef> list = {
        { "Init", {} },
        { "Front Of The Stack", { { kGain, 62 }, { kOnset, 0.9f }, { kType, 2 }, { kDrive, 45 }, { kTone, 62 }, { kHang, 0.6f } } },
        { "Unison Sustain", { { kGain, 56 }, { kOnset, 0.35f }, { kType, 1 }, { kDrive, 25 }, { kTone, 55 }, { kSway, 10 } } },
        { "Bowed String", { { kDry, 0 }, { kGain, 68 }, { kOnset, 0.18f }, { kType, 1 }, { kDrive, 12 }, { kTone, 50 }, { kSway, 8 },
                            { kHang, 0.3f } } },
        { "Twelfth Scream", { { kGain, 52 }, { kOnset, 1.1f }, { kType, 3 }, { kDrive, 68 }, { kTone, 72 }, { kSway, 22 } } },
        { "Stadium Squeal", { { kGain, 44 }, { kOnset, 1.4f }, { kType, 4 }, { kDrive, 55 }, { kTone, 82 }, { kSway, 25 }, { kWidth, 60 } } },
        { "Sub Floor", { { kGain, 58 }, { kOnset, 0.12f }, { kType, 0 }, { kDrive, 18 }, { kTone, 30 }, { kWidth, 0 }, { kHang, 0.25f } } },
        { "Natural Wander", { { kGain, 58 }, { kOnset, 0.8f }, { kType, 5 }, { kDrive, 40 }, { kSway, 30 } } },
        { "High Wire", { { kGain, 46 }, { kOnset, 1.0f }, { kType, 6 }, { kDrive, 50 }, { kTone, 78 }, { kSway, 30 }, { kWidth, 55 } } },
        { "Kick Into Key", { { kTrack, 2 }, { kRoot, 0 }, { kOctave, 1 }, { kType, 1 }, { kGain, 54 }, { kOnset, 0.06f }, { kSync, 2 },
                             { kHang, 0.15f }, { kDrive, 20 }, { kTone, 28 }, { kWidth, 0 }, { kSens, -38 } } },
        { "Snare Howl", { { kTrack, 2 }, { kRoot, 9 }, { kOctave, 2 }, { kType, 2 }, { kGain, 50 }, { kSync, 3 }, { kHang, 0.2f },
                          { kDrive, 55 }, { kTone, 66 }, { kSens, -38 } } },
        { "Bar Swell", { { kTrack, 1 }, { kRoot, 0 }, { kScale, 1 }, { kType, 2 }, { kGain, 50 }, { kSync, 5 }, { kHang, 1.5f },
                         { kDrive, 30 }, { kTone, 55 }, { kSway, 25 }, { kWidth, 70 } } },
        { "Loop Halo", { { kTrack, 1 }, { kScale, 4 }, { kType, 2 }, { kGain, 42 }, { kOnset, 1.6f }, { kDrive, 15 }, { kTone, 50 },
                         { kSway, 35 }, { kWidth, 85 }, { kHang, 1.0f } } },
        { "Hold The Room", { { kMomentary, 1 }, { kType, 2 }, { kGain, 60 }, { kOnset, 0.5f }, { kDrive, 45 } } },
        { "Drone Lock", { { kTrack, 2 }, { kRoot, 9 }, { kOctave, 2 }, { kType, 5 }, { kGain, 48 }, { kOnset, 2.0f }, { kHang, 10 },
                          { kDrive, 30 }, { kTone, 50 }, { kSway, 40 }, { kWidth, 70 } } },
        { "Fuzz Wall", { { kGain, 64 }, { kOnset, 0.4f }, { kType, 2 }, { kDrive, 100 }, { kTone, 48 }, { kSway, 15 }, { kLevel, -1 } } },
        { "Soft Glow", { { kGain, 44 }, { kOnset, 2.6f }, { kType, 2 }, { kDrive, 0 }, { kTone, 40 }, { kSway, 20 }, { kWidth, 60 },
                         { kHang, 1.2f } } },
        { "Dusty Hum", { { kTrack, 1 }, { kScale, 5 }, { kGain, 50 }, { kOnset, 0.7f }, { kType, 1 }, { kDrive, 32 }, { kTone, 28 },
                         { kSway, 55 } } },
        { "Synth Lead Halo", { { kTrack, 1 }, { kScale, 6 }, { kGain, 46 }, { kOnset, 0.45f }, { kType, 3 }, { kDrive, 25 }, { kTone, 66 },
                               { kWidth, 65 } } },
        // the BENT page
        { "Bent: Slippery Amp", { { kGain, 56 }, { kType, 2 }, { kBend, 1 }, { kBSlip, 70 }, { kSway, 20 } } },
        { "Bent: Climbing Leak", { { kGain, 52 }, { kType, 2 }, { kHang, 2.0f }, { kBend, 1 }, { kBLeak, 60 } } },
        { "Bent: Slow Crystal", { { kGain, 56 }, { kType, 3 }, { kBend, 1 }, { kBXtal, 50 }, { kTone, 70 } } },
        { "Bent: Rotten Bits", { { kGain, 52 }, { kType, 2 }, { kDrive, 50 }, { kBend, 1 }, { kBBitRot, 72 }, { kBCone, 1 } } },
        { "Bent: Dying Battery", { { kGain, 60 }, { kType, 1 }, { kBend, 1 }, { kBStarve, 70 } } },
        { "Bent: Hand On The Board", { { kGain, 54 }, { kType, 5 }, { kBend, 1 }, { kBFinger, 70 }, { kBCone, 2 } } },
    };
    return list;
}

// A program's full set of plain values.
inline std::vector<float> programValues(const ProgDef& p)
{
    std::vector<float> v((size_t)kNumParams);
    for (int i = 0; i < kNumParams; ++i) v[(size_t)i] = defaultValue(i);
    for (const KV& x : p.kv) v[(size_t)x.p] = x.v;
    return v;
}

// Plain parameter values -> engine settings (what the plugin does every block).
inline hwl::Settings toSettings(const float* v)
{
    auto I = [&](int i) { return (int)std::lround(v[i]); };
    auto B = [&](int i) { return v[i] >= 0.5f; };
    hwl::Settings s;
    s.level = v[kLevel];
    s.gain = v[kGain];
    s.onset = v[kOnset];
    s.type = std::clamp(I(kType), 0, hwl::kNumTypes - 1);
    s.dry = B(kDry);
    s.momentary = B(kMomentary);
    s.engage = B(kEngage);
    s.track = std::clamp(I(kTrack), 0, 2);
    s.root = std::clamp(I(kRoot), 0, 11);
    s.scale = std::clamp(I(kScale), 0, hwl::kNumScales - 1);
    s.octave = std::clamp(I(kOctave), 0, 5);
    s.sync = std::clamp(I(kSync), 0, hwl::kNumSyncs - 1);
    s.hang = v[kHang];
    s.drive = v[kDrive]; s.tone = v[kTone]; s.sway = v[kSway]; s.width = v[kWidth];
    s.sens = v[kSens];
    s.bend = B(kBend);
    s.bSlip = v[kBSlip]; s.bLeak = v[kBLeak]; s.bXtal = v[kBXtal]; s.bBitRot = v[kBBitRot]; s.bStarve = v[kBStarve];
    s.bFinger = v[kBFinger];
    s.bCone = std::clamp(I(kBCone), 0, 2);
    return s;
}

}  // namespace hwp
