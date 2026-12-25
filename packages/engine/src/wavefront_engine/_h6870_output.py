"""H6870 output and managed driver. Requires the control library."""

import logging
import time
from typing import Any

from ._govee_lan_base import GoveeLanDriver
from ._legacy_calibration import LEGACY_LAYOUT as H6870_LAYOUT
from .devices import DeviceCapabilities
from .protocol import LED_COUNT, GoveeLanClient, build_scene_frames, map_250_to_243
from .rendering import Frame, RGB, check_frame_size


_LOGGER = logging.getLogger(__name__)

# Normal polling is every 15 s. Command bursts must not cause rapid re-arms.
_STREAM_CHECK_INTERVAL = 10.0
_STREAM_RECOVERY_WINDOW = 2.0

H6870_CAPABILITIES = DeviceCapabilities(
    pixel_count=LED_COUNT,
    calibration_layout=H6870_LAYOUT,
    kelvin_range=(2000, 9000),
    onboard_scenes=True,
    status_readback=True,
)


class H6870Output:
    """Write logical frames to an already armed client. The caller owns the client."""

    capabilities = H6870_CAPABILITIES

    @property
    def pixel_count(self) -> int:
        return LED_COUNT

    def __init__(self, client: GoveeLanClient, *, reverse: bool = False) -> None:
        self.client = client
        self.reverse = reverse

    @property
    def reverse(self) -> bool:
        return self._reverse

    @reverse.setter
    def reverse(self, value: bool) -> None:
        self._reverse = bool(value)

    def write_frame(self, frame: Frame) -> None:
        check_frame_size(self, frame)
        # The paired pixels differ at either end. Reverse before averaging pairs.
        pixels = map_250_to_243(frame[::-1] if self.reverse else frame)
        self.client.razer_colors(pixels)


class H6870Driver(GoveeLanDriver, H6870Output):
    """Own a LAN client and the controller's stream mode for one strand."""

    def __init__(self, client: GoveeLanClient, *, reverse: bool = False) -> None:
        super().__init__(client, reverse=reverse)
        self._next_stream_check = float("inf")
        self._lost_stream: tuple[int, float] | None = None

    def read_status(self) -> dict[str, Any]:
        # The controller can reboot while UDP frame writes keep succeeding.
        # Older clients only support devStatus, which cannot establish stream loss.
        probe = getattr(self.client, "get_stream_status", None)
        with self._power_lock:
            seq = self._power_seq
            now = time.monotonic()
            check = self._armed and callable(probe) and now >= self._next_stream_check
            if check:
                self._next_stream_check = now + _STREAM_CHECK_INTERVAL
        if check:
            raw = probe(timeout=1.2)
            if isinstance(raw, dict):
                reported = self._record_status(raw, seq)
                with self._power_lock:
                    if self._armed and seq == self._power_seq:
                        lost = reported["on"] and raw.get("streaming") is False
                        self._lost_stream = (seq, time.monotonic() + _STREAM_RECOVERY_WINDOW) if lost else None
                return reported
        return super().read_status()

    def play_scene(self, scene: dict[str, Any], *, speed: int, colors: list[RGB]) -> None:
        customizable = scene.get("customizable")
        frames = build_scene_frames(
            scene, speed=speed if customizable else None, colors=colors if customizable and colors else None,
        )
        self.stop_stream()
        self.set_power(True)
        time.sleep(0.03)
        self.client.send_pt_real(frames)

    def ensure_stream(self, brightness: int, *, force: bool = False) -> None:
        # Status reads race Stop, power and address changes. Only a current
        # frame writer can retry setup, once per fresh stream-off reply.
        with self._power_lock:
            lost, self._lost_stream = self._lost_stream, None
            recover = (self._armed and lost is not None and lost[0] == self._power_seq
                       and self._observed_on is True and time.monotonic() <= lost[1])
            if self._armed and not force and not recover:
                return
            self._armed = False
        if recover:
            _LOGGER.info("Controller at %s reported streaming off, re-enabling stream", self.client.ip)
            # Give the controller a break from full-size frames before setup.
            time.sleep(0.25)
        self.set_power(True)
        time.sleep(0.03)
        self.client.set_brightness(brightness)
        time.sleep(0.03)
        self.client.razer_arm(True)
        with self._power_lock:
            self._armed = True
            self._next_stream_check = time.monotonic() + _STREAM_CHECK_INTERVAL
        time.sleep(0.05)

    def stop_stream(self) -> None:
        if self._armed:
            self.client.razer_arm(False)
            with self._power_lock:
                self._armed = False
                self._lost_stream = None
                self._next_stream_check = float("inf")
            time.sleep(0.05)

    def prepare_calibration(self, brightness: int) -> None:
        self.set_power(True)
        time.sleep(0.05)
        self.client.set_brightness(brightness)

    def write_calibration(self, frame: Frame, *, arm: bool, rearm: bool, pattern: bool) -> None:
        if len(frame) != self.capabilities.calibration_pixel_count:
            raise ValueError("Expected one color per calibration address")
        if arm:
            time.sleep(0.05)
            self.client.razer_arm(True)
            self._armed = True
            time.sleep(0.05)
            self.client.razer_arm(True)
            time.sleep(0.06)
        elif rearm:
            self.client.razer_arm(True)
            self._armed = True
            time.sleep(0.04 if pattern else 0.03)
        # Calibration already addresses controller pixels in wire order.
        self.client.razer_colors(frame)
        if pattern:
            time.sleep(0.012)
            self.client.razer_colors(frame)
