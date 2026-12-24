#include "../src/frames.h"
#include <assert.h>

int main() {
    uint8_t rgb[18];
    for (int i = 0; i < 18; ++i) rgb[i] = i;
    uint8_t out[509];
    curtain::zones(out, rgb);
    assert(out[0] == 0xb1 && !memcmp(out + 1, rgb, 18) && out[19] == 0x4a);

    curtain::Canvas c = {};
    const uint8_t header[] = {
        137, 80, 78, 71, 13, 10, 26, 10, 0, 0, 0, 13, 73, 72, 68, 82,
        0, 0, 0, 30, 0, 0, 0, 32, 8, 2, 0, 0, 0
    };
    assert(!c.prepare(100, 1));
    memcpy(c.png(), header, sizeof(header));
    assert(c.prepare(100, 0x1234));
    const uint8_t expected[] = {
        0xa6, 0, 0, 1, 1, 1, 0x34, 0x12, 0x62, 0x85, 0xa2, 1, 0x34, 0x74, 2, 0, 0x58,
        0x5e, 0xff, 0xff, 0xff, 0x64, 0, 0, 1, 111, 0, 0, 100, 0
    };
    assert(c.count == 2 && c.packet(0, out) == 140);
    assert(!memcmp(out, expected, sizeof(expected)));
    assert(!memcmp(out + sizeof(expected), header, sizeof(header)));
    const uint8_t trailer[] = {0, 0, 100, 1, 100, 0, 0, 0, 0};
    assert(!memcmp(out + 130, trailer, 9));
    const uint8_t end[] = {0xa6, 0xff, 0xff, 0xa6};
    assert(c.packet(1, out) == 4 && !memcmp(out, end, 4));

    for (size_t size = 100; size <= curtain::MaxPng; ++size) {
        assert(c.prepare(size, 0));
        size_t offset = 0;
        for (int i = 0; i < c.count; ++i) {
            size_t n = c.packet(i, out);
            bool final = i == c.count - 1;
            assert(n <= 509 && n >= 4 && out[0] == 0xa6);
            assert((out[1] + out[2] * 256) == (final ? 65535 : i));
            assert(curtain::checksum(out, n) == 0);
            assert(!memcmp(out + 3, c.data + offset, n - 4));
            offset += n - 4;
        }
        assert(offset == size + 36);
    }
    assert(!c.prepare(curtain::MaxPng + 1, 0));
}
