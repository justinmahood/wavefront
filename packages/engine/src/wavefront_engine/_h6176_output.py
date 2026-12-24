"""H6176 logical strip and managed LAN streaming."""

import time

from ._govee_lan_base import GoveeLanDriver
from .devices import CalibrationLayout, DeviceCapabilities, DisplayLayout
from .protocol import GoveeLanClient, build_h6176_razer_frame, h6176_pixel_count, map_h6176_frame
from .rendering import Frame, check_frame_size


class H6176Output:
    """Write logical frames to an already armed strip."""

    def __init__(self, client: GoveeLanClient, *, rolls: int = 3, gradient: bool = False,
                 reverse: bool = False) -> None:
        self.client = client
        self.rolls = rolls
        self.gradient = gradient
        self.reverse = reverse
        count = h6176_pixel_count(rolls)
        self.capabilities = DeviceCapabilities(
            count, kelvin_range=(2000, 9000), status_readback=True,
            display_layout=DisplayLayout(
                "strip", tuple((2 * i / (count - 1) - 1, 0., .5) for i in range(count)),
                output_ids=tuple(f"ic_{i:02d}" for i in range(count)),
            ),
            calibration_layout=CalibrationLayout.one_to_one(count),
        )

    @property
    def pixel_count(self) -> int:
        return self.capabilities.pixel_count

    def _send(self, frame: Frame, *, reverse: bool, gradient: bool) -> None:
        check_frame_size(self, frame)
        pixels = map_h6176_frame(frame, self.rolls, reverse=reverse)
        packet = build_h6176_razer_frame(pixels, gradient=gradient)
        self.client.send_razer_raw(packet)

    def write_frame(self, frame: Frame) -> None:
        self._send(frame, reverse=self.reverse, gradient=self.gradient)


class H6176Driver(H6176Output, GoveeLanDriver):
    """Keep power writes out of active streams, even across restarts and lost UDP packets."""

    max_fps = 30

    def __init__(self, client: GoveeLanClient, *, rolls: int = 3, gradient: bool = False,
                 reverse: bool = False) -> None:
        GoveeLanDriver.__init__(self, client, reverse=reverse)
        H6176Output.__init__(self, client, rolls=rolls, gradient=gradient, reverse=reverse)
        self._known_idle = False
        self._restore_level = False
        self._level = 100
        self._calibrating = False
        self._closed = False

    def update_address(self, address: str) -> None:
        super().update_address(address)
        self._known_idle = False
        self._armed = False

    def _disarm(self) -> None:
        if self._known_idle:
            return
        if not self._armed and self.client.get_razer_status() is False:
            self._known_idle = True
            return
        # Treat an interrupted disarm as unknown. Do not resume painting until
        # the next ensure_stream has confirmed idle and rearmed the strip.
        self._armed = False
        for _ in range(2):
            self.client.razer_arm(False)
            time.sleep(.35)
            if self.client.get_razer_status() is False:
                self._known_idle = True
                return
        raise OSError("H6176 did not confirm stream release")

    def set_power(self, on: bool) -> None:
        if on and self._armed:
            # HA may repeat on=True during DDP or music after a stale poll.
            return
        self.stop_stream()
        super().set_power(on)

    def set_brightness(self, brightness: int) -> None:
        if not self._armed:
            self._disarm()
            self.client.set_brightness(brightness)
            self._restore_level = False
        self._level = brightness

    def _start(self, brightness: int, *, calibration: bool) -> None:
        if self._closed:
            raise OSError("Strip closed")
        self.stop_stream()
        super().set_power(True)
        # Keep hardware at unity and scale once per frame until live firmware
        # brightness edits are verified. Never issue brightness during B0.
        self._level = brightness
        self._calibrating = calibration
        self._restore_level = True
        self.client.set_brightness(100)
        time.sleep(.15)
        self._known_idle = False
        self._armed = True
        try:
            self.client.razer_arm(True)
            time.sleep(.25)
        except BaseException:
            self._armed = False
            raise

    def ensure_stream(self, brightness: int, *, force: bool = False) -> None:
        if self._armed and not force and not self._calibrating:
            return
        self._start(brightness, calibration=False)

    def _scaled(self, frame: Frame) -> Frame:
        if not self._armed:
            raise ValueError("Start an H6176 stream first")
        check_frame_size(self, frame)
        level = self._level
        return [((r * level + 50) // 100, (g * level + 50) // 100, (b * level + 50) // 100)
                for r, g, b in frame]

    def write_frame(self, frame: Frame) -> None:
        super().write_frame(self._scaled(frame))

    def prepare_calibration(self, brightness: int) -> None:
        self._start(brightness, calibration=True)

    def write_calibration(self, frame: Frame, *, arm: bool, rearm: bool, pattern: bool) -> None:
        if not self._calibrating:
            raise ValueError("Prepare the H6176 scan first")
        # Beacon order is physical. Reuse the arm across bursts and suppress
        # transition smoothing so consecutive optical codes remain distinct.
        self._send(self._scaled(frame), reverse=False, gradient=False)

    def stop_stream(self) -> None:
        self._disarm()
        self._calibrating = False
        if self._restore_level:
            self.client.set_brightness(self._level)
            self._restore_level = False

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self._armed or self._restore_level:
                self.stop_stream()
        finally:
            super().close()
