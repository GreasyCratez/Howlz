// DSP tests for src/howl_engine.h and the factory programs in src/howl_programs.h (no plugin framework).
// Build: python tools/run_tests.py (or tools/build_all.py). On Linux, tools/check_linux.sh runs it under ASan/UBSan.
//
// What it checks: bypass is the input bit for bit; GAIN 0 is the input bit for bit; Bend off is bit-identical whatever
// the bends say; every TYPE howls at its harmonic within a few cents (44.1, 48 and 96 kHz); ONSET and SYNC set the
// bloom time; Scale snaps and Key follows the ROOT; the natural types pick only their own harmonics and more than one;
// HANG holds and releases; MOMENTARY holds while engaged and releases to an exact bypass; the howl never runs away (hot
// input, full drive: the bus stays under -1.4 dBFS, the output under full scale); WIDTH, DRIVE; in-place buffers; the
// defaults and every factory program level-matched, finite, under full scale and not silent; a 30 s fuzz; a CPU figure.
#include "howl_engine.h"
#include "howl_params.h"
#include "howl_programs.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <memory>
#include <string>
#include <vector>

using namespace hwl;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static float FS = 48000.0f;
static const int B = 128;
using Sig = std::vector<float>;

struct Run
{
    std::unique_ptr<Engine> e{ new Engine() };
    Sig L, R;
    explicit Run(const Settings& s, float fs = FS) { e->set(s); e->prepare(fs); }
    void feed(const Sig& in, const Settings& s, int block = B)
    {
        const int n = (int)in.size();
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
        for (int i = 0; i < n; i += block)
        {
            const int m = std::min(block, n - i);
            e->set(s);
            e->process(in.data() + i, in.data() + i, L.data() + i, R.data() + i, m);
        }
    }
    static float rms(const Sig& x, int from, int to)
    {
        double a = 0;
        from = std::max(0, from); to = std::min((int)x.size(), to);
        for (int i = from; i < to; ++i) a += (double)x[(size_t)i] * x[(size_t)i];
        return (float)std::sqrt(a / std::max(1, to - from));
    }
    float rmsLR(int from, int to) const { const float a = rms(L, from, to), b = rms(R, from, to); return std::sqrt(0.5f * (a * a + b * b)); }
    float peak() const { float p = 0; for (size_t i = 0; i < L.size(); ++i) p = std::max(p, std::max(std::fabs(L[i]), std::fabs(R[i]))); return p; }
    bool finite(float lim = 1.0001f) const
    {
        for (size_t i = 0; i < L.size(); ++i)
            if (!std::isfinite(L[i]) || !std::isfinite(R[i]) || std::fabs(L[i]) > lim || std::fabs(R[i]) > lim) return false;
        return true;
    }
};

static float db(float a) { return 20.0f * std::log10(std::max(a, 1e-9f)); }
static int sec(float s) { return (int)(s * FS); }

// ---------------------------------------------------------------------------------------------------- test signals
// A plucked string (Karplus-Strong) at a frequency: a guitar or a sampled pluck.
static void addPluck(Sig& x, int at, float hz, float amp, float dur, uint32_t seed, float fs = FS)
{
    const int len = std::max(2, (int)std::lround(fs / hz));
    std::vector<float> d((size_t)len);
    Rng g(seed);
    for (auto& v : d) v = g.bi();
    const int n = (int)(dur * fs);
    float prev = 0.0f;
    for (int i = 0; i < n && at + i < (int)x.size(); ++i)
    {
        const size_t k = (size_t)(i % len);
        const float y = d[k];
        d[k] = 0.996f * 0.5f * (y + prev);
        prev = y;
        x[(size_t)(at + i)] += amp * y;
    }
}
// A drum hit: a pitched-down sine thump plus a noise burst (kick-ish when noise is low, snare-ish when high).
static void addDrum(Sig& x, int at, float noise, float amp, uint32_t seed)
{
    Rng g(seed);
    float ph = 0.0f;
    for (int i = 0; i < sec(0.4f) && at + i < (int)x.size(); ++i)
    {
        const float t = (float)i / FS;
        const float hz = 50.0f + 120.0f * std::exp(-t * 30.0f);
        ph += hz / FS;
        const float body = std::sin(2.0f * kPi * ph) * std::exp(-t * 9.0f);
        const float nz = g.bi() * std::exp(-t * 25.0f);
        x[(size_t)(at + i)] += amp * ((1.0f - noise) * body + noise * nz);
    }
}
// A saw synth note with a gentle envelope.
static void addSaw(Sig& x, int at, float hz, float amp, float dur)
{
    float ph = 0.0f;
    for (int i = 0; i < sec(dur) && at + i < (int)x.size(); ++i)
    {
        ph += hz / FS; if (ph >= 1.0f) ph -= 1.0f;
        const float t = (float)i / FS;
        const float env = std::min(1.0f, t / 0.01f) * std::min(1.0f, (dur - t) / 0.05f);
        x[(size_t)(at + i)] += amp * env * (2.0f * ph - 1.0f);
    }
}

static Sig guitarRiff(float len = 6.0f)
{
    Sig x((size_t)sec(len), 0.0f);
    const float notes[] = { 110.0f, 146.83f, 164.81f, 110.0f, 196.0f, 220.0f };
    for (int k = 0; k < 6; ++k) addPluck(x, sec(0.9f * (float)k), notes[k], 0.45f, 0.9f, 100u + (uint32_t)k);
    return x;
}
static Sig drumLoop(float len = 6.0f)
{
    Sig x((size_t)sec(len), 0.0f);
    for (int k = 0; k < 12; ++k) addDrum(x, sec(0.5f * (float)k), (k % 2) ? 0.8f : 0.1f, 0.6f, 7u + (uint32_t)k);
    return x;
}
static Sig synthLine(float len = 6.0f)
{
    Sig x((size_t)sec(len), 0.0f);
    const float notes[] = { 130.81f, 155.56f, 196.0f, 174.61f };
    for (int k = 0; k < 4; ++k) addSaw(x, sec(1.4f * (float)k), notes[k], 0.3f, 1.3f);
    return x;
}

// the strongest frequency within +-1.5 semitones of a guess, in 2-cent steps (Goertzel), and its level against the
// band around it
static float peakHz(const Sig& y, int from, int to, float guess, float fs = FS)
{
    float best = guess, bestE = -1.0f;
    for (int c = -150; c <= 150; c += 2)
    {
        const float hz = guess * std::pow(2.0f, (float)c / 1200.0f);
        const float k = 2.0f * std::cos(2.0f * kPi * hz / fs);
        float s1 = 0, s2 = 0;
        for (int i = from; i < to; ++i) { const float s0 = y[(size_t)i] + k * s1 - s2; s2 = s1; s1 = s0; }
        const float e = s1 * s1 + s2 * s2 - k * s1 * s2;
        if (e > bestE) { bestE = e; best = hz; }
    }
    return best;
}
static float cents(float a, float b) { return 1200.0f * std::log2(a / b); }
static float bandEnergy(const Sig& y, int from, int to, float hz, float fs = FS)
{
    const float k = 2.0f * std::cos(2.0f * kPi * hz / fs);
    float s1 = 0, s2 = 0;
    for (int i = from; i < to; ++i) { const float s0 = y[(size_t)i] + k * s1 - s2; s2 = s1; s1 = s0; }
    const float len = (float)(to - from);
    return (s1 * s1 + s2 * s2 - k * s1 * s2) / (len * len);
}

// the loudest 400 ms of a signal (RMS): how loud it feels at its loudest
static float loudest(const Sig& a, const Sig* b = nullptr)
{
    const int w = sec(0.4f), hop = sec(0.05f);
    float best = 0.0f;
    for (int i = 0; i + w <= (int)a.size(); i += hop)
    {
        float r = Run::rms(a, i, i + w);
        if (b) { const float r2 = Run::rms(*b, i, i + w); r = std::sqrt(0.5f * (r * r + r2 * r2)); }
        best = std::max(best, r);
    }
    return best;
}

static Settings quiet()   // the defaults without the wander, for the pitch tests
{
    Settings s;
    s.sway = 0.0f; s.width = 0.0f;
    return s;
}

int main()
{
    // ------------------------------------------------------------------------------------------- bypass and dry
    {
        const Sig x = guitarRiff(3.0f);
        Settings s; s.engage = false;
        Run r(s); r.feed(x, s);
        bool same = true;
        for (size_t i = 0; i < x.size(); ++i) same = same && r.L[i] == x[i] && r.R[i] == x[i];
        CHECK(same, "bypass is not the input bit for bit");
        Settings g; g.gain = 0.0f;
        Run r2(g); r2.feed(x, g);
        same = true;
        for (size_t i = 0; i < x.size(); ++i) same = same && r2.L[i] == x[i] && r2.R[i] == x[i];
        CHECK(same, "GAIN 0 with DRY on is not the input bit for bit");
        // engage off after a howl: the bypass is exact once the fade has run
        Settings on; Run r3(on);
        Sig y = guitarRiff(3.0f);
        const int half = (int)y.size() / 2;
        r3.L.assign(y.size(), 0.0f); r3.R.assign(y.size(), 0.0f);
        for (int i = 0; i < (int)y.size(); i += B)
        {
            Settings t = on; t.engage = i < half;
            r3.e->set(t);
            r3.e->process(&y[(size_t)i], &y[(size_t)i], &r3.L[(size_t)i], &r3.R[(size_t)i], std::min(B, (int)y.size() - i));
        }
        same = true;
        for (int i = half + sec(0.02f); i < (int)y.size(); ++i) same = same && r3.L[(size_t)i] == y[(size_t)i];
        CHECK(same, "latching ENGAGE off is not an exact bypass after 20 ms");
    }

    // ------------------------------------------------------------------------------------------- Bend off
    {
        const Sig sigs[3] = { guitarRiff(4.0f), drumLoop(4.0f), synthLine(4.0f) };
        Rng g(99u);
        for (int t = 0; t < kNumTypes; ++t)
            for (int tr = 0; tr < 3; ++tr)
            {
                Settings a; a.type = t; a.track = tr;
                Settings b = a;
                b.bSlip = 100 * g.uni(); b.bLeak = 100 * g.uni(); b.bXtal = 100 * g.uni(); b.bBitRot = 100 * g.uni();
                b.bStarve = 100 * g.uni(); b.bFinger = 100 * g.uni(); b.bCone = (int)(g.next() % 3u);
                Run ra(a), rb(b);
                ra.feed(sigs[tr], a); rb.feed(sigs[tr], b);
                bool same = true;
                for (size_t i = 0; i < ra.L.size(); ++i) same = same && ra.L[i] == rb.L[i] && ra.R[i] == rb.R[i];
                CHECK(same, "Bend off is not bit-identical (type %d, track %d)", t, tr);
            }
    }

    // ------------------------------------------------------------------------------------------- TYPE pitches
    float worstCents = 0.0f;
    for (float fs : { 44100.0f, 48000.0f, 96000.0f })
    {
        const float save = FS; FS = fs;
        const float mult[5] = { 0.5f, 1.0f, 2.0f, 3.0f, 5.0f };
        for (int t = 0; t < 5; ++t)
        {
            Settings s = quiet(); s.type = t; s.dry = false; s.onset = 0.2f; s.hang = 1.0f;
            Sig x((size_t)sec(3.0f), 0.0f);
            addPluck(x, 0, 110.0f, 0.5f, 3.0f, 5u, fs);
            Run r(s, fs); r.feed(x, s);
            const float want = 110.0f * mult[t];
            const float got = peakHz(r.L, sec(1.2f), sec(2.6f), want, fs);
            worstCents = std::max(worstCents, std::fabs(cents(got, want)));
            CHECK(std::fabs(cents(got, want)) < 12.0f, "type %d at %.0f Hz: howl at %.2f Hz, want %.2f", t, (double)fs, (double)got, (double)want);
            const float lvl = r.rms(r.L, sec(1.2f), sec(2.6f));
            CHECK(lvl > 0.05f, "type %d at %.0f Hz: no howl (%.1f dB)", t, (double)fs, (double)db(lvl));
        }
        FS = save;
    }
    std::printf("  TYPE pitch: worst %.1f cents off (5 types x 44.1 / 48 / 96 kHz)\n", (double)worstCents);

    // ------------------------------------------------------------------------------------------- ONSET and SYNC
    {
        auto riseTime = [](const Settings& s) {
            Sig x((size_t)sec(5.0f), 0.0f);
            addPluck(x, 0, 110.0f, 0.5f, 5.0f, 3u);
            Run r(s); r.feed(x, s);
            const float fin = r.rms(r.L, sec(4.0f), sec(4.8f));
            for (int i = 0; i + sec(0.02f) < sec(4.0f); i += sec(0.01f))
                if (r.rms(r.L, i, i + sec(0.02f)) > 0.5f * fin) return (float)i / FS;
            return 99.0f;
        };
        Settings s = quiet(); s.dry = false; s.hang = 5.0f;
        s.onset = 0.3f; const float t1 = riseTime(s);
        s.onset = 1.5f; const float t2 = riseTime(s);
        CHECK(t1 < 0.45f && t2 > 1.2f && t2 < 1.75f, "ONSET: half level at %.2f s (0.3 s) and %.2f s (1.5 s)", (double)t1, (double)t2);
        s.onset = 0.2f; s.sync = 4; s.tempoValid = true; s.bpm = 120.0f;   // 1/2 note at 120 = 1 s
        const float t3 = riseTime(s);
        CHECK(t3 > 0.8f && t3 < 1.2f, "SYNC 1/2 at 120 BPM: half level at %.2f s, want about 1 s", (double)t3);
        s.tempoValid = false;   // no tempo from the host: the ONSET knob
        const float t4 = riseTime(s);
        CHECK(t4 < 0.35f, "SYNC with no host tempo: half level at %.2f s, want the knob's 0.2 s", (double)t4);
    }

    // ------------------------------------------------------------------------------------------- TRACK modes
    {
        Settings s = quiet(); s.dry = false; s.onset = 0.15f; s.hang = 2.0f; s.type = kFirst;
        Sig x((size_t)sec(3.0f), 0.0f);
        addPluck(x, 0, 113.0f, 0.5f, 3.0f, 11u);   // A2 about 48 cents sharp
        s.track = kTrack;
        Run a(s); a.feed(x, s);
        const float fa = peakHz(a.L, sec(1.0f), sec(2.5f), 113.0f);
        CHECK(std::fabs(cents(fa, 113.0f)) < 12.0f, "Track: %.2f Hz, want 113", (double)fa);
        s.track = kScaleSnap; s.root = 9; s.scale = 1;   // A minor
        Run b(s); b.feed(x, s);
        const float fb = peakHz(b.L, sec(1.0f), sec(2.5f), 110.0f);
        CHECK(std::fabs(cents(fb, 110.0f)) < 6.0f, "Scale: %.2f Hz, want A2 110", (double)fb);
        // Key: a drum (no pitch) howls at the ROOT note
        Sig d((size_t)sec(3.0f), 0.0f);
        addDrum(d, 0, 0.6f, 0.7f, 3u);
        Settings k = quiet(); k.dry = false; k.track = kKeyNote; k.root = 0; k.octave = 2; k.type = kSecond; k.onset = 0.1f;
        k.hang = 2.0f;
        Run c(k); c.feed(d, k);
        const float want = mtof(36.0f) * 2.0f;
        const float fc = peakHz(c.L, sec(0.6f), sec(1.6f), want);
        CHECK(std::fabs(cents(fc, want)) < 8.0f, "Key: drum howls at %.2f Hz, want %.2f", (double)fc, (double)want);
        CHECK(c.rms(c.L, sec(0.6f), sec(1.6f)) > 0.03f, "Key: the drum hit does not howl");
    }

    // ------------------------------------------------------------------------------------------- natural types
    {
        int seenLow[9] = {}, seenHigh[9] = {};
        for (int trial = 0; trial < 24; ++trial)
        {
            Sig x((size_t)sec(0.6f), 0.0f);
            addPluck(x, 0, 110.0f, 0.5f, 0.6f, 200u + (uint32_t)trial);
            for (int nat = 0; nat < 2; ++nat)
            {
                Settings s = quiet(); s.type = nat ? kNatHigh : kNatLow; s.onset = 0.1f;
                Run r(s);
                // a different random state per trial: run some silence of different length first
                Sig pre((size_t)(trial * 997), 0.0f);
                r.feed(pre, s);
                r.feed(x, s);
                const int h = (int)std::lround(r.e->voiceMult());
                if (h >= 0 && h <= 8) (nat ? seenHigh : seenLow)[h]++;
            }
        }
        int kindsLow = 0, kindsHigh = 0;
        for (int h = 0; h <= 8; ++h) { kindsLow += seenLow[h] > 0; kindsHigh += seenHigh[h] > 0; }
        CHECK(seenLow[0] == 0 && seenLow[5] + seenLow[6] + seenLow[7] + seenLow[8] == 0, "Nat Low used a harmonic above the 4th");
        CHECK(seenHigh[0] + seenHigh[1] + seenHigh[7] == 0, "Nat High used a harmonic it does not have");
        CHECK(kindsLow >= 2 && kindsHigh >= 2, "the natural types always pick the same harmonic (low %d kinds, high %d)", kindsLow, kindsHigh);
    }

    // ------------------------------------------------------------------------------------------- HANG and release
    {
        Sig x((size_t)sec(8.0f), 0.0f);
        addSaw(x, 0, 110.0f, 0.4f, 1.0f);   // a note that stops dead at 1 s
        Settings s = quiet(); s.dry = false; s.onset = 0.1f; s.hang = 1.0f;
        Run r(s); r.feed(x, s);
        const float during = r.rms(r.L, sec(1.4f), sec(1.6f));
        const float after = r.rms(r.L, sec(3.0f), sec(3.5f));
        CHECK(during > 0.03f, "HANG 1 s: the howl stopped with the note (%.1f dB)", (double)db(during));
        CHECK(after < 1e-4f, "HANG 1 s: still howling 2 s after the note (%.1f dB)", (double)db(after));
        s.hang = kHangHold;
        Run h(s); h.feed(x, s);
        CHECK(h.rms(h.L, sec(7.0f), sec(7.9f)) > 0.03f, "HANG Hold: the howl did not hold");
    }

    // ------------------------------------------------------------------------------------------- MOMENTARY
    {
        Sig x((size_t)sec(6.0f), 0.0f);
        addSaw(x, 0, 110.0f, 0.3f, 6.0f);   // a held note
        Settings s = quiet(); s.momentary = true; s.engage = false; s.onset = 0.2f; s.dry = true;
        Run r(s);
        r.L.assign(x.size(), 0.0f); r.R.assign(x.size(), 0.0f);
        for (int i = 0; i < (int)x.size(); i += B)
        {
            Settings t = s; t.engage = i >= sec(1.0f) && i < sec(3.0f);   // held from 1 s to 3 s
            r.e->set(t);
            r.e->process(&x[(size_t)i], &x[(size_t)i], &r.L[(size_t)i], &r.R[(size_t)i], std::min(B, (int)x.size() - i));
        }
        bool before = true, after = true;
        for (int i = 0; i < sec(1.0f); ++i) before = before && r.L[(size_t)i] == x[(size_t)i];
        for (int i = sec(4.0f); i < (int)x.size(); ++i) after = after && r.L[(size_t)i] == x[(size_t)i];
        CHECK(before, "MOMENTARY: not the input before the switch is held");
        CHECK(after, "MOMENTARY: not the input 1 s after the switch is let go");
        Sig diff(x.size());
        for (size_t i = 0; i < x.size(); ++i) diff[i] = r.L[i] - x[i];
        CHECK(Run::rms(diff, sec(2.0f), sec(2.9f)) > 0.03f, "MOMENTARY: no howl while held");
    }

    // ------------------------------------------------------------------------------------------- level safety
    {
        Sig hot((size_t)sec(6.0f), 0.0f);
        Rng g(5u);
        for (int i = 0; i < (int)hot.size(); ++i)
        {
            const float t = (float)i / FS;
            hot[(size_t)i] = t < 3.0f ? (std::sin(2.0f * kPi * 82.4f * t) > 0.0f ? 1.0f : -1.0f) : g.bi();
        }
        for (int t = 0; t < kNumTypes; ++t)
        {
            Settings s; s.type = t; s.gain = 100.0f; s.drive = 100.0f; s.level = 6.0f; s.width = 100.0f; s.sway = 100.0f;
            s.onset = 0.02f; s.hang = kHangHold;
            Run r(s); r.feed(hot, s);
            CHECK(r.finite(1.0f), "hot input, type %d: over full scale or not finite (peak %.3f)", t, (double)r.peak());
            s.dry = false; s.level = 0.0f;
            Run w(s); w.feed(hot, s);
            CHECK(w.peak() <= kBusCeil + 1e-3f, "hot input, type %d: the howl alone peaks at %.3f, over the bus ceiling", t, (double)w.peak());
        }
    }

    // ------------------------------------------------------------------------------------------- WIDTH, DRIVE
    {
        Sig x((size_t)sec(3.0f), 0.0f);
        addPluck(x, 0, 110.0f, 0.5f, 3.0f, 3u);
        Settings s = quiet(); s.dry = false; s.onset = 0.1f; s.hang = 2.0f;
        Run a(s); a.feed(x, s);
        bool mono = true;
        for (size_t i = 0; i < x.size(); ++i) mono = mono && a.L[i] == a.R[i];
        CHECK(mono, "WIDTH 0: left and right differ");
        s.width = 100.0f;
        Run b(s); b.feed(x, s);
        double lr = 0, ll = 0, rr = 0;
        for (int i = sec(1.0f); i < sec(2.5f); ++i) { lr += b.L[(size_t)i] * b.R[(size_t)i]; ll += b.L[(size_t)i] * b.L[(size_t)i]; rr += b.R[(size_t)i] * b.R[(size_t)i]; }
        const double corr = lr / std::sqrt(ll * rr + 1e-20);
        CHECK(corr < 0.6 && corr > 0.0, "WIDTH 100: correlation %.2f (want wide but mono-safe)", corr);
        // DRIVE: more harmonics, about the same level
        s.width = 0.0f; s.drive = 0.0f; s.tone = 100.0f;
        Run c(s); c.feed(x, s);
        s.drive = 100.0f;
        Run d(s); d.feed(x, s);
        const float f = 220.0f;
        const float h0 = bandEnergy(c.L, sec(1.0f), sec(2.5f), 3.0f * f) / bandEnergy(c.L, sec(1.0f), sec(2.5f), f);
        const float h1 = bandEnergy(d.L, sec(1.0f), sec(2.5f), 3.0f * f) / bandEnergy(d.L, sec(1.0f), sec(2.5f), f);
        CHECK(h1 > 4.0f * h0, "DRIVE: the third harmonic did not grow (%.1f dB vs %.1f dB)", (double)(10 * std::log10(h1)), (double)(10 * std::log10(h0)));
        const float lc = c.rms(c.L, sec(1.0f), sec(2.5f)), ld = d.rms(d.L, sec(1.0f), sec(2.5f));
        CHECK(std::fabs(db(ld / lc)) < 3.0f, "DRIVE moves the level by %.1f dB", (double)db(ld / lc));
    }

    // ------------------------------------------------------------------------------------------- in place
    {
        const Sig x = guitarRiff(2.0f);
        Settings s;
        Run a(s); a.feed(x, s);
        Engine e; e.set(s); e.prepare(FS);
        Sig l = x, r = x;
        for (int i = 0; i < (int)x.size(); i += B) e.process(&l[(size_t)i], &r[(size_t)i], &l[(size_t)i], &r[(size_t)i], std::min(B, (int)x.size() - i));
        bool same = true;
        for (size_t i = 0; i < x.size(); ++i) same = same && l[i] == a.L[i] && r[i] == a.R[i];
        CHECK(same, "in-place processing differs");
    }

    // ------------------------------------------------------------------------------------------- level match, programs
    {
        const Sig sigs[3] = { guitarRiff(), drumLoop(), synthLine() };
        const char* names[3] = { "guitar", "drums", "synth" };
        float in[3];
        for (int k = 0; k < 3; ++k) in[k] = loudest(sigs[k]);
        for (int k = 0; k < 3; ++k)
        {
            Settings s;
            Run r(s); r.feed(sigs[k], s);
            const float d = db(loudest(r.L, &r.R) / in[k]);
            std::printf("  defaults on %-6s: %+.1f dB at the loudest moment\n", names[k], (double)d);
            CHECK(d > -2.0f && d < 2.5f, "defaults on %s: %+.1f dB against bypass", names[k], (double)d);
        }
        int idx = 0;
        for (const auto& p : hwp::programs())
        {
            const std::vector<float> v = hwp::programValues(p);
            Settings s = hwp::toSettings(v.data());
            s.tempoValid = true; s.bpm = 96.0f;
            std::string line;
            for (int k = 0; k < 3; ++k)
            {
                Run r(s); r.feed(sigs[k], s);
                const float d = db(loudest(r.L, &r.R) / in[k]);
                char buf[64]; std::snprintf(buf, sizeof buf, " %s %+5.1f", names[k], (double)d); line += buf;
                CHECK(r.finite(1.0f), "program %d \"%s\" on %s: not finite or over full scale", idx, p.name, names[k]);
                CHECK(r.peak() < 0.98f, "program %d \"%s\" on %s: peak %.3f", idx, p.name, names[k], (double)r.peak());
                CHECK(r.rmsLR(0, (int)r.L.size()) > 1e-3f, "program %d \"%s\" on %s: silent", idx, p.name, names[k]);
                CHECK(d > -5.0f && d < 4.0f, "program %d \"%s\" on %s: %+.1f dB against bypass", idx, p.name, names[k], (double)d);
            }
            std::printf("  %2d %-26s%s\n", idx, p.name, line.c_str());
            ++idx;
        }
        CHECK(idx >= 11 && idx <= 30, "%d programs", idx);
    }

    // ------------------------------------------------------------------------------------------- fuzz
    {
        Rng g(1234u);
        Engine e; e.prepare(FS);
        const int n = sec(30.0f);
        Sig l(B), r(B);
        float worst = 0.0f;
        bool ok = true;
        Sig src((size_t)n, 0.0f);
        for (int k = 0; k < 60; ++k)
        {
            const int at = (int)(g.uni() * (float)(n - sec(1.0f)));
            if (k % 3 == 0) addPluck(src, at, 60.0f + 900.0f * g.uni(), g.uni(), 1.0f, (uint32_t)k + 1u);
            else if (k % 3 == 1) addDrum(src, at, g.uni(), g.uni(), (uint32_t)k + 1u);
            else addSaw(src, at, 40.0f + 2000.0f * g.uni(), g.uni(), 0.7f);
        }
        float sp = 0.0f;
        for (float v : src) sp = std::max(sp, std::fabs(v));
        for (float& v : src) v *= 0.98f / sp;
        for (int i = 0; i + B <= n; i += B)
        {
            if ((i / B) % 40 == 0)
            {
                Settings s;
                s.level = -30.0f + 36.0f * g.uni(); s.gain = 100.0f * g.uni(); s.onset = 0.02f + 6.0f * g.uni();
                s.type = (int)(g.next() % 7u); s.dry = g.uni() < 0.7f; s.momentary = g.uni() < 0.3f; s.engage = g.uni() < 0.85f;
                s.track = (int)(g.next() % 3u); s.root = (int)(g.next() % 12u); s.scale = (int)(g.next() % 7u); s.octave = (int)(g.next() % 6u);
                s.sync = (int)(g.next() % 7u); s.hang = 10.0f * g.uni(); s.drive = 100.0f * g.uni(); s.tone = 100.0f * g.uni();
                s.sway = 100.0f * g.uni(); s.width = 100.0f * g.uni(); s.sens = -60.0f + 40.0f * g.uni();
                s.bend = g.uni() < 0.5f; s.bSlip = 100 * g.uni(); s.bLeak = 100 * g.uni(); s.bXtal = 100 * g.uni();
                s.bBitRot = 100 * g.uni(); s.bStarve = 100 * g.uni(); s.bFinger = 100 * g.uni(); s.bCone = (int)(g.next() % 3u);
                s.tempoValid = g.uni() < 0.5f; s.bpm = 40.0f + 200.0f * g.uni();
                e.set(s);
            }
            e.process(&src[(size_t)i], &src[(size_t)i], l.data(), r.data(), B);
            for (int j = 0; j < B; ++j)
            {
                ok = ok && std::isfinite(l[(size_t)j]) && std::isfinite(r[(size_t)j]);
                worst = std::max(worst, std::max(std::fabs(l[(size_t)j]), std::fabs(r[(size_t)j])));
            }
        }
        CHECK(ok && worst <= 1.0f, "fuzz: finite %d, peak %.3f", (int)ok, (double)worst);
        std::printf("  fuzz 30 s: peak %.3f\n", (double)worst);
    }

    // ------------------------------------------------------------------------------------------- CPU
    {
        const Sig x = guitarRiff(10.0f);
        Settings s; s.type = kNatHigh; s.width = 100.0f; s.bend = true; s.bXtal = 30; s.bStarve = 30; s.bFinger = 30;
        Run r(s);
        const auto t0 = std::chrono::steady_clock::now();
        r.feed(x, s);
        const double el = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("  CPU: %.2f %% of one PC core at 48 kHz (10 s in %.3f s)\n", 100.0 * el / 10.0, el);
    }

    std::printf(fails ? "\n%d FAILED\n" : "\nall passed\n", fails);
    return fails ? 1 : 0;
}
