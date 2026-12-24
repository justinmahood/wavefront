# H70B6 Bluetooth gateway

This experimental bridge connects one Wavefront server to one stock Govee H70B6 curtain. The server handles discovery, status, power, brightness, solid colors, white and the final canvas swap over Govee LAN. Only live effects need this bridge. The firmware targets a classic ESP32 Dev Module with 4 MB flash and uses Arduino, NimBLE and the ESP32 SDK. It has been compiled and tested with offline packet vectors. Physical validation is pending.

## Set up a board

1. Enable **LAN Control** on the curtain. In Wavefront, run **Discover devices**. The final six octets of the eight-octet Govee LAN device ID give the BLE address. For example, `66:0E:CA:12:34:56:78:90` gives `CA:12:34:56:78:90`.
2. Reserve an IPv4 address for the Wavefront host. From this directory, copy `src/config.example.h` to `src/wavefront_config.h`. Fill in the 2.4 GHz Wi-Fi network name, password, Wavefront server IPv4 address as seen by the ESP32, and curtain BLE address. Keep the config and compiled binary private. The blank example stays idle.
3. With PlatformIO Core installed, run `pio run` here. Check that the selected serial port belongs to the dedicated ESP32. Run `pio run -t upload --upload-port <port>` to replace the board firmware, then `pio device monitor --port <port>`. Look for `Curtain ready`. Place the board near the curtain and close any app holding a BLE connection.
4. Wavefront resolves `wf-ca1234567890.local` for the example above. If mDNS is unavailable, reserve an IPv4 address for the bridge and set `gateway_host` in the [device options](../../docs/API.md). Use the curtain IP for `ip`. An explicit `ble_mac` allows streaming before discovery. Changes to an existing registration take effect at startup.
5. Start a live effect, pause input for a few seconds, then stop. Verify the previous color returns. In `matrix_png` mode, verify the orientation with different colors in the four corners. Switching back to static color should stop streaming. A missing gateway should leave LAN controls available.

Use an isolated, trusted network. The bridge filters the sender by IPv4 address, with no authentication or encryption on its local UDP/TCP ports. Keep these ports off the public internet. The controller handles the BLE session and accepts only the predefined light operations. There is no raw BLE forwarding or OTA updater.

## Wire protocol

All integers are little-endian. One TCP connection serves one request. The TCP port is the next port after the UDP port. The defaults are 4050 and 4051.

| Transport | Request | Behavior |
| --- | --- | --- |
| UDP | `01`, u16 sequence, 18 RGB bytes | Six five-column bands. The bridge adds the B1 byte and 8-bit sum, then sends without waiting for a reply. |
| UDP | `00` | Release the fast hold. The curtain reverts after its own timeout. |
| TCP | `00`, u32 zero | Ten-byte health response with status, six MAC bytes in display order, u16 ATT MTU and signed RSSI. |
| TCP | `5e`, u32 length, PNG bytes | Single RGB image of 30 × 32 pixels up to 3072 bytes. The gateway builds the layer and A6 packets, then returns one status byte. |

Status 0 means ready or acknowledged. Status 1 means disconnected, 2 means the BLE session is pending, 3 means rejected and 4 means no upload acknowledgement. A connection attempt or reconnect can also time out. Check the serial monitor and the BLE address before restarting playback. Matrix mode requires a negotiated ATT MTU of at least 512. Wavefront requests the LAN swap only after status 0.

The ESP32 repeats the last band frame every 300 ms while held. Wavefront renews the lease during quiet playback. The ESP32 stops after 1.5 seconds without an update, including when a release datagram is lost. Fast delivery uses UDP with no per-frame feedback. The initial health check verifies the target curtain.

## Offline checks

From this directory, run `c++ -std=c++11 test/frames.cpp -o /tmp/curtain-frames && /tmp/curtain-frames` to exercise checksums, headers and chunk boundaries. Run `pio run` to build without flashing. The host tests in [test_h70b6_driver.py](../../tests/test_h70b6_driver.py) cover the client, layout, upload acknowledgement and mixed playback.
