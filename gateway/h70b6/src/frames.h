#pragma once

#include <stdint.h>
#include <string.h>

// H70B6 plaintext packets. Only two operations are exposed to the LAN.
namespace curtain {
constexpr size_t MaxPng = 3072;
constexpr size_t Overhead = 36;
constexpr size_t Chunk = 505;

inline void put16(uint8_t* p, uint16_t n) {
    p[0] = n;
    p[1] = n >> 8;
}

inline uint8_t checksum(const uint8_t* bytes, size_t size) {
    uint8_t value = 0;
    for (size_t i = 0; i < size; ++i) value ^= bytes[i];
    return value;
}

inline void zones(uint8_t* out, const uint8_t* rgb) {
    out[0] = 0xb1;
    memcpy(out + 1, rgb, 18);
    out[19] = 0;
    for (int i = 0; i < 19; ++i) out[19] += out[i];  // B1 uses addition.
}

struct Canvas {
    uint8_t data[MaxPng + Overhead];
    size_t length;
    uint16_t count;

    uint8_t* png() { return data + 27; }

    bool prepare(size_t size, uint16_t seq) {
        static const uint8_t header[] = {
            0x89, 'P', 'N', 'G', 13, 10, 26, 10, 0, 0, 0, 13, 'I', 'H', 'D', 'R',
            0, 0, 0, 30, 0, 0, 0, 32, 8, 2, 0, 0, 0
        };
        if (size < 57 || size > MaxPng || memcmp(png(), header, sizeof(header))) return false;
        static const uint8_t prefix[] = {
            1, 1, 1, 0, 0, 0x62, 0x85, 0xa2, 1, 0, 0x74, 0, 0, 0x58,
            0x5e, 0xff, 0xff, 0xff, 0x64, 0, 0, 1, 0, 0, 0, 0, 0
        };
        static const uint8_t trailer[] = {0, 0, 0x64, 1, 0x64, 0, 0, 0, 0};
        length = size + Overhead;
        count = (length + Chunk - 1) / Chunk;
        if (count < 2) count = 2;
        memcpy(data, prefix, sizeof(prefix));
        put16(data + 3, seq);
        data[9] = seq;
        put16(data + 11, count);
        put16(data + 22, size + 11);
        put16(data + 25, size);
        memcpy(png() + size, trailer, sizeof(trailer));
        return true;
    }

    size_t packet(uint16_t i, uint8_t* out) const {
        const size_t offset = i * Chunk;
        size_t n = offset >= length ? 0 : length - offset;
        if (n > Chunk) n = Chunk;
        out[0] = 0xa6;
        put16(out + 1, i + 1 == count ? 0xffff : i);
        if (n) memcpy(out + 3, data + offset, n);
        out[n + 3] = checksum(out, n + 3);
        return n + 4;
    }
};
}  // namespace curtain
