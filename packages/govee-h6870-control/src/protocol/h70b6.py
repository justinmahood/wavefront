"""Govee H70B6 curtain. Static controls and the canvas swap use the LAN client."""

from __future__ import annotations

from collections.abc import Sequence
from contextlib import suppress
import re
import socket
import struct
import threading
import time
from typing import Protocol
import zlib

from .colors import RGB
from .lan import build_ble_frame

WIDTH, HEIGHT = 30, 32
CANVAS_SWAP = build_ble_frame(bytes.fromhex("33 05 0a 20 03 00"))


def curtain_mac(device: str | None) -> bytes | None:
    """Accept a LAN scan ID or a manually supplied Bluetooth address."""
    if device and re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5,7}[0-9a-fA-F]{2}", device):
        octets = bytes.fromhex(device.replace(":", ""))
        if len(octets) in (6, 8):
            return octets[-6:]
    return None


def curtain_zones(frame: Sequence[RGB]) -> bytes:
    """Average all 160 lights in each vertical band of the row-major display."""
    if len(frame) != WIDTH * HEIGHT:
        raise ValueError("Expected a 30x32 frame")
    channels = [0] * 18
    for index, (r, g, b) in enumerate(frame):
        start = index % WIDTH // 5 * 3
        channels[start] += r
        channels[start + 1] += g
        channels[start + 2] += b
    return bytes((value + 80) // 160 for value in channels)


def curtain_png(frame: Sequence[RGB]) -> bytes:
    """Single IDAT, unfiltered 8-bit RGB scanlines, no optional metadata."""
    if len(frame) != WIDTH * HEIGHT:
        raise ValueError("Expected a 30x32 frame")

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    raw = b"".join(b"\0" + bytes(c for rgb in frame[i:i + WIDTH] for c in rgb)
                   for i in range(0, len(frame), WIDTH))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 1)) + chunk(b"IEND", b""))


class H70B6BleTransport(Protocol):
    """Opening must check the peer before the driver changes LAN state."""

    def prepare(self, *, matrix: bool) -> None: ...
    def write_zones(self, rgb: bytes) -> None: ...
    def upload_png(self, png: bytes) -> None: ...
    def release(self) -> None: ...


class NimbleGateway:
    """One ESP32 per curtain. The ESP owns BLE pacing, acknowledgement and hold."""

    def __init__(self, device: str | None, host: str | None = None, port: int = 4050):
        self.mac = curtain_mac(device)
        self.host = host
        self.port = port
        self._ip: str | None = None
        self._udp: socket.socket | None = None
        self._seq = 0
        self._stop = threading.Event()
        self._worker: threading.Thread | None = None
        self._lock = threading.Lock()
        self._last: bytes | None = None
        self._sent = 0.

    def _request(self, command: int, payload: bytes, size: int) -> bytes:
        if not self._ip:
            raise OSError("Gateway has not been resolved")
        with socket.create_connection((self._ip, self.port + 1), timeout=2) as channel:
            channel.sendall(struct.pack("<BI", command, len(payload)) + payload)
            reply = bytearray()
            while len(reply) < size:
                part = channel.recv(size - len(reply))
                if not part:
                    raise OSError("Incomplete curtain gateway reply")
                reply.extend(part)
            if reply[0]:
                raise OSError(f"Curtain gateway not ready (status {reply[0]})")
            return bytes(reply[1:])

    def prepare(self, *, matrix: bool) -> None:
        if not self.mac:
            raise OSError("Discover the H70B6 or configure its ble_mac to stream")
        self._ip = socket.gethostbyname(self.host or f"wf-{self.mac.hex()}.local")
        mac, mtu, _rssi = struct.unpack("<6sHb", self._request(0, b"", 10))
        if mac != self.mac:
            raise OSError("Gateway belongs to another curtain")
        if matrix:
            if mtu < 512:
                raise OSError("Matrix streaming requires a 512-byte BLE MTU")
        else:
            self._udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._stop.clear()

    def _send(self, rgb: bytes) -> None:
        if not self._udp or not self._ip:
            raise OSError("Curtain stream closed")
        self._seq = (self._seq + 1) & 0xffff
        self._udp.sendto(struct.pack("<BH", 1, self._seq) + rgb, (self._ip, self.port))
        self._sent = time.monotonic()

    def _renew(self) -> None:
        # Quiet effects can stay active indefinitely. If Wavefront exits, the
        # gateway's lease expires and the curtain can resume its native scene.
        while not self._stop.wait(.5):
            with self._lock, suppress(OSError):
                if self._last is not None and time.monotonic() - self._sent >= .45:
                    self._send(self._last)

    def write_zones(self, rgb: bytes) -> None:
        if len(rgb) != 18:
            raise ValueError("Expected six RGB triples")
        with self._lock:
            self._send(rgb)
            self._last = rgb
            if not self._worker:
                self._worker = threading.Thread(target=self._renew, name="curtain-lease", daemon=True)
                self._worker.start()

    def upload_png(self, png: bytes) -> None:
        self._request(0x5e, png, 1)  # OK only after A6 58 from the curtain.

    def release(self) -> None:
        self._stop.set()
        if self._worker:
            self._worker.join()
            self._worker = None
        if self._udp:
            with self._udp, suppress(OSError):
                if self._last is not None and self._ip:
                    self._udp.sendto(b"\x00", (self._ip, self.port))
            self._udp = None
        self._last = self._ip = None
