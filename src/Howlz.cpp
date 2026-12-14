// Howlz.cpp - Howlz: a controlled feedback generator for standalone MPCs. Play a note, hit a drum or run a sample through
// it, and amp-style feedback grows out of it at the harmonic you pick, over an onset time you set (or a note value at
// the MPC's tempo). Modelled on the natural-feedback pedal type (GAIN, ONSET, TYPE, DRY, MOMENTARY), plus our own pitch
// modes for drums and samples, hang, drive, tone, sway, width and a BENT page.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/howl_engine.h, the parameter list in src/howl_params.h, the defaults and programs in
// src/howl_programs.h (all shared with the tests). This file only feeds the engine.
//
// Threads: Howlz never calls the host (bar the preset report after a program pick, gc_preset_report.h), never writes its
// own parameters and starts no threads. prepare()/reset() can arrive on the UI thread while process() runs (host
// contract), so they only raise a flag and the engine is reset at the start of the next block, on the audio thread.
// The LED is drawn by the skin straight from the ENGAGE parameter.
//
// MIDI: the pedal has none, and the MPC gives effects no MIDI, so there is no MIDI code.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "howl_engine.h"
#include "howl_params.h"
#include "howl_programs.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace hwp;

class Howlz : public mpc::Plugin
{
public:
    Howlz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto pct = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 100.0f, defaultValue(idx), "%", 0)); };
        auto choice = [&](const char* id, const char* name, std::vector<std::string> c, int idx) { addParam(choiceParam(id, name, std::move(c), (int)defaultValue(idx))); };
        // param 0: LEVEL (ours; the host nudges parameter 0 on every load: an output level is harmless)
        addParam(floatParam("level", "Level", -30.0f, 6.0f, defaultValue(kLevel), "dB", 1));
        // the pedal face
        pct("gain", "Gain", kGain);                                       // how loud the howl grows, against the note
        addParam(logParam("onset", "Onset", 0.02f, 6.0f, defaultValue(kOnset), "s", 2));   // how long it takes to grow
        choice("type", "Type", { "Sub", "1st", "2nd", "3rd", "5th", "Nat Low", "Nat High" }, kType);   // which harmonic
        addParam(boolParam("dry", "Dry", defaultValue(kDry) > 0.5f));                     // the input in the output
        addParam(boolParam("momentary", "Momentary", defaultValue(kMomentary) > 0.5f));  // howl only while engaged
        addParam(boolParam("engage", "Engage", defaultValue(kEngage) > 0.5f));           // the footswitch
        // outboard (ours)
        choice("track", "Track", { "Track", "Scale", "Key" }, kTrack);   // follow the note, snap it to a scale, or the root
        choice("root", "Root", { "C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B" }, kRoot);
        choice("scale", "Scale", { "Major", "Minor", "Dorian", "Penta Maj", "Penta Min", "Blues", "Chromatic" }, kScale);
        addParam(intParam("octave", "Octave", 0, 5, (int)defaultValue(kOctave)));      // the root note's octave (Key)
        choice("sync", "Sync", { "Free", "1/16", "1/8", "1/4", "1/2", "1 Bar", "2 Bars" }, kSync);   // onset at the tempo
        addParam(floatParam("hang", "Hang", 0.0f, hwl::kHangHold, defaultValue(kHang), "s", 2, 0.5f));   // top = Hold
        pct("drive", "Drive", kDrive);                                    // the loop's gain: clean .. buzzing
        pct("tone", "Tone", kTone);                                       // dark .. bright
        pct("sway", "Sway", kSway);                                       // the player moving about in front of the amp
        pct("width", "Width", kWidth);                                    // one speaker .. two
        addParam(floatParam("sens", "Sens", -60.0f, -20.0f, defaultValue(kSens), "dB", 0));   // the gate threshold
        // BENT page: bends on the DSP board. Plugin-only; all inert while Bend is down (the stock pedal, bit for bit).
        pct("b_slip", "Slip", kBSlip);                // the pitch tracker slips: octaves, fifths, twelfths
        pct("b_leak", "Leak", kBLeak);                // the output leaks into the detector: the howl chases itself up
        pct("b_xtal", "Xtal", kBXtal);                // the clock pot: the howl drops in pitch and aliases
        pct("b_bitrot", "Bit Rot", kBBitRot);         // the loop's word length cut
        pct("b_starve", "Starve", kBStarve);          // the supply starved: the howl sags and sputters
        pct("b_finger", "Finger", kBFinger);          // a finger on the board: mains hum and a wandering pitch
        choice("b_cone", "Cone", { "Stock", "Torn", "Blown" }, kBCone);   // the speaker cone
        addParam(boolParam("b_bend", "Bend", false)); // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Howlz: parameter count mismatch");
        for (int i = 0; i < numParams() && i < kNumParams; ++i)
            if (param(i).def != defaultValue(i)) mpc::log("Howlz: parameter default mismatch");

        for (const ProgDef& p : programs()) addProgram(p.name, programValues(p));
        engine_.prepare(48000.0f);   // coefficients ready even if a host skipped prepare(); redone on the audio thread
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { engine_.prepare((float)newFs); resetPending_.store(true); }

        const int n = ctx.numFrames;
        if (ctx.numInputs < 1 || ctx.numOutputs < 1 || !ctx.inputs || !ctx.outputs) return;
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        if (!inL || !outL || n <= 0) return;
        if (!inR) inR = inL;
        if (!outR) outR = outL;

        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = getPlain(i);
        hwl::Settings s = toSettings(v);
        s.tempoValid = ctx.transport.valid && ctx.transport.tempoValid && ctx.transport.bpm > 20.0;   // else the ONSET knob
        s.bpm = (float)ctx.transport.bpm;
        engine_.set(s);
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) engine_.reset();
        if (outR == outL)
        {
            // mono output: process into a scratch right channel so the in-place contract holds for both
            for (int done = 0; done < n;)
            {
                const int blk = std::min(kChunk, n - done);
                engine_.process(inL + done, inR + done, outL + done, scratch_, blk);
                done += blk;
            }
            return;
        }
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[48];
        const int iv = (int)std::lround(v);
        auto pctS = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(x)); return std::string(buf); };
        switch (index)
        {
            case kLevel: std::snprintf(buf, sizeof buf, "%+.1f dB", (double)v); out = buf; return true;
            case kGain:
            {
                const float g = hwl::gainLaw(v);
                if (g <= 1e-6f) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%d %% (%+.0f dB)", iv, 20.0 * std::log10((double)g));
                out = buf; return true;
            }
            case kOnset:
            case kHang:
                if (index == kHang && v >= hwl::kHangHold - 1e-3f) { out = "Hold"; return true; }
                if (v < 1.0f) std::snprintf(buf, sizeof buf, "%d ms", (int)std::lround(v * 1000.0f));
                else std::snprintf(buf, sizeof buf, "%.2f s", (double)v);
                out = buf; return true;
            case kOctave: std::snprintf(buf, sizeof buf, "Oct %d", iv); out = buf; return true;
            case kTone: std::snprintf(buf, sizeof buf, "%.1f kHz", (double)(hwl::toneHz(v) / 1000.0f)); out = buf; return true;
            case kSens: std::snprintf(buf, sizeof buf, "%d dB", iv); out = buf; return true;
            case kDrive: case kSway: case kWidth: out = pctS(v); return true;
            case kBSlip: case kBLeak: case kBXtal: case kBBitRot: case kBStarve: case kBFinger:
                out = iv <= 0 ? "Off" : pctS(v); return true;
            default: break;
        }
        return false;
    }

private:
    static constexpr int kChunk = 256;

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Howlz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('H', 'w', 'l', 'z');   // == "uid" in plugin.json
        i.version = 1000;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;   // the pedal has no MIDI; the MPC gives effects none (host contract)
        i.wantsMidi = false;
        i.tailSamples = 11 * 48000;   // HANG up to 10 s, then the release
        return i;
    }

    float getPlain(int i) const { return param(i).toPlain(getNormalised(i)); }

    hwl::Engine engine_;
    float scratch_[kChunk] = {};
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
};

GC_PLUGIN_ENTRY(Howlz)
