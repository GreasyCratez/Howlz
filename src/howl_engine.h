// howl_engine.h - Howlz DSP: a controlled feedback generator. It listens to what you play, finds its pitch, and grows
// amp-style feedback at a harmonic you pick (an octave down, unison, the octave, the twelfth, two octaves and a third,
// or a "natural" choice), blooming in over an ONSET time, so a note or a hit howls the way a guitar does in front of a
// loud amp. Modelled on the natural-feedback pedal type (DigiTech FreqOut, 2017: GAIN, ONSET, TYPE, DRY, MOMENTARY),
// plus our own pitch modes for drums and samples, tempo-synced onset, hang, drive, tone, sway, width and a BENT page.
//
// SPDX-License-Identifier: MIT
//
// Header-only and free of the plugin framework so tests/dsp_test.cpp can drive it directly. All DSP is original; every
// constant the maker's manual does not give is our reading and is listed in docs/DESIGN.md.
//
// Signal path:
//
//   in L/R -> mono m = (L+R)/2, high-passed at 40 Hz
//     DETECT  m -> envelopes (fast, slow, peak) -> attack trigger and gate (SENS)
//             m -> pitch tracker (YIN on a 12 kHz copy every 10 ms, refined at the full rate) -> f0
//             TRACK: Track = f0 as played, Scale = f0 snapped to ROOT + SCALE, Key = always the ROOT note (drums)
//             TYPE: target = f0 x 0.5 / 1 / 2 / 3 / 5, or a "natural" harmonic picked by where the input has energy
//     VOICE   a feedback loop tuned to the target: delay (one period) -> band-pass at the target -> loop gain (DRIVE)
//             -> soft saturation -> back into the delay. The input, band-passed at the target, is injected into the
//             loop, so the howl locks to the note's phase the way acoustic feedback does. The loop's own saturation
//             sets its size, so it cannot run away: the loop is bounded by construction.
//             Two voices: a new note gets a fresh voice that blooms in while the old one fades (80 ms).
//     LEVEL   each voice: GAIN x the peak of the note that started it x BLOOM (0 -> 1 over ONSET, exponential growth,
//             as real feedback grows) x HANG / release x SWAY
//     BUS     the voices -> TONE (low-pass) and a 70 Hz cab high-pass -> a peak limiter (the howl never passes -1.4 dBFS)
//   OUT  DRY (on/off) x the input + the bus -> x LEVEL -> soft ceiling (above 0.9) -> ENGAGE (10 ms fade; bypassed =
//        the input bit for bit). MOMENTARY: the howl starts when ENGAGE goes on and holds until it goes off.
//
// CPU: the loop and its filters are a handful of multiply-adds a sample per voice; the tracker's difference function
// runs every 10 ms on 192 decimated samples. Coefficients move at a control rate of one step per 32 samples.

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>

namespace hwl {

constexpr float kPi = 3.14159265358979f;
constexpr int kDL = 4096;          // voice loop: 96 kHz / 25 Hz fits
constexpr int kHist = 4096;        // full-rate input history (tracker refinement)
constexpr int kDecLen = 1024;      // 12 kHz input copy (tracker, natural-harmonic energies)
constexpr int kCR = 32;            // control rate divider
constexpr int kNumTypes = 7;
constexpr int kNumScales = 7;
constexpr int kNumSyncs = 7;
constexpr float kMinHz = 25.0f, kMaxHz = 4000.0f;
constexpr float kBusCeil = 0.85f;  // the feedback bus never passes this (-1.4 dBFS)
constexpr float kHowlRms = 0.3f;   // a voice's RMS at GAIN 1 against a full-scale note (level calibration)

enum Type { kSub, kFirst, kSecond, kThird, kFifth, kNatLow, kNatHigh };
enum Track { kTrack, kScaleSnap, kKeyNote };

inline float mtof(float m) { return 440.0f * std::pow(2.0f, (m - 69.0f) / 12.0f); }
inline float ftom(float f) { return 69.0f + 12.0f * std::log2(std::max(f, 1.0f) / 440.0f); }
inline float dbToLin(float d) { return std::pow(10.0f, d / 20.0f); }

// ----------------------------------------------------------------------------------------------------------------
// Knob laws (docs/DESIGN.md)
// ----------------------------------------------------------------------------------------------------------------
// GAIN 0..100 %: square law, 0 = no feedback, 50 % = -6 dB, 100 % = +6 dB against the peak of the note.
inline float gainLaw(float pct) { const float t = std::clamp(pct, 0.0f, 100.0f) / 100.0f; return 2.0f * t * t; }
// DRIVE 0..100 %: the loop gain, 1.1 (a clean, nearly sine howl) .. 4.1 (a squared-off, buzzing one).
inline float loopGain(float pct) { const float t = std::clamp(pct, 0.0f, 100.0f) / 100.0f; return 1.1f + 3.0f * t * std::sqrt(t); }
// TONE 0..100 %: the bus low-pass, 500 Hz .. 12 kHz, exponential.
inline float toneHz(float pct) { return 500.0f * std::pow(24.0f, std::clamp(pct, 0.0f, 100.0f) / 100.0f); }
// TYPE -> multiple of f0 (the natural types pick theirs from these candidates)
inline float typeMult(int t)
{
    static const float m[5] = { 0.5f, 1.0f, 2.0f, 3.0f, 5.0f };
    return m[std::clamp(t, 0, 4)];
}
// SYNC: the onset in quarter notes (0 = free: the ONSET knob)
inline float syncBeats(int s)
{
    static const float b[kNumSyncs] = { 0.0f, 0.25f, 0.5f, 1.0f, 2.0f, 4.0f, 8.0f };
    return b[std::clamp(s, 0, kNumSyncs - 1)];
}
constexpr float kHangHold = 10.0f;   // HANG at the top of its range holds the howl until the next note

inline int scaleNotes(int scale, int* out)
{
    static const int major[] = { 0, 2, 4, 5, 7, 9, 11 };
    static const int minor[] = { 0, 2, 3, 5, 7, 8, 10 };
    static const int dorian[] = { 0, 2, 3, 5, 7, 9, 10 };
    static const int pmaj[] = { 0, 2, 4, 7, 9 };
    static const int pmin[] = { 0, 3, 5, 7, 10 };
    static const int blues[] = { 0, 3, 5, 6, 7, 10 };
    const int* s = major; int n = 7;
    switch (std::clamp(scale, 0, kNumScales - 1))
    {
        case 0: s = major; n = 7; break;
        case 1: s = minor; n = 7; break;
        case 2: s = dorian; n = 7; break;
        case 3: s = pmaj; n = 5; break;
        case 4: s = pmin; n = 5; break;
        case 5: s = blues; n = 6; break;
        default: for (int i = 0; i < 12; ++i) out[i] = i; return 12;   // chromatic
    }
    for (int i = 0; i < n; ++i) out[i] = s[i];
    return n;
}

// nearest note of ROOT + SCALE to a MIDI note (fractional in, whole out)
inline float snapToScale(float midi, int root, int scale)
{
    int deg[12];
    const int n = scaleNotes(scale, deg);
    float best = midi, bestD = 1e9f;
    const int base = (int)std::floor(midi) - 13;
    for (int k = base; k <= base + 26; ++k)
    {
        const int pc = ((k - root) % 12 + 12) % 12;
        bool in = false;
        for (int i = 0; i < n; ++i) in = in || deg[i] == pc;
        if (!in) continue;
        const float d = std::fabs((float)k - midi);
        if (d < bestD) { bestD = d; best = (float)k; }
    }
    return best;
}

struct Settings
{
    float level = 0.0f;       // dB, -30 .. +6
    float gain = 60.0f;       // %
    float onset = 0.6f;       // s, 0.02 .. 6
    int type = kSecond;
    bool dry = true;
    bool momentary = false;
    bool engage = true;
    int track = kTrack;
    int root = 0;             // C
    int scale = 1;            // Minor
    int octave = 2;           // the ROOT note's octave (C2 = 65.4 Hz)
    int sync = 0;             // Free
    float hang = 0.4f;        // s, 10 = hold
    float drive = 35.0f;      // %
    float tone = 60.0f;       // %
    float sway = 15.0f;       // %
    float width = 40.0f;      // %
    float sens = -45.0f;      // dBFS
    // BENT
    bool bend = false;
    float bSlip = 0, bLeak = 0, bXtal = 0, bBitRot = 0, bStarve = 0, bFinger = 0;   // 0..100 %
    int bCone = 0;            // Stock / Torn / Blown
    // the host's transport
    bool tempoValid = false;
    float bpm = 120.0f;
};

class Rng
{
public:
    explicit Rng(uint32_t s = 4242u) : s_(s ? s : 1u) {}
    uint32_t next() { s_ ^= s_ << 13; s_ ^= s_ >> 17; s_ ^= s_ << 5; return s_; }
    float uni() { return (float)(next() >> 8) * (1.0f / 16777216.0f); }
    float bi() { return uni() * 2.0f - 1.0f; }
    void seed(uint32_t s) { s_ = s ? s : 1u; }
private:
    uint32_t s_;
};

// a bounded soft saturation: tanh's shape, exactly +-1 from +-3 out
inline float sat(float x)
{
    x = std::clamp(x, -3.0f, 3.0f);
    const float x2 = x * x;
    return x * (27.0f + x2) / (27.0f + 9.0f * x2);
}

inline float onePole(float tau, float fs) { return std::exp(-1.0f / std::max(tau * fs, 1e-6f)); }

// ----------------------------------------------------------------------------------------------------------------
struct Voice
{
    float buf[kDL];
    int w = 0;
    float D = 100.0f, Dt = 100.0f;        // loop delay (samples) and its target (glides)
    float b0 = 0, a1 = 0, a2 = 0;         // loop band-pass (constant 0 dB peak)
    float x1 = 0, x2 = 0, y1 = 0, y2 = 0;
    float ib0 = 0, ia1 = 0, ia2 = 0;      // input band-pass (the injection)
    float ix1 = 0, ix2 = 0, iy1 = 0, iy2 = 0;
    float note = 0.0f;                    // the played note (MIDI, after TRACK) this voice answers
    float mult = 2.0f;                    // the harmonic
    float slip = 1.0f;                    // BENT Slip's jump (1 = none)
    float phase = 0.0f, rate = 0.0f;      // bloom
    float rel = 1.0f;                     // hang / release multiplier
    float kill = 1.0f; bool killing = false;
    bool alive = false;
    float ms = 0.18f;                     // mean square of the loop (level normalisation)
    float ref = 0.0f;                     // the peak of the note that started it
    // the tuning lock: the loop's own period is measured at the band-pass output and the delay trimmed to hold the
    // target pitch whatever DRIVE and the injection do to it
    float corr = 1.0f, prevU = 0.0f, lastF = 0.0f, wantP = 100.0f;
    int since = 0;
    bool haveCross = false;

    float read(float lag) const
    {
        float rp = (float)w - lag;
        while (rp < 0.0f) rp += (float)kDL;
        const int i0 = (int)rp;
        const float fr = rp - (float)i0;
        const float a = buf[i0 & (kDL - 1)], b = buf[(i0 + 1) & (kDL - 1)];
        return a + fr * (b - a);
    }
};

inline void bpCoefs(float f, float fs, float q, float& b0, float& a1, float& a2)
{
    const float w0 = 2.0f * kPi * std::clamp(f, 10.0f, 0.45f * fs) / fs;
    const float alpha = std::sin(w0) / (2.0f * q);
    const float n = 1.0f / (1.0f + alpha);
    b0 = alpha * n; a1 = -2.0f * std::cos(w0) * n; a2 = (1.0f - alpha) * n;
}

class Engine
{
public:
    Engine() { prepare(48000.0f); }

    void prepare(float fs)
    {
        fs_ = fs > 1000.0f ? fs : 48000.0f;
        hpA_ = onePole(1.0f / (2.0f * kPi * 40.0f), fs_);
        cabA_ = onePole(1.0f / (2.0f * kPi * 70.0f), fs_);
        dcA_ = onePole(1.0f / (2.0f * kPi * 10.0f), fs_);
        fAtk_ = onePole(0.0005f, fs_); fRel_ = onePole(0.030f, fs_);
        gAtk_ = onePole(0.002f, fs_); gRel_ = onePole(0.040f, fs_);
        sAtk_ = onePole(0.020f, fs_); sRel_ = onePole(0.250f, fs_);
        pkRel_ = onePole(0.400f, fs_);
        msA_ = onePole(0.060f, fs_);
        gainSm_ = onePole(0.020f, fs_);
        glideA_ = onePole(0.025f, fs_);
        limRel_ = onePole(0.150f, fs_);
        relCoef_ = std::exp(std::log(0.001f) / (0.25f * fs_));
        recover_ = onePole(0.050f, fs_);
        killStep_ = 1.0f / (0.080f * fs_);
        fadeStep_ = 1.0f / (0.010f * fs_);
        holdoff_ = (int)(0.060f * fs_);
        dec_ = std::max(1, (int)std::lround(fs_ / 12000.0f));
        decFs_ = fs_ / (float)dec_;
        reset();
    }

    void reset()
    {
        for (Voice& v : vo_) { std::memset(v.buf, 0, sizeof(v.buf)); v.alive = false; v.w = 0; }
        std::memset(hist_, 0, sizeof(hist_));
        std::memset(decBuf_, 0, sizeof(decBuf_));
        histW_ = 0; decW_ = 0; decN_ = 0; decAcc_ = 0.0f; decSince_ = 0;
        f0_ = 0.0f; lastGood_ = 0.0f; misses_ = 0; changeCount_ = 0;
        hpS_ = hpX_ = 0.0f;
        eF_ = eS_ = eG_ = pk_ = 0.0f; gate_ = false; holdLeft_ = 0;
        capLeft_ = 0; capPeak_ = 0.0f; startLeft_ = -1;
        hangLeft_ = -1; releasing_ = false;
        for (int c = 0; c < 2; ++c) { lp1_[c] = lp2_[c] = cab_[c] = cabX_[c] = 0.0f; }
        lim_ = 1.0f;
        crCount_ = 0;
        rng_.seed(4242u);
        bRng_.seed(777u);
        swayT_ = 0; swP_ = swA_ = swPt_ = swAt_ = 0.0f;
        hopLeft_ = (int)(2.0f * fs_);
        gSm_ = gainLaw(cur_.gain);
        engageFade_ = cur_.engage ? 1.0f : 0.0f;
        lastEngage_ = cur_.engage;
        momRelease_ = false;
        fbPrev_ = 0.0f;
        shN_ = 0; shL_ = shR_ = 0.0f;
        sputT_ = 0; sputG_ = 1.0f; sputTgt_ = 1.0f;
        humPh_ = 0.0f; fingPh_ = 0.0f;
    }

    void set(const Settings& s) { cur_ = s; }
    const Settings& settings() const { return cur_; }

    // for the tests
    float f0() const { return f0_; }
    float voiceHz() const { const Voice* v = active(); return v ? fs_ / v->D : 0.0f; }
    float voiceMult() const { const Voice* v = active(); return v ? v->mult : 0.0f; }
    float bloom() const { const Voice* v = active(); return v ? curve(v->phase) * v->rel : 0.0f; }
    bool gate() const { return gate_; }

    // in-place safe: each frame's inputs are read before its outputs are written
    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        const Settings& s = cur_;
        const bool bend = s.bend;
        const float tGain = gainLaw(s.gain);
        const float levelLin = s.level == 0.0f ? 1.0f : dbToLin(std::clamp(s.level, -60.0f, 12.0f));
        const float sensLin = dbToLin(std::clamp(s.sens, -80.0f, 0.0f));
        const float g = loopGain(s.drive);
        const float widthF = std::clamp(s.width, 0.0f, 100.0f) / 100.0f * 0.2f;
        const float toneA = onePole(1.0f / (2.0f * kPi * toneHz(s.tone)), fs_);
        const float sway = std::clamp(s.sway, 0.0f, 100.0f) / 100.0f;
        const float dryG = s.dry ? 1.0f : 0.0f;

        // ENGAGE edges
        if (s.engage != lastEngage_)
        {
            lastEngage_ = s.engage;
            if (s.engage)
            {
                momRelease_ = false;
                if (s.momentary && tGain > 0.0f && pk_ > sensLin) beginNote(std::max(pk_, sensLin), true);
            }
            else if (s.momentary)
                momRelease_ = true;   // buffered: the howl releases, then the bypass fades in
        }
        const bool wantWet = s.engage || (momRelease_ && anyAlive());

        for (int i = 0; i < n; ++i)
        {
            const float xl = inL[i], xr = inR[i];
            // ---- detection input
            float m = 0.5f * (xl + xr);
            hpS_ = hpA_ * (hpS_ + m - hpX_); hpX_ = m; m = hpS_;
            float det = m;
            if (bend && s.bLeak > 0.0f) det += 0.6f * (s.bLeak / 100.0f) * fbPrev_;   // BENT Leak: the bus back into the detector
            hist_[histW_ & (kHist - 1)] = det; ++histW_;
            const float a = std::fabs(det);
            eF_ = a > eF_ ? fAtk_ * eF_ + (1.0f - fAtk_) * a : fRel_ * eF_ + (1.0f - fRel_) * a;
            eS_ = a > eS_ ? sAtk_ * eS_ + (1.0f - sAtk_) * a : sRel_ * eS_ + (1.0f - sRel_) * a;
            pk_ = a > pk_ ? a : pkRel_ * pk_;
            eG_ = a > eG_ ? gAtk_ * eG_ + (1.0f - gAtk_) * a : gRel_ * eG_ + (1.0f - gRel_) * a;
            trackFeed(det);

            if (s.engage)
            {
                // gate
                const bool was = gate_;
                gate_ = gate_ ? eG_ > 0.7f * sensLin : eG_ > sensLin;
                if (holdLeft_ > 0) --holdLeft_;
                // attack: the fast envelope jumps well over the slow one
                if (holdLeft_ <= 0 && eF_ > 2.2f * eS_ + 0.5f * sensLin && eF_ > sensLin)
                {
                    holdLeft_ = holdoff_;
                    capLeft_ = (int)(0.015f * fs_); capPeak_ = 0.0f;
                    startLeft_ = s.track == kKeyNote ? (int)(0.012f * fs_) : (int)(0.040f * fs_);
                }
                if (capLeft_ > 0) { capPeak_ = std::max(capPeak_, a); --capLeft_; }
                if (startLeft_ >= 0 && --startLeft_ < 0 && tGain > 0.0f)
                {
                    analyse();
                    beginNote(std::max(capPeak_, sensLin), false);
                }
                // hang and release (latching only: MOMENTARY holds while engaged)
                if (!s.momentary)
                {
                    if (was && !gate_)
                        hangLeft_ = s.hang >= kHangHold - 1e-3f ? -2 : (int)(std::max(s.hang, 0.0f) * fs_);
                    if (gate_) { hangLeft_ = -1; releasing_ = false; }
                    if (hangLeft_ >= 0 && --hangLeft_ < 0) releasing_ = true;
                }
                else releasing_ = false;
            }
            if (momRelease_ || (!s.engage && !s.momentary)) releasing_ = true;

            // ---- control rate
            if (++crCount_ >= kCR) { crCount_ = 0; control(s, bend, sway); }

            // ---- voices
            gSm_ = gainSm_ * gSm_ + (1.0f - gainSm_) * tGain;
            float fbL = 0.0f, fbR = 0.0f;
            float hum = 0.0f;
            if (bend && s.bFinger > 0.0f)
            {
                humPh_ += 60.0f / fs_; if (humPh_ >= 1.0f) humPh_ -= 1.0f;
                const float p = 2.0f * kPi * humPh_;
                hum = (s.bFinger / 100.0f) * 0.06f * (std::sin(p) + 0.6f * std::sin(2.0f * p) + 0.4f * std::sin(3.0f * p));
            }
            for (Voice& v : vo_)
            {
                if (!v.alive) continue;
                // the loop
                const float y0 = v.read(v.D);
                const float u = v.b0 * (y0 - v.x2) - v.a1 * v.y1 - v.a2 * v.y2;
                v.x2 = v.x1; v.x1 = y0; v.y2 = v.y1; v.y1 = u;
                ++v.since;
                if (v.prevU < 0.0f && u >= 0.0f)
                {
                    const float f = v.prevU / (v.prevU - u);
                    if (v.haveCross)
                    {
                        const float period = (float)v.since + f - v.lastF;
                        const float want = v.wantP;
                        if (period > 0.7f * want && period < 1.4f * want)
                            v.corr = std::clamp(v.corr * std::pow(want / period, 0.15f), 0.75f, 1.33f);
                    }
                    v.haveCross = true; v.lastF = f; v.since = 0;
                }
                v.prevU = u;
                const float xin = m + hum;
                const float ib = v.ib0 * (xin - v.ix2) - v.ia1 * v.iy1 - v.ia2 * v.iy2;
                v.ix2 = v.ix1; v.ix1 = xin; v.iy2 = v.iy1; v.iy1 = ib;
                float y = sat(g * u + 0.5f * ib);
                if (bend && s.bBitRot > 0.0f)   // BENT Bit Rot: the loop's word length cut
                {
                    const float q = std::pow(2.0f, 15.0f - 12.5f * (s.bBitRot / 100.0f));
                    y = std::round(y * q) / q;
                }
                v.buf[v.w & (kDL - 1)] = y; ++v.w;
                v.ms = msA_ * v.ms + (1.0f - msA_) * y * y;
                const float yr = widthF > 0.0f ? v.read(std::max(1.0f, widthF * v.D)) : y;
                // level
                v.phase = std::min(1.0f, v.phase + v.rate);
                if (releasing_) v.rel *= relCoef_;
                else v.rel = recover_ * v.rel + (1.0f - recover_);
                if (v.killing) { v.kill -= killStep_; if (v.kill <= 0.0f) { v.alive = false; continue; } }
                if (v.rel < 1e-4f && releasing_) { v.alive = false; continue; }
                const float norm = std::min(4.0f, kHowlRms / std::sqrt(v.ms + 1e-6f));
                const float lvl = gSm_ * v.ref * curve(v.phase) * v.rel * (v.killing ? v.kill : 1.0f) * swayAmp_ * norm;
                fbL += y * lvl; fbR += yr * lvl;
            }
            // ---- bus: BENT, tone, cab, limiter
            if (bend) busBends(s, fbL, fbR);
            for (int c = 0; c < 2; ++c)
            {
                float& x = c == 0 ? fbL : fbR;
                lp1_[c] = toneA * lp1_[c] + (1.0f - toneA) * x;
                lp2_[c] = toneA * lp2_[c] + (1.0f - toneA) * lp1_[c];
                cab_[c] = cabA_ * (cab_[c] + lp2_[c] - cabX_[c]); cabX_[c] = lp2_[c];
                x = cab_[c];
            }
            const float pkb = std::max(std::fabs(fbL), std::fabs(fbR));
            lim_ = limRel_ * lim_ + (1.0f - limRel_);
            if (pkb * lim_ > kBusCeil) lim_ = kBusCeil / pkb;
            fbL *= lim_; fbR *= lim_;
            fbPrev_ = 0.5f * (fbL + fbR);
            if (!anyAlive()) flushBus();

            // ---- out
            float oL = (dryG * xl + fbL) * levelLin, oR = (dryG * xr + fbR) * levelLin;
            oL = ceil(oL); oR = ceil(oR);
            const float tf = wantWet || anyAlive() ? (s.engage || momRelease_ ? 1.0f : 0.0f) : 0.0f;
            if (engageFade_ < tf) engageFade_ = std::min(tf, engageFade_ + fadeStep_);
            else if (engageFade_ > tf) engageFade_ = std::max(tf, engageFade_ - fadeStep_);
            if (engageFade_ >= 1.0f) { outL[i] = oL; outR[i] = oR; }
            else if (engageFade_ <= 0.0f) { outL[i] = xl; outR[i] = xr; }
            else { outL[i] = xl + engageFade_ * (oL - xl); outR[i] = xr + engageFade_ * (oR - xr); }
            if (momRelease_ && !anyAlive()) momRelease_ = false;
        }
    }

private:
    static float curve(float u)
    {
        // exponential growth, 0 at the start, 1 at the end: feedback grows by the same number of dB each moment
        static const float k = 5.0f, den = std::exp(5.0f) - 1.0f;
        return (std::exp(k * u) - 1.0f) / den;
    }
    static float ceil(float x)
    {
        const float a = std::fabs(x);
        if (a <= 0.9f) return x;
        const float y = 0.9f + 0.1f * std::tanh((a - 0.9f) / 0.1f);
        return x < 0.0f ? -y : y;
    }

    bool anyAlive() const { return vo_[0].alive || vo_[1].alive; }
    const Voice* active() const
    {
        const Voice* best = nullptr;
        for (const Voice& v : vo_) if (v.alive && !v.killing) best = &v;
        return best;
    }
    Voice* activeMut() { for (Voice& v : vo_) if (v.alive && !v.killing) return &v; return nullptr; }

    void flushBus()
    {
        for (int c = 0; c < 2; ++c)
            if (std::fabs(lp1_[c]) + std::fabs(lp2_[c]) + std::fabs(cab_[c]) + std::fabs(cabX_[c]) < 1e-9f)
                lp1_[c] = lp2_[c] = cab_[c] = cabX_[c] = 0.0f;
    }

    // ---------------------------------------------------------------------------------- the note the howl answers
    // The played note (MIDI, fractional) after TRACK, or -1 when there is none to follow yet.
    float playedNote() const
    {
        const Settings& s = cur_;
        const float rootNote = (float)(12 * (std::clamp(s.octave, 0, 6) + 1) + std::clamp(s.root, 0, 11));
        if (s.track == kKeyNote) return rootNote;
        float f = f0_ > 0.0f ? f0_ : lastGood_;
        if (f <= 0.0f) return rootNote;   // nothing heard with a pitch yet: the ROOT note
        const float m = ftom(f);
        return s.track == kScaleSnap ? snapToScale(m, s.root, s.scale) : m;
    }

    // energy of the input at a frequency (Goertzel on the 12 kHz copy, last 384 samples)
    float energyAt(float hz) const
    {
        if (hz >= 0.45f * decFs_) return 0.0f;
        constexpr int N = 384;
        const float c = 2.0f * std::cos(2.0f * kPi * hz / decFs_);
        float s1 = 0.0f, s2 = 0.0f;
        for (int j = 0; j < N; ++j)
        {
            const float x = decBuf_[(decW_ - N + j) & (kDecLen - 1)];
            const float s0 = x + c * s1 - s2;
            s2 = s1; s1 = s0;
        }
        return s1 * s1 + s2 * s2 - c * s1 * s2;
    }

    float pickNatural(float baseHz, int type, float avoid)
    {
        static const float lo[4] = { 1, 2, 3, 4 };
        static const float hi[6] = { 2, 3, 4, 5, 6, 8 };
        const float* c = type == kNatLow ? lo : hi;
        const int nc = type == kNatLow ? 4 : 6;
        float w[6], sum = 0.0f;
        for (int k = 0; k < nc; ++k)
        {
            const float e = c[k] == avoid ? 0.0f : energyAt(baseHz * c[k]);
            w[k] = (c[k] * baseHz <= kMaxHz) ? e * e + 1e-12f : 0.0f;
            if (c[k] == avoid) w[k] = 0.0f;
            sum += w[k];
        }
        if (sum <= 0.0f) return c[0] == avoid && nc > 1 ? c[1] : c[0];
        float r = rng_.uni() * sum;
        for (int k = 0; k < nc; ++k) { r -= w[k]; if (r <= 0.0f && w[k] > 0.0f) return c[k]; }
        return c[nc - 1];
    }

    float onsetSec() const
    {
        const Settings& s = cur_;
        const float beats = syncBeats(s.sync);
        if (beats > 0.0f && s.tempoValid && s.bpm > 20.0f) return beats * 60.0f / std::min(s.bpm, 999.0f);
        return std::clamp(s.onset, 0.01f, 10.0f);
    }

    // the frequency a voice aims at: its note x harmonic, then the BENT clock and slips
    float targetHz(const Voice& v) const
    {
        const Settings& s = cur_;
        float hz = mtof(v.note) * v.mult;
        if (s.bend)
        {
            hz *= v.slip;
            if (s.bXtal > 0.0f) hz *= std::pow(2.0f, -0.6f * s.bXtal / 100.0f);   // BENT Xtal: the clock pot slowed
            if (s.bLeak > 0.0f) while (hz > 2500.0f) hz *= 0.25f;                 // Leak climbs, then folds down
        }
        return std::clamp(hz, kMinHz, std::min(kMaxHz, 0.2f * fs_));
    }

    float slipRatio()   // BENT Slip: the tracker slips to an octave, a fifth or a twelfth
    {
        const Settings& s = cur_;
        if (!s.bend || s.bSlip <= 0.0f || bRng_.uni() >= 0.8f * s.bSlip / 100.0f) return 1.0f;
        static const float j[5] = { 0.5f, 2.0f, 1.5f, 0.75f, 3.0f };
        return j[bRng_.next() % 5u];
    }

    // start a howl on the current note (a new voice; the old one fades)
    void beginNote(float ref, bool fromEngage)
    {
        const Settings& s = cur_;
        const float note = playedNote();
        const float base = mtof(note);
        float mult = s.type <= kFifth ? typeMult(s.type) : pickNatural(base, s.type, 0.0f);
        startVoice(note, mult, ref, 0.0f);
        (void)fromEngage;
        releasing_ = false; hangLeft_ = -1;
        hopLeft_ = (int)((1.5f + 2.5f * rng_.uni()) * fs_);
    }

    void startVoice(float note, float mult, float ref, float bloomFrom)
    {
        Voice* old = activeMut();
        Voice* v = nullptr;
        for (Voice& c : vo_) if (!c.alive) { v = &c; break; }
        if (!v)   // both busy: reuse the one that is fading, else the older
        {
            v = vo_[0].killing ? &vo_[0] : vo_[1].killing ? &vo_[1] : (old == &vo_[0] ? &vo_[1] : &vo_[0]);
        }
        if (old && old != v) { old->killing = true; }
        v->note = note; v->mult = mult;
        v->slip = slipRatio();
        const float hz = targetHz(*v);
        v->D = v->Dt = v->wantP = std::clamp(fs_ / hz, 4.0f, (float)(kDL - 8));
        // seed one period of the loop with a sine, so the loop sits at its size at once and BLOOM alone sets the level
        const int len = (int)std::ceil(v->D) + 4;
        for (int k = 1; k <= len; ++k) v->buf[(v->w - k) & (kDL - 1)] = 0.6f * std::sin(-2.0f * kPi * (float)k / v->D);
        v->x1 = v->x2 = v->y1 = v->y2 = 0.0f;
        v->corr = 1.0f; v->prevU = 0.0f; v->lastF = 0.0f; v->since = 0; v->haveCross = false;
        v->ix1 = v->ix2 = v->iy1 = v->iy2 = 0.0f;
        coefs(*v);
        v->phase = std::clamp(bloomFrom, 0.0f, 1.0f);
        v->rate = 1.0f / std::max(1.0f, onsetSec() * fs_);
        v->rel = 1.0f; v->kill = 1.0f; v->killing = false; v->alive = true;
        v->ms = 0.18f;
        v->ref = std::min(ref, 1.0f);
    }

    void coefs(Voice& v) const
    {
        const float hz = fs_ / v.D;
        bpCoefs(hz, fs_, 2.5f, v.b0, v.a1, v.a2);
        bpCoefs(hz, fs_, 6.0f, v.ib0, v.ia1, v.ia2);
    }

    // ---------------------------------------------------------------------------------------------- control rate
    void control(const Settings& s, bool bend, float sway)
    {
        // SWAY: the player moving about in front of the amp (pitch a few cents, level a few dB)
        swayT_ -= kCR;
        if (swayT_ <= 0)
        {
            swayT_ = (int)(fs_ / (0.25f + 0.6f * sway) * (0.6f + 0.8f * rng_.uni()));
            swPt_ = rng_.bi(); swAt_ = rng_.bi();
        }
        const float sa = onePole(0.8f, fs_ / (float)kCR);
        swP_ = sa * swP_ + (1.0f - sa) * swPt_;
        swA_ = sa * swA_ + (1.0f - sa) * swAt_;
        swayAmp_ = dbToLin(4.0f * sway * swA_);
        float cents = 12.0f * sway * swP_;
        if (bend && s.bFinger > 0.0f)   // BENT Finger: a fingertip on the board: the pitch wanders with how hard you play
        {
            fingPh_ += 0.55f * kCR / fs_; if (fingPh_ >= 1.0f) fingPh_ -= 1.0f;
            cents += 45.0f * (s.bFinger / 100.0f) * std::sin(2.0f * kPi * fingPh_) * std::min(1.0f, 4.0f * eS_ + 0.3f);
        }
        const float detune = std::pow(2.0f, -cents / 1200.0f);
        const float gl = std::pow(glideA_, (float)kCR);
        for (Voice& v : vo_)
        {
            if (!v.alive) continue;
            v.Dt = std::clamp(fs_ / targetHz(v), 4.0f, (float)(kDL - 8));
            v.wantP = v.Dt * detune;
            const float tgt = std::clamp(v.wantP * v.corr, 4.0f, (float)(kDL - 8));
            v.D = gl * v.D + (1.0f - gl) * tgt;
            coefs(v);
        }
        // NATURAL types wander: now and then the howl moves to another harmonic
        if (s.engage && (s.type == kNatLow || s.type == kNatHigh))
        {
            hopLeft_ -= kCR;
            if (hopLeft_ <= 0)
            {
                hopLeft_ = (int)((1.5f + 2.5f * rng_.uni()) * fs_);
                Voice* v = activeMut();
                if (v && v->phase >= 1.0f && !releasing_ && rng_.uni() < 0.4f)
                {
                    const float mult = pickNatural(mtof(v->note), s.type, v->mult);
                    if (mult != v->mult) startVoice(v->note, mult, v->ref, 0.35f);
                }
            }
        }
        // BENT Slip during a note: the tracker jumps
        if (bend && s.bSlip > 0.0f && s.engage)
        {
            Voice* v = activeMut();
            if (v && v->phase >= 1.0f && bRng_.uni() < 0.5f * (s.bSlip / 100.0f) * (float)kCR / fs_)   // about one jump every 2 s at full
                startVoice(v->note, v->mult, v->ref, 0.6f);
        }
    }

    // --------------------------------------------------------------------------------------------- BENT, bus side
    void busBends(const Settings& s, float& l, float& r)
    {
        if (s.bStarve > 0.0f)   // BENT Starve: the supply sags with the howl and sputters
        {
            const float st = s.bStarve / 100.0f;
            if (--sputT_ <= 0)
            {
                sputT_ = (int)(0.004f * fs_);
                sputTgt_ = bRng_.uni() < 0.35f * st ? 0.0f : 1.0f;
            }
            sputG_ += (sputTgt_ - sputG_) * 0.02f;
            const float rail = 1.0f - 0.75f * st;
            l = rail * sat(l / rail) * sputG_;
            r = rail * sat(r / rail) * sputG_;
        }
        if (s.bCone == 1)   // Torn cone: a rattle on the loud half-cycles
        {
            const float nz = bRng_.bi();
            l += 0.35f * std::max(0.0f, std::fabs(l) - 0.15f) * nz;
            r += 0.35f * std::max(0.0f, std::fabs(r) - 0.15f) * nz;
        }
        else if (s.bCone == 2)   // Blown cone: lopsided, farty
        {
            l = 0.55f * (sat(2.5f * (l + 0.12f)) - sat(0.3f));
            r = 0.55f * (sat(2.5f * (r + 0.12f)) - sat(0.3f));
        }
        if (s.bXtal > 0.0f)   // Xtal: the slowed clock aliases (sample and hold)
        {
            const int hold = 1 + (int)(s.bXtal / 100.0f * 7.0f);
            if (++shN_ >= hold) { shN_ = 0; shL_ = l; shR_ = r; }
            l = shL_; r = shR_;
        }
    }

    // ---------------------------------------------------------------------------------------------- pitch tracker
    void trackFeed(float x)
    {
        decAcc_ += x;
        if (++decN_ < dec_) return;
        decBuf_[decW_ & (kDecLen - 1)] = decAcc_ / (float)dec_;
        ++decW_; decN_ = 0; decAcc_ = 0.0f;
        if (++decSince_ < 120) return;
        decSince_ = 0;
        analyse();
        retrack();
    }

    // follow a new note while one is howling: a small move glides, a new note re-blooms
    void retrack()
    {
        const Settings& s = cur_;
        if (!s.engage || s.track == kKeyNote || f0_ <= 0.0f) { changeCount_ = 0; return; }
        Voice* v = activeMut();
        if (!v || releasing_ || startLeft_ >= 0) { changeCount_ = 0; return; }
        const float note = playedNote();
        const float d = std::fabs(note - v->note);
        if (d >= 1.5f)
        {
            if (++changeCount_ >= 2)
            {
                changeCount_ = 0;
                const float mult = s.type <= kFifth ? typeMult(s.type) : pickNatural(mtof(note), s.type, 0.0f);
                startVoice(note, mult, std::max(v->ref, std::min(pk_, 1.0f)), 0.0f);
            }
        }
        else
        {
            changeCount_ = 0;
            if (d > 0.05f) v->note = note;   // glide
        }
    }

    void analyse()
    {
        constexpr int W = 192, maxLag = 240, minLag = 11;   // 50 .. 1090 Hz
        const int base = decW_ - (W + maxLag);
        auto at = [&](int i) { return decBuf_[(base + i) & (kDecLen - 1)]; };
        float energy = 0.0f;
        for (int j = 0; j < W; ++j) energy += at(j) * at(j);
        float found = 0.0f;
        if (energy > 1e-6f * (float)W)
        {
            float d[maxLag + 2];
            float run = 0.0f;
            d[0] = 1.0f;
            int best = -1;
            for (int t = 1; t <= maxLag + 1; ++t)
            {
                float acc = 0.0f;
                for (int j = 0; j < W; ++j) { const float df = at(j) - at(j + t); acc += df * df; }
                run += acc;
                d[t] = run > 0.0f ? acc * (float)t / run : 1.0f;
            }
            for (int t = minLag; t <= maxLag; ++t)
                if (d[t] < 0.18f)
                {
                    while (t + 1 <= maxLag && d[t + 1] < d[t]) ++t;
                    best = t;
                    break;
                }
            if (best > 0) found = refine((float)best * (float)dec_);
        }
        if (found > 0.0f) { f0_ = fs_ / found; lastGood_ = f0_; misses_ = 0; }
        else if (++misses_ > 3) f0_ = 0.0f;
    }

    float refine(float guess) const
    {
        const int W = std::min((int)(0.012f * fs_), 1024);
        const int g0 = (int)std::lround(guess), span = dec_ + 1;
        if (W + g0 + span + 4 >= kHist) return guess;
        auto at = [&](int i) { return hist_[(histW_ - 1 - i) & (kHist - 1)]; };
        float vals[64];
        const int n = std::min(2 * span + 3, 64);
        float bestV = 1e30f; int bestK = 0;
        for (int k = 0; k < n; ++k)
        {
            const int lag = std::max(2, g0 - span - 1 + k);
            float acc = 0.0f;
            for (int j = 0; j < W; ++j) { const float df = at(j) - at(j + lag); acc += df * df; }
            vals[k] = acc;
            if (acc < bestV) { bestV = acc; bestK = k; }
        }
        const float lag0 = (float)std::max(2, g0 - span - 1 + bestK);
        if (bestK <= 0 || bestK >= n - 1) return lag0;
        const float den = vals[bestK - 1] - 2.0f * bestV + vals[bestK + 1];
        const float off = den > 0.0f ? 0.5f * (vals[bestK - 1] - vals[bestK + 1]) / den : 0.0f;
        return lag0 + std::clamp(off, -0.5f, 0.5f);
    }

    Settings cur_;
    float fs_ = 48000.0f, decFs_ = 12000.0f;
    Voice vo_[2];
    float hist_[kHist];
    float decBuf_[kDecLen];
    int histW_ = 0, decW_ = 0, decN_ = 0, decSince_ = 0, dec_ = 4;
    float decAcc_ = 0.0f;
    float f0_ = 0.0f, lastGood_ = 0.0f;
    int misses_ = 0, changeCount_ = 0;
    // coefficients
    float hpA_ = 0, cabA_ = 0, dcA_ = 0, fAtk_ = 0, fRel_ = 0, gAtk_ = 0, gRel_ = 0, sAtk_ = 0, sRel_ = 0, pkRel_ = 0, msA_ = 0, gainSm_ = 0,
          glideA_ = 0, limRel_ = 0, relCoef_ = 0, recover_ = 0, killStep_ = 0, fadeStep_ = 0;
    int holdoff_ = 0;
    // state
    float hpS_ = 0, hpX_ = 0, eF_ = 0, eS_ = 0, eG_ = 0, pk_ = 0;
    bool gate_ = false;
    int holdLeft_ = 0, capLeft_ = 0, startLeft_ = -1, hangLeft_ = -1;
    float capPeak_ = 0;
    bool releasing_ = false;
    float lp1_[2] = {}, lp2_[2] = {}, cab_[2] = {}, cabX_[2] = {};
    float lim_ = 1.0f;
    int crCount_ = 0;
    Rng rng_, bRng_;
    int swayT_ = 0;
    float swP_ = 0, swA_ = 0, swPt_ = 0, swAt_ = 0, swayAmp_ = 1.0f;
    int hopLeft_ = 0;
    float gSm_ = 0;
    float engageFade_ = 1.0f;
    bool lastEngage_ = true, momRelease_ = false;
    float fbPrev_ = 0;
    int shN_ = 0; float shL_ = 0, shR_ = 0;
    int sputT_ = 0; float sputG_ = 1.0f, sputTgt_ = 1.0f;
    float humPh_ = 0, fingPh_ = 0;
};

}  // namespace hwl
