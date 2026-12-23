#pragma once

#include <algorithm>
#include <array>
#include <cstdint>

namespace pulse {
struct Machine {
private:
    using Byte = std::uint8_t;
    using Input = std::array<int, 4>;
    using Waves = std::array<int, 9>;

    struct Beat {
        Input x;
        int y;
    };
    struct Voice {
        std::uint16_t cell;
        Byte base;     // 0..7 — поворот диска, 8..15 — переключение разрядов
        Byte energy;
        Byte before;   // снимок до сообщения правильного ответа
    };
    static constexpr int depth = 16;
    Beat history[depth]{};
    std::uint64_t time = 0;
    // В каждой ячейке три бита фазы и пять бит числа подтверждений.
    Byte tape[38000]{};
    Voice voices[2100]{};
    int count = 0;

    // В каком из 64 сигналов звучал сам ответ на этой фазе?
    struct Choir {
        std::uint64_t allowed[8]{};
        Byte phase{}, energy{}, guessed{};
    };
    Choir choir[60]{};
    std::uint64_t chimes[8]{};
    int groups = 0;
    static Waves waves(int a, int b) {
        const int lo = std::min(a,b), hi = std::max(a,b);
        return {(a+b)&7, (a-b+8)&7, a^b, (a*b)&7, a&b, a|b, hi-lo, lo, hi};
    }

public:
    int predict(const Input& x) {
        std::uint64_t votes[8]{};
        count = 0;
        int start = 0;
        auto sound = [&](int slot, int base) {
            Voice& v = voices[count++];
            v.cell = static_cast<std::uint16_t>(slot);
            v.base = static_cast<Byte>(base);
            v.before = tape[slot];
            if (!v.before) return;
            const int guess = ((base < 8) ? base + v.before : base ^ v.before) & 7;
            const int repeat = std::min(12, (v.before >> 3) - 1);
            const int power = v.energy + 5*repeat;
            votes[guess] += std::uint64_t(8 + (power & 7)) << (power >> 3);
        };
        // У каждого голоса своя дорожка, у каждого положения своя поправка.
        auto track = [&](int size, int position, int base = 0) {
            sound(start + position, base);
            start += size;
        };
        auto shifts = [&](int position, int base) {
            track(8, position, base);
            track(8, position, (8-base)&7);
            track(8, position, base+8);
        };
        const Beat& prev = history[0];
        const int last = prev.y, prior = history[1].y;
        const int s[] = {
            x[0], x[1], x[2], x[3], last, prior,
            prev.x[0], prev.x[1], prev.x[2], prev.x[3],
            int(time & 7), (last-prior+8)&7
        };
        track(1,0);
        for (int a : s) {
            track(8,a);
            for (int k = 1; k < 8; ++k) track(1,0,(a*k)&7);
        }
        for (int i = 0; i < 12; ++i) {
            for (int j = i+1; j < 12; ++j) {
                const int a = s[i], b = s[j];
                track(64, a*8+b);
                if (i < 5) {
                    shifts(b,a);
                    shifts(a,b);
                }
                const auto mix = waves(a,b);
                const int width = (j < 5) ? 9 : 4;
                for (int m = 0; m < width; ++m) {
                    const int phase = mix[m];
                    track(8,phase);
                    if (j >= 5) continue;
                    track(1,0,phase);
                    for (int k = 0; k < 5; ++k) {
                        if (k == i || k == j) continue;
                        track(8,s[k],phase);
                        if (m < 4) shifts(phase,s[k]);
                        else track(8,phase,s[k]);
                    }
                }
            }
        }
        // Все три способа разделить четыре текущих сигнала на две пары.
        for (int j = 1; j <= 3; ++j) {
            auto a = waves(x[0], x[j]);
            auto b = waves(x[1+j%3], x[1+(j+1)%3]);
            for (int m = 0; m < 4; ++m)
                for (int n = 0; n < 4; ++n) shifts(b[n],a[m]);
        }
        int full = 0;
        for (int z : x) full = full*8 + z;
        track(4096,full);
        for (int i = 0; i < 5; ++i)
            for (int j = i+1; j < 5; ++j)
                for (int k = j+1; k < 5; ++k)
                    track(512,64*s[i]+8*s[j]+s[k]);
        track(512,64*last+8*prior+history[2].y);
        for (int period = 1; period <= 32; ++period) {
            const int p = int(time % period);
            track(period,p);
            track(period,p,last);
        }
        for (const Beat& b : history) {
            for (int k = 0; k < 5; ++k) {
                int z = k == 4 ? b.y : b.x[k];
                track(8,z);
                track(1,0,z);
            }
        }
        // Разные задержки читают один и тот же словарь интервалов.
        // До появления настоящего события на нужной глубине голос молчит.
        for (int i = 0; i < depth; ++i) {
            if (time <= std::uint64_t(i)) break;
            const Beat& b = history[i];
            int delta = 0, flips = 0;
            for (int k = 0; k < 4; ++k) {
                delta = delta*8 + ((x[k]-b.x[k]+8)&7);
                flips = flips*8 + (x[k]^b.x[k]);
            }
            sound(start+delta,b.y);
            sound(start+4096+flips,b.y+8);
        }
        // Одна и та же фаза может выбирать источник, который надо слушать.
        // Метка бита соответствует источнику, значение слова — его высоте.
        for (auto& mask : chimes) mask = 0;
        std::uint64_t bit = 1;
        auto chime = [&](int z) { chimes[z] |= bit; bit <<= 1; };
        for (int a : s) chime(a);
        for (int a : s) chime((8-a)&7);
        for (int i = 0; i < 5; ++i)
            for (int j = i+1; j < 5; ++j) {
                const auto mix = waves(s[i],s[j]);
                for (int k = 0; k < 4; ++k) chime(mix[k]);
            }
        groups = 0;
        auto listen = [&](int phase) {
            Choir& c = choir[groups++];
            c.phase = static_cast<Byte>(phase);
            const auto mask = c.allowed[phase];
            c.guessed = 8;
            if (!mask) return;
            const auto first = mask & (0-mask);
            for (int y = 0; y < 8; ++y)
                if (chimes[y] & first) {
                    c.guessed = static_cast<Byte>(y);
                    votes[y] += std::uint64_t(8 + (c.energy & 7)) << (c.energy >> 3);
                    break;
                }
        };
        for (int z : s) listen(z);
        for (int i = 0; i < 5; ++i)
            for (int j = i+1; j < 5; ++j) {
                const auto mix = waves(s[i],s[j]);
                for (int k = 0; k < 4; ++k) listen(mix[k]);
            }
        for (int period = 1; period <= 8; ++period) listen(int(time % period));
        int best = 0;
        for (int k = 1; k < 8; ++k)
            if (votes[k] > votes[best]) best = k;
        return best;
    }

    void learn(const Input& x, int y) {
        for (int i = 0; i < count; ++i) {
            Voice& v = voices[i];
            const int base = v.base;
            const int phase = ((base < 8) ? y+8-base : y^base) & 7;
            const int old = v.before;
            const bool hit = (old != 0) & ((old&7) == phase);
            const int rise = std::min(240, v.energy+16);
            const int fade = std::max(0, 3*v.energy/4-8);
            v.energy = static_cast<Byte>(hit ? rise : (old ? fade : v.energy));
            // Устойчивый такт переживает один сбой. Второй его заменяет.
            const int keep = old < 248 ? old+8 : old;
            const int replace = 8 + (old >= 40 ? old&7 : phase);
            tape[v.cell] = static_cast<Byte>(hit ? keep : replace);
        }
        for (int i = 0; i < groups; ++i) {
            Choir& c = choir[i];
            auto& mask = c.allowed[c.phase];
            mask &= chimes[y];
            if (!mask) mask = chimes[y];
            if (c.guessed < 8)
                c.energy = static_cast<Byte>(c.guessed == y ? std::min(240,c.energy+16)
                                                             : std::max(0,3*c.energy/4-8));
        }
        for (int i = depth-1; i > 0; --i) history[i] = history[i-1];
        history[0] = {x,y};
        ++time;
    }
};
static_assert(sizeof(Machine) <= 64*1024, "Pulse exceeds the memory budget");
} // namespace pulse
