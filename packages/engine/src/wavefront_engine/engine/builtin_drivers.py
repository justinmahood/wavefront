"""Compose the selected hardware adapters and onboard scene catalog for one engine."""

from __future__ import annotations

from _thread import LockType
from collections.abc import Iterable
import threading
from typing import Any

from .._installation import CONTROL_AVAILABLE
from ..devices import DeviceDriver
from ..outputs import VirtualDriver
from .commands import OnboardScenes
from .driver_registry import DriverOption, DriverRegistry
from .h6870_identity import LAN_DRIVERS
from .recovery import RecoveryPolicy
from .registration import CONTROL_REQUIRED, DriverConfig, validate_device_entry

if CONTROL_AVAILABLE:
    from ..outputs import H6176Driver, H6870Driver, H70B6Driver
    from ..protocol import GoveeLanClient, SceneCatalog, discover
    from .h6870_recovery import plan_recovery


# All Govee LAN clients and scans listen on the same fixed UDP port across engine instances.
_reply_lock = threading.Lock()


def _is_h6870(driver: DeviceDriver) -> bool:
    return CONTROL_AVAILABLE and isinstance(driver, H6870Driver)


def readback_lock(driver: DeviceDriver) -> LockType:
    """Order reads and address changes for one device or a shared transport."""
    if CONTROL_AVAILABLE and isinstance(driver, (H6870Driver, H6176Driver, H70B6Driver)):
        return _reply_lock
    shared = getattr(driver, "readback_lock", None)
    return shared if isinstance(shared, LockType) else threading.Lock()


def open_h6870(ip: str, *, reverse: bool) -> DeviceDriver:
    if not CONTROL_AVAILABLE:
        raise ValueError(CONTROL_REQUIRED)
    return H6870Driver(GoveeLanClient(ip), reverse=reverse)


def _discover_lan(timeout: float) -> list[dict[str, Any]]:
    if not CONTROL_AVAILABLE:
        raise ValueError(CONTROL_REQUIRED)
    # Discovery and status readback use the same UDP reply port. Release
    # it before registration, which may itself need to probe the device.
    with _reply_lock:
        found = discover(timeout=timeout)
    return [{"ip": d.ip, "device_id": d.device_id or None, "sku": d.sku} for d in found]


def builtin_name(driver: DeviceDriver) -> str:
    if isinstance(driver, VirtualDriver):
        return "virtual"
    if CONTROL_AVAILABLE and isinstance(driver, H6176Driver):
        return "h6176"
    if CONTROL_AVAILABLE and isinstance(driver, H70B6Driver):
        return "h70b6"
    return "h6870" if _is_h6870(driver) else "custom"


def builtin_recovery(name: str, driver: DeviceDriver) -> RecoveryPolicy | None:
    if name in ("h6870", "h6176") and name == builtin_name(driver):
        return plan_recovery
    return None


class _EmptyScenes:
    """Keep legacy manager catalog reads available without loading a scene file."""

    @property
    def scenes(self) -> list[dict[str, Any]]:
        return []

    def all_labels(self) -> list[str]:
        return []

    def find(self, query: str | int) -> None:
        return None

    def favorite_labels(self) -> list[str]:
        return []

    def summary_list(self) -> list[dict[str, Any]]:
        return []


def _validate_builtin(config: DriverConfig) -> None:
    row: dict[str, Any] = {
        "driver": config.driver, "device_id": config.device_id, "name": config.name, "sku": config.sku,
        "reverse": config.reverse, "turns": config.turns, "top_down": config.top_down,
    }
    if config.driver == "virtual":
        if config.ip or config.hardware_id is not None or set(config.options) != {"pixel_count"}:
            raise ValueError("Expected a virtual driver with only a pixel_count option")
        row["pixel_count"] = config.options["pixel_count"]
    else:
        if config.options:
            row["options"] = config.options
        row.update(ip=config.ip, hardware_id=config.hardware_id)
    _, key = validate_device_entry(row)
    if config.driver in LAN_DRIVERS and key != config.ip:
        raise ValueError("Expected a normalized IPv4 address")


def bind_builtin_drivers(
    registry: DriverRegistry, *, builtins: Iterable[str] | None = None,
) -> tuple[DriverRegistry, OnboardScenes]:
    """Preserve host registrations and load scenes only for an enabled provider."""
    def h6870(config: DriverConfig) -> DeviceDriver:
        return open_h6870(config.ip, reverse=config.reverse)

    def h6176(config: DriverConfig) -> DeviceDriver:
        return H6176Driver(GoveeLanClient(config.ip), reverse=config.reverse, **config.options)

    def h70b6(config: DriverConfig) -> DeviceDriver:
        options = dict(config.options)
        options.pop("gateway_type", None)
        return H70B6Driver(GoveeLanClient(config.ip), reverse=config.reverse,
                           hardware_id=config.hardware_id, **options)

    def virtual(config: DriverConfig) -> DeviceDriver:
        return VirtualDriver(config.options["pixel_count"], reverse=config.reverse)

    drivers = registry._copy(builtins=builtins)
    if "virtual" in drivers:
        drivers._bind_builtin("virtual", virtual, _validate_builtin, label="Virtual RGB")
    if CONTROL_AVAILABLE and "h6176" in drivers:
        drivers._bind_builtin("h6176", h6176, _validate_builtin, label="H6176 outdoor strip",
                              discover=_discover_lan, options=(
                                  DriverOption("rolls", "10 m rolls (default 3)", "integer", False, 1, 3),
                                  DriverOption("gradient", "Smooth transitions", "boolean", False),
                              ))
    if CONTROL_AVAILABLE and "h70b6" in drivers:
        drivers._bind_builtin("h70b6", h70b6, _validate_builtin, label="H70B6 curtain",
                              discover=_discover_lan, options=(
                                  DriverOption("ble_mac", "Curtain BLE MAC (automatic on discovery)", required=False),
                                  DriverOption("gateway_host", "Gateway IPv4 or hostname", required=False),
                                  DriverOption("gateway_port", "Gateway UDP port (4050)", "integer", False, 1, 65534),
                                  DriverOption("gateway_type", "Gateway type (nimble)", required=False),
                                  DriverOption("stream_mode", "Mode (fast_6zone or matrix_png)", required=False),
                              ))
    if CONTROL_AVAILABLE and "h6870" in drivers:
        drivers._bind_builtin("h6870", h6870, _validate_builtin, label="H6870 LAN", discover=_discover_lan)
        return drivers, SceneCatalog()
    return drivers, _EmptyScenes()
