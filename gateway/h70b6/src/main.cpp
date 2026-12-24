// A single Wavefront host and a single stock H70B6 on a trusted local network.
#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <ESPmDNS.h>
#include <NimBLEDevice.h>
#include <mbedtls/aes.h>
#include "frames.h"

#if __has_include("wavefront_config.h")
#include "wavefront_config.h"
#else
#include "config.example.h"
#endif

// ESP-IDF's wpa_supplicant library, linked by Arduino-ESP32.
extern "C" int rc4_skip(const uint8_t*, size_t, size_t, uint8_t*, size_t);

namespace {
WiFiUDP udp;
WiFiServer tcp(GATEWAY_PORT + 1);
IPAddress host;
NimBLEClient* client;
NimBLERemoteCharacteristic* writer;
QueueHandle_t replies;
uint8_t mac[6], session[16], lastFrame[20];
uint16_t seq, canvasSeq;
uint32_t receivedAt, writtenAt;
bool ready, holding;
curtain::Canvas canvas;
struct Notice { size_t size; uint8_t data[509]; };

bool transform(uint8_t* data, size_t size, const uint8_t* key, int mode) {
    // Match protocol/ble.py. Each packet starts a fresh tail stream.
    mbedtls_aes_context aes;
    mbedtls_aes_init(&aes);
    int err = mode == MBEDTLS_AES_ENCRYPT ? mbedtls_aes_setkey_enc(&aes, key, 128)
                                          : mbedtls_aes_setkey_dec(&aes, key, 128);
    while (!err && size >= 16) {
        err = mbedtls_aes_crypt_ecb(&aes, mode, data, data);
        data += 16;
        size -= 16;
    }
    mbedtls_aes_free(&aes);
    return !err && (!size || rc4_skip(key, 16, 0, data, size) == 0);
}

bool sendPacket(uint8_t* bytes, size_t size, const uint8_t* key) {
    return client->isConnected() && transform(bytes, size, key, MBEDTLS_AES_ENCRYPT)
        && writer->writeValue(bytes, size, false);
}

void receiveNotice(NimBLERemoteCharacteristic*, uint8_t* data, size_t size, bool) {
    Notice msg;
    if (size < 2 || size > sizeof(msg.data)) return;
    msg.size = size;
    memcpy(msg.data, data, size);
    xQueueSend(replies, &msg, 0);
}

bool waitFor(uint8_t op, uint8_t sub, const uint8_t* key) {
    Notice msg;
    auto start = millis();
    while (client->isConnected() && millis() - start < 950) {
        if (!xQueueReceive(replies, &msg, pdMS_TO_TICKS(25))) continue;
        if (!transform(msg.data, msg.size, key, MBEDTLS_AES_DECRYPT)) return false;
        if (msg.data[0] != op || msg.data[1] != sub) continue;
        if (op == 0xe7 && sub == 1) {
            if (msg.size < 18) return false;
            memcpy(session, msg.data + 2, 16);
        }
        return true;
    }
    return false;
}

bool connectCurtain() {
    static const uint8_t psk[] = "MakingLifeSmarte";
    static uint8_t addrType = BLE_ADDR_RANDOM;
    if (!client->connect(NimBLEAddress(std::string(CURTAIN_MAC), addrType))) {
        addrType = addrType == BLE_ADDR_RANDOM ? BLE_ADDR_PUBLIC : BLE_ADDR_RANDOM;
        return false;
    }
    writer = nullptr;
    for (auto service : client->getServices(true)) {
        writer = service->getCharacteristic("00010203-0405-0607-0809-0a0b0c0d2b11");
        if (!writer) continue;
        auto notify = service->getCharacteristic("00010203-0405-0607-0809-0a0b0c0d2b10");
        if (!notify || !notify->subscribe(true, receiveNotice)) return false;
        break;
    }
    if (!writer) return false;
    for (uint8_t step = 1; step <= 2; ++step) {
        uint8_t request[20] = {0xe7, step};
        esp_fill_random(request + 2, 17);
        request[19] = curtain::checksum(request, 19);
        xQueueReset(replies);
        if (!sendPacket(request, 20, psk) || !waitFor(0xe7, step, psk)) return false;
    }
    return true;
}

void disconnect() {
    ready = holding = false;
    if (client->isConnected()) client->disconnect();
}

void processZones() {
    bool changed = false;
    // Drain bursts without replaying queued frames over BLE.
    for (int i = 0; i < 16; ++i) {
        int n = udp.parsePacket();
        if (!n) break;
        uint8_t data[21];
        if (udp.remoteIP() != host || (n != 1 && n != 21)) {
            udp.flush();
            continue;
        }
        if (udp.read(data, n) != n || !ready) continue;
        if (n == 1 && data[0] == 0) holding = false;
        if (n != 21 || data[0] != 1) continue;
        uint16_t next = data[1] | (data[2] << 8);
        if (holding && int16_t(next - seq) <= 0) continue;
        seq = next;
        receivedAt = millis();
        curtain::zones(lastFrame, data + 3);
        holding = changed = true;
    }
    if (millis() - receivedAt > 1500) holding = false;
    if (!holding || (!changed && millis() - writtenAt < 300)) return;
    uint8_t frame[20];
    memcpy(frame, lastFrame, sizeof(frame));
    if (!sendPacket(frame, sizeof(frame), session)) disconnect();
    writtenAt = millis();
}

bool upload() {
    holding = false;
    xQueueReset(replies);
    for (uint16_t i = 0; i < canvas.count; ++i) {
        uint8_t packet[curtain::Chunk + 4];
        size_t size = canvas.packet(i, packet);
        if (!sendPacket(packet, size, session)) return false;
        if (i + 1 < canvas.count) delay(12);
    }
    return waitFor(0xa6, 0x58, session);
}

bool readExact(WiFiClient& peer, uint8_t* bytes, size_t size) {
    auto start = millis();
    while (size && millis() - start < 250) {
        int n = peer.read(bytes, size);
        if (n < 1) {
            if (!peer.connected()) return false;
            delay(1);
            continue;
        }
        bytes += n;
        size -= n;
    }
    return !size;
}

void handleRequest(WiFiClient& peer) {
    uint8_t header[5];
    if (peer.remoteIP() != host || !readExact(peer, header, 5)) return;
    uint32_t length;
    memcpy(&length, header + 1, 4);  // ESP32 is little endian.
    bool connected = client->isConnected();
    if (header[0] == 0 && !length) {
        uint8_t health[10] = {};
        health[0] = !connected ? 1 : !ready ? 2 : 0;
        memcpy(health + 1, mac, 6);
        if (connected) {
            curtain::put16(health + 7, client->getMTU());
            health[9] = client->getRssi();
        }
        peer.write(health, sizeof(health));
    } else if (connected && ready && client->getMTU() >= 512 &&
               header[0] == 0x5e && length <= curtain::MaxPng &&
               readExact(peer, canvas.png(), length) && canvas.prepare(length, ++canvasSeq)) {
        bool ack = upload();
        if (!ack) disconnect();  // A late ACK must never activate a subsequent canvas.
        peer.write(uint8_t(ack ? 0 : 4));
    } else {
        peer.write(uint8_t(3));
    }
}
} // namespace

void setup() {
    Serial.begin(115200);
    if (!strlen(WIFI_SSID) || !host.fromString(WAVEFRONT_IP) || strlen(CURTAIN_MAC) != 17 ||
        sscanf(CURTAIN_MAC, "%hhx:%hhx:%hhx:%hhx:%hhx:%hhx",
               mac, mac+1, mac+2, mac+3, mac+4, mac+5) != 6) {
        Serial.println("Set Wi-Fi, Wavefront server IPv4 and curtain MAC in src/wavefront_config.h");
        for (;;) delay(1000);
    }
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    while (WiFi.status() != WL_CONNECTED) delay(250);
    char name[16];
    snprintf(name, sizeof(name), "wf-%02x%02x%02x%02x%02x%02x",
             mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    MDNS.begin(name);
    udp.begin(GATEWAY_PORT);
    tcp.begin();
    replies = xQueueCreate(4, sizeof(Notice));
    NimBLEDevice::init("");
    if (!NimBLEDevice::setMTU(512)) Serial.println("Unable to set preferred MTU");
    client = NimBLEDevice::createClient();
    client->setConnectTimeout(2500);
}

void loop() {
    static unsigned long retryAt;
    if (!client->isConnected()) ready = holding = false;
    if (!ready && !client->isConnected() && int32_t(millis() - retryAt) >= 0) {
        ready = connectCurtain();
        if (!ready) disconnect();
        retryAt = millis() + 2000;
        Serial.println(ready ? "Curtain ready" : "Curtain unavailable, retrying");
    }
    processZones();
    auto peer = tcp.available();
    if (peer) {
        handleRequest(peer);
        peer.stop();
    }
    delay(1);
}
