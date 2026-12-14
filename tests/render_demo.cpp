// render_demo.cpp - renders docs/demo: a guitar phrase, a drum loop and a synth line, each dry and then through a few
// Howlz programs, into one stereo WAV, so the sound can be heard before the plugin is installed. Uses the same engine and
// programs the plugin ships. Build and run (from the project folder):
//   g++ -std=c++17 -O2 -Isrc tests/render_demo.cpp -o build/render_demo && ./build/render_demo build/howlz-demo.wav
//
// SPDX-License-Identifier: MIT
#include "howl_engine.h"
#include "howl_params.h"
#include "howl_programs.h"

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

using namespace hwl;
static const float FS = 48000.0f;
static const float BPM = 96.0f;
using Sig = std::vector<float>;

static void addPluck(Sig& x, int at, float note, float amp, float dur, uint32_t seed)
{
    const int len = std::max(2, (int)std::lround(FS / mtof(note)));
    std::vector<float> d((size_t)len);
    Rng g(seed);
    for (auto& v : d) v = g.bi();
    // a softer pick: smooth the initial burst a little
    for (int pass = 0; pass < 2; ++pass)
        for (size_t k = 1; k < d.size(); ++k) d[k] = 0.5f * (d[k] + d[k - 1]);
    const int n = (int)(dur * FS);
    float prev = 0.0f;
    for (int i = 0; i < n && at + i < (int)x.size(); ++i)
    {
        const size_t k = (size_t)(i % len);
        const float y = d[k];
        d[k] = 0.998f * 0.5f * (y + prev);
        prev = y;
        const float fade = i > n - 960 ? (float)(n - i) / 960.0f : 1.0f;
        x[(size_t)(at + i)] += amp * y * fade;
    }
}

static void addDrum(Sig& x, int at, bool snare, float amp, uint32_t seed)
{
    Rng g(seed);
    float ph = 0.0f;
    for (int i = 0; i < (int)(0.5f * FS) && at + i < (int)x.size(); ++i)
    {
        const float t = (float)i / FS;
        const float hz = snare ? 190.0f + 60.0f * std::exp(-t * 40.0f) : 48.0f + 110.0f * std::exp(-t * 28.0f);
        ph += hz / FS;
        const float body = std::sin(2.0f * kPi * ph) * std::exp(-t * (snare ? 16.0f : 7.0f));
        const float nz = g.bi() * std::exp(-t * (snare ? 18.0f : 60.0f));
        x[(size_t)(at + i)] += amp * (snare ? 0.45f * body + 0.55f * nz : 0.9f * body + 0.1f * nz);
    }
}

static void addSaw(Sig& x, int at, float note, float amp, float dur)
{
    float ph = 0.0f, lp = 0.0f;
    const float hz = mtof(note);
    for (int i = 0; i < (int)(dur * FS) && at + i < (int)x.size(); ++i)
    {
        ph += hz / FS; if (ph >= 1.0f) ph -= 1.0f;
        const float t = (float)i / FS;
        const float env = std::min(1.0f, t / 0.02f) * std::min(1.0f, (dur - t) / 0.08f);
        lp += 0.25f * ((2.0f * ph - 1.0f) - lp);
        x[(size_t)(at + i)] += amp * env * lp;
    }
}

// a slow phrase in A minor: each note rings long enough for the howl to bloom
static Sig guitar()
{
    const float notes[] = { 57, 60, 64, 62, 57 };
    const float lens[] = { 1.6f, 1.6f, 1.6f, 1.6f, 4.0f };
    float t = 0.05f;
    Sig x((size_t)(11.0f * FS), 0.0f);
    for (int k = 0; k < 5; ++k) { addPluck(x, (int)(t * FS), notes[k], 0.45f, lens[k], 900u + (uint32_t)k * 17u); t += lens[k]; }
    return x;
}
// two bars of a beat at 96 BPM, then the last kick left to ring
static Sig drums()
{
    const float beat = 60.0f / BPM;
    Sig x((size_t)(9.0f * beat * FS), 0.0f);
    const int pat[8] = { 0, 1, 0, 1, 0, 1, 0, 1 };
    for (int k = 0; k < 8; ++k) addDrum(x, (int)(k * beat * FS), pat[k] == 1, 0.7f, 30u + (uint32_t)k);
    return x;
}
static Sig synth()
{
    const float notes[] = { 48, 51, 55, 53 };
    Sig x((size_t)(9.0f * FS), 0.0f);
    for (int k = 0; k < 4; ++k) addSaw(x, (int)((0.05f + 2.0f * k) * FS), notes[k], 0.3f, k == 3 ? 2.6f : 1.9f);
    return x;
}

static const hwp::ProgDef* prog(const char* name)
{
    for (const auto& p : hwp::programs()) if (std::strcmp(p.name, name) == 0) return &p;
    std::fprintf(stderr, "no program %s\n", name);
    return nullptr;
}

int main(int argc, char** argv)
{
    const char* out = argc > 1 ? argv[1] : "howlz-demo.wav";
    std::vector<float> L, R;
    const int gap = (int)(0.7f * FS);
    auto silence = [&](int n) { L.insert(L.end(), (size_t)n, 0.0f); R.insert(R.end(), (size_t)n, 0.0f); };
    auto dry = [&](const Sig& in) { for (float v : in) { L.push_back(v); R.push_back(v); } silence(gap); };
    auto run = [&](const char* name, const Sig& in, int root) {
        const hwp::ProgDef* p = prog(name);
        if (!p) return false;
        std::vector<float> v = hwp::programValues(*p);
        if (root >= 0) v[hwp::kRoot] = (float)root;
        Settings s = hwp::toSettings(v.data());
        s.tempoValid = true; s.bpm = BPM;
        Engine e; e.set(s); e.prepare(FS);
        Sig tail = in; tail.insert(tail.end(), (size_t)(1.2f * FS), 0.0f);
        const int n = (int)tail.size();
        std::vector<float> l((size_t)n), r((size_t)n);
        for (int i = 0; i < n; i += 128) e.process(tail.data() + i, tail.data() + i, l.data() + i, r.data() + i, std::min(128, n - i));
        L.insert(L.end(), l.begin(), l.end()); R.insert(R.end(), r.begin(), r.end());
        silence(gap);
        std::printf("%-26s ends at %5.1f s\n", name, (double)((float)L.size() / FS));
        return true;
    };

    const Sig g = guitar(), d = drums(), sy = synth();
    std::printf("guitar dry\n"); dry(g);
    for (const char* n : { "Init", "Front Of The Stack", "Twelfth Scream", "Natural Wander", "Bowed String" })
        if (!run(n, g, -1)) return 1;
    std::printf("drums dry\n"); dry(d);
    for (const char* n : { "Kick Into Key", "Snare Howl", "Bar Swell" })
        if (!run(n, d, 9)) return 1;
    std::printf("synth dry\n"); dry(sy);
    for (const char* n : { "Loop Halo", "Synth Lead Halo", "Bent: Climbing Leak", "Bent: Slow Crystal" })
        if (!run(n, sy, 0)) return 1;

    FILE* f = std::fopen(out, "wb");
    if (!f) return 1;
    const uint32_t frames = (uint32_t)L.size(), dataBytes = frames * 4, rate = (uint32_t)FS, byteRate = rate * 4;
    const uint16_t fmt = 1, ch = 2, align = 4, bits = 16;
    const uint32_t riffSize = 36 + dataBytes, fmtSize = 16;
    std::fwrite("RIFF", 1, 4, f); std::fwrite(&riffSize, 4, 1, f); std::fwrite("WAVEfmt ", 1, 8, f);
    std::fwrite(&fmtSize, 4, 1, f); std::fwrite(&fmt, 2, 1, f); std::fwrite(&ch, 2, 1, f); std::fwrite(&rate, 4, 1, f);
    std::fwrite(&byteRate, 4, 1, f); std::fwrite(&align, 2, 1, f); std::fwrite(&bits, 2, 1, f);
    std::fwrite("data", 1, 4, f); std::fwrite(&dataBytes, 4, 1, f);
    float pk = 0.0f;
    for (uint32_t i = 0; i < frames; ++i)
    {
        pk = std::max(pk, std::max(std::fabs(L[i]), std::fabs(R[i])));
        const int16_t a = (int16_t)std::lround(std::clamp(L[i], -1.0f, 1.0f) * 32767.0f);
        const int16_t b = (int16_t)std::lround(std::clamp(R[i], -1.0f, 1.0f) * 32767.0f);
        std::fwrite(&a, 2, 1, f); std::fwrite(&b, 2, 1, f);
    }
    std::fclose(f);
    std::printf("wrote %s: %.1f s, peak %.2f\n", out, (double)((float)frames / FS), (double)pk);
    return 0;
}
