"""Static controls, status and wake timing shared by managed Govee LAN outputs."""

import threading
import time
from typing import Any

from .protocol import GoveeLanClient
from .rendering import RGB


class GoveeLanDriver:
    """Subclasses own the transition between static color and their stream mode."""

    # A strand waking from off can accept power and brightness but ignore
    # colorwc during startup. Leave normal, already-on edits on the fast path.
    _SOLID_WAKE_DELAY = 0.45

    def __init__(self, client: GoveeLanClient, *, reverse: bool = False) -> None:
        self.client = client
        self.reverse = reverse
        self._armed = False
        self._power_lock = threading.Lock()
        self._power_seq = 0
        self._commanded_on: bool | None = None
        self._observed_on: bool | None = None
        self._solid_ready_at = float("-inf")

    def read_status(self) -> dict[str, Any]:
        with self._power_lock:
            seq = self._power_seq
        return self._record_status(self.client.get_status(timeout=1.0), seq)

    def _record_status(self, raw: dict | None, seq: int) -> dict[str, Any]:
        if not isinstance(raw, dict) or type(raw.get("onOff")) is not int or raw["onOff"] not in (0, 1):
            raise ValueError("missing power status")
        reported: dict[str, Any] = {"on": bool(raw["onOff"])}
        # A coerced value (e.g. 20.9 -> 20) must not count as evidence for a resend.
        if "brightness" in raw:
            if type(raw["brightness"]) is not int or not 1 <= raw["brightness"] <= 100:
                raise ValueError("invalid brightness")
            reported["brightness"] = raw["brightness"]
        if "colorTemInKelvin" in raw:
            if type(raw["colorTemInKelvin"]) is not int or raw["colorTemInKelvin"] < 0:
                raise ValueError("invalid white temperature")
            reported["kelvin"] = raw["colorTemInKelvin"]
        color = raw.get("color")
        if color is not None:
            if not isinstance(color, dict) or any(
                type(color.get(c)) is not int or not 0 <= color[c] <= 255 for c in "rgb"
            ):
                raise ValueError("invalid color")
            reported["rgb"] = [color[c] for c in "rgb"]
        with self._power_lock:
            # A poll can still report on just after a power-off. Wait for
            # confirmation before trusting on again for solid color timing.
            pending_off = self._commanded_on is False and self._observed_on is None
            if seq == self._power_seq and not (pending_off and reported["on"]):
                self._observed_on = reported["on"]
        return reported

    def check_model(self, matches: bool) -> None:
        # Keep a stale/manual IP from delivering tree frames to a smaller device.
        self.client.model_conflict = not matches

    def update_address(self, address: str) -> None:
        with self._power_lock:
            self.client.ip = address
            self.client.model_conflict = False
            self._power_seq += 1
            self._commanded_on = None
            self._observed_on = None
            self._solid_ready_at = float("-inf")

    def set_power(self, on: bool) -> None:
        self.client.set_power(on)
        with self._power_lock:
            self._power_seq += 1
            # The newest observation since the last successful write takes
            # precedence. A confirmed wake keeps its original deadline.
            was_on = self._observed_on if self._observed_on is not None else self._commanded_on
            if not on:
                self._armed = False
                self._solid_ready_at = float("-inf")
            elif not was_on:
                self._solid_ready_at = time.monotonic() + self._SOLID_WAKE_DELAY
            self._commanded_on = bool(on)
            self._observed_on = None

    def set_brightness(self, brightness: int) -> None:
        self.client.set_brightness(brightness)

    def _prepare_solid(self, brightness: int | None) -> None:
        self.stop_stream()
        self.set_power(True)
        with self._power_lock:
            delay = max(0.03, self._solid_ready_at - time.monotonic())
        time.sleep(delay)
        if brightness is not None:
            self.client.set_brightness(brightness)
            time.sleep(0.02)

    def set_rgb(self, rgb: RGB, *, brightness: int | None = None) -> None:
        self._prepare_solid(brightness)
        self.client.set_color(*rgb, kelvin=0)

    def set_white(self, kelvin: int, *, brightness: int | None = None) -> None:
        self._prepare_solid(brightness)
        self.client.set_color(0, 0, 0, kelvin=kelvin)

    def resend_color(self, rgb: RGB, *, kelvin: int) -> bool:
        """Repeat only colorwc on an awake strand, without changing power or stream mode."""
        with self._power_lock:
            if self._armed or self._observed_on is not True:
                return False
        self.client.set_color(*rgb, kelvin=kelvin)
        return True

    def stop_stream(self) -> None:
        raise NotImplementedError

    def close(self) -> None:
        self.client.close()
