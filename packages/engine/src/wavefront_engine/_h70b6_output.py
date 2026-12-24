"""H70B6 hybrid curtain. LAN control stays usable without a BLE gateway."""

from ._govee_lan_base import GoveeLanDriver
from .devices import DeviceCapabilities, DisplayLayout, StreamUnavailableError
from .protocol import (
    CANVAS_SWAP, GoveeLanClient, H70B6BleTransport, NimbleGateway, curtain_mac, curtain_png, curtain_zones,
)
from .rendering import Frame, check_frame_size


class H70B6Driver(GoveeLanDriver):
    pixel_count = 30 * 32
    capabilities = DeviceCapabilities(
        pixel_count, status_readback=True, kelvin_range=(2000, 9000),
        display_layout=DisplayLayout(
            "area", tuple((2 * x / 29 - 1, 0., 1 - y / 31) for y in range(32) for x in range(30)),
            row_width=30,
        ),
    )

    def __init__(self, client: GoveeLanClient, *, reverse: bool = False, hardware_id: str | None = None,
                 ble_mac: str | None = None, gateway_host: str | None = None, gateway_port: int = 4050,
                 stream_mode: str = "fast_6zone", transport: H70B6BleTransport | None = None) -> None:
        super().__init__(client, reverse=reverse)
        if stream_mode not in ("fast_6zone", "matrix_png"):
            raise ValueError("Unknown H70B6 stream mode")
        self._matrix = stream_mode == "matrix_png"
        self.max_fps = 4 if self._matrix else 30
        self._closed = False
        self._ble = transport or NimbleGateway(ble_mac or hardware_id, gateway_host, gateway_port)
        self._configured_mac = curtain_mac(ble_mac)
        self.identify(hardware_id)

    def identify(self, hardware_id: str | None) -> None:
        """Discovery may fill in a LAN-only manual registration later."""
        address = curtain_mac(hardware_id)
        self._mismatch = (self._configured_mac is not None and address is not None
                          and self._configured_mac != address)
        if address and isinstance(self._ble, NimbleGateway) and not self._configured_mac:
            self._ble.mac = address

    def ensure_stream(self, brightness: int, *, force: bool = False) -> None:
        if self._closed:
            raise OSError("Curtain closed")
        if self._armed:
            if not force:
                return
            self.stop_stream()
        if self._mismatch:
            raise StreamUnavailableError("Configured BLE MAC does not match the discovered curtain")
        try:
            self._ble.prepare(matrix=self._matrix)
        except OSError as exc:
            self._ble.release()
            raise StreamUnavailableError(str(exc)) from exc
        try:
            self.set_power(True)
            self.set_brightness(brightness)
            self._armed = True
        except BaseException:
            self._ble.release()
            raise

    def set_power(self, on: bool) -> None:
        if not on:
            self.stop_stream()
        super().set_power(on)

    def write_frame(self, frame: Frame) -> None:
        if not self._armed:
            raise ValueError("Start an H70B6 stream first")
        check_frame_size(self, frame)
        if self.reverse:
            frame = [rgb for i in range(0, len(frame), 30) for rgb in reversed(frame[i:i + 30])]
        if self._matrix:
            self._ble.upload_png(curtain_png(frame))
            self.client.send_pt_real([CANVAS_SWAP])
        else:
            self._ble.write_zones(curtain_zones(frame))

    def stop_stream(self) -> None:
        if self._armed:
            self._armed = False
            self._ble.release()

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            try:
                self.stop_stream()
            finally:
                super().close()
