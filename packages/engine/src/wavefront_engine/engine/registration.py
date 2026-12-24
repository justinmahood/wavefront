"""Configuration and identity rules for a managed strand. No driver I/O."""

from __future__ import annotations

from collections.abc import Container, Iterable, Mapping
from copy import deepcopy
from dataclasses import dataclass, field, replace
import json
import re
from typing import TYPE_CHECKING, Any, TypeVar

from .._installation import CONTROL_AVAILABLE
from .h6870_identity import (
    LAN_DRIVERS, driver_for_sku, match_lan_device, resolve_identity, slugify_id as slugify_id,
    validate_address, validate_identities,
)

if TYPE_CHECKING:
    from .device_manager import ManagedDevice

_T = TypeVar("_T")
# These names stay reserved even in virtual-only installations.
BUILTIN_DRIVERS = LAN_DRIVERS | {"virtual"}
LAN_OPTIONS = {
    "h6176": {"rolls", "gradient"},
    "h70b6": {"ble_mac", "gateway_host", "gateway_port", "gateway_type", "stream_mode"},
}
AVAILABLE_BUILTINS = BUILTIN_DRIVERS if CONTROL_AVAILABLE else frozenset({"virtual"})
CONTROL_REQUIRED = "Install wavefront-engine[h6870] to enable the Govee LAN drivers"


def configured_builtins(value: Any) -> list[str]:
    """Validate an explicit allowlist. An empty list disables every built-in."""
    if not isinstance(value, (list, tuple)):
        raise TypeError("builtin_drivers must be a list of built-in driver names")
    for name in value:
        if not isinstance(name, str) or name not in BUILTIN_DRIVERS:
            raise ValueError(f"Unknown built-in driver: {name!r}")
        if name not in AVAILABLE_BUILTINS:
            raise ValueError(CONTROL_REQUIRED)
    return list(dict.fromkeys(value))


def installation_hint(name: str) -> str:
    """Only suggest installation when a built-in is missing from this environment."""
    return f". {CONTROL_REQUIRED}" if name in LAN_DRIVERS and not CONTROL_AVAILABLE else ""


def copy_config(value: _T) -> _T:
    """Detach driver settings before passing them across an ownership boundary."""
    try:
        return deepcopy(value)
    except (RecursionError, TypeError) as exc:
        raise ValueError("Expected a copyable device configuration with limited nesting") from exc


@dataclass(frozen=True, slots=True)
class DriverConfig:
    """One resolved registration. The engine owns identity, geometry and display name."""

    driver: str
    device_id: str
    name: str
    sku: str
    reverse: bool = False
    turns: float = 11.0
    top_down: bool = False
    ip: str = ""
    hardware_id: str | None = None
    # Each registration owns a mutable working copy of the driver's settings.
    options: dict[str, Any] = field(default_factory=dict)
    # Provenance is set by the inventory loader, never by a registration body.
    restored: bool = field(default=False, compare=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "options", copy_config(self.options))


def validate_device_metadata(row: dict[str, Any]) -> None:
    name = row.get("name")
    if name is not None and (not isinstance(name, str) or not name.strip()):
        raise ValueError("Expected a device name")
    turns = row.get("turns", 11.0)
    if type(turns) not in (float, int) or not 1 <= turns <= 40:
        raise ValueError("Expected turns between 1 and 40")
    if any(key in row and type(row[key]) is not bool for key in ("reverse", "top_down")):
        raise ValueError("Expected boolean reverse and top_down options")


def _lan_options(row: dict[str, Any], driver: str) -> dict[str, Any]:
    """The add-on supplies scalar fields. The public form sends nested options."""
    allowed = LAN_OPTIONS.get(driver, set())
    options = row.get("options", {})
    _validate_options(options)
    flat = {key: row[key] for key in allowed if key in row}
    if options.keys() - allowed or options.keys() & flat.keys():
        raise ValueError(f"Unknown or repeated {driver} option")
    options = {**options, **flat}
    if driver == "h6176":
        rolls = options.get("rolls", 3)
        if type(rolls) is not int or not 1 <= rolls <= 3:
            raise ValueError("H6176 rolls must be 1, 2 or 3")
        if type(options.get("gradient", False)) is not bool:
            raise ValueError("Expected a boolean gradient")
    if driver == "h70b6":
        if options.get("stream_mode", "fast_6zone") not in ("fast_6zone", "matrix_png"):
            raise ValueError("Choose fast_6zone or matrix_png")
        if options.get("gateway_type", "nimble") != "nimble":
            raise ValueError("Only the NimBLE curtain gateway is supported")
        port = options.get("gateway_port", 4050)
        if type(port) is not int or not 1 <= port <= 65534:
            raise ValueError("Expected a gateway_port from 1 to 65534")
        host = options.get("gateway_host", "auto")
        if not isinstance(host, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}", host):
            raise ValueError("Expected a gateway hostname or IPv4 address")
        if "ble_mac" in options and (not isinstance(options["ble_mac"], str) or not re.fullmatch(
            r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", options["ble_mac"]
        )):
            raise ValueError("Expected ble_mac in AA:BB:CC:DD:EE:FF format")
    return options


def validate_device_entry(
    row: dict[str, Any], *, drivers: Container[str] = (),
) -> tuple[str, str]:
    """Validate against a registry or a collection of additional driver names."""
    if not isinstance(row, dict):
        raise ValueError("Expected a device object")
    validate_device_metadata(row)

    driver = row.get("driver", "h6870")
    if not isinstance(driver, str):
        raise ValueError(f"Unknown device driver: {driver!r}")
    # Plain containers have always listed extra drivers. Only a registry
    # explicitly selects which built-ins are available.
    allowed = getattr(drivers, "enabled_builtins", AVAILABLE_BUILTINS) if driver in BUILTIN_DRIVERS else drivers
    if driver not in allowed:
        raise ValueError(f"Unknown device driver: {driver!r}{installation_hint(driver)}")
    device_id = row.get("device_id")
    if driver in BUILTIN_DRIVERS and driver not in LAN_OPTIONS and "options" in row:
        raise ValueError(f"{driver} does not accept options")
    if driver not in LAN_DRIVERS:
        if not isinstance(device_id, str) or not re.fullmatch(r"[a-z0-9](?:[a-z0-9_]{0,78}[a-z0-9])?", device_id):
            raise ValueError("Expected device_id with 1–80 lowercase ASCII letters, numbers or internal underscores")
        if driver != "virtual":
            common = {"driver", "device_id", "name", "reverse", "turns", "top_down", "options"}
            if row.keys() - common:
                raise ValueError("Put driver-specific settings inside options")
            _validate_options(row.get("options", {}))
            return driver, device_id
        if row.get("ip") is not None or row.get("hardware_id") is not None:
            raise ValueError("Virtual devices have no IP or hardware ID")
        count = row.get("pixel_count")
        if type(count) is not int or not 1 <= count <= 4096:
            raise ValueError("Virtual pixel_count must be an integer from 1 to 4096")
        return "virtual", device_id
    address = validate_address(row)
    if driver_for_sku(row.get("sku", driver)) != driver:
        raise ValueError(f"SKU does not match the {driver} driver")
    if any(key in row and key not in LAN_OPTIONS.get(driver, set())
           for fields in LAN_OPTIONS.values() for key in fields):
        raise ValueError(f"Unexpected LAN settings for {driver}")
    _lan_options(row, driver)
    return driver, address


def _validate_options(value: Any) -> None:
    """Accept only objects that round-trip through the saved inventory unchanged."""
    if isinstance(value, dict):
        try:
            result = json.loads(json.dumps(value, allow_nan=False))
            if isinstance(result, dict) and result == value:
                return
        except (TypeError, ValueError, RecursionError):
            pass
    raise ValueError("Driver options must be a JSON object with string keys and finite values")


def plan_inventory(
    seeds: Iterable[dict[str, Any]], saved: Iterable[dict[str, Any]], registered: Iterable[str],
    *, drivers: Container[str] = (),
) -> list[DriverConfig]:
    """Merge by stable key, keep saved order and preflight IDs before any I/O."""
    configured: dict[tuple[str, str], dict[str, Any]] = {}
    for seed in seeds:
        seed_key = validate_device_entry(seed, drivers=drivers)
        if seed_key in configured:
            if seed_key[0] in LAN_DRIVERS:
                raise ValueError(f"Duplicate physical IP: {seed_key[1]}")
            raise ValueError(f"Duplicate {seed_key[0]} device ID: {seed_key[1]}")
        configured[seed_key] = dict(seed)
    entries = []
    for row in saved:
        # Before model filtering the first device was persisted without a
        # driver, even for other SKUs. Recover known models before opening I/O.
        if isinstance(row, dict) and "driver" not in row and "sku" in row:
            model = driver_for_sku(row["sku"])
            if model and model != "h6870":
                row = {**row, "driver": model}
        saved_key = validate_device_entry(row, drivers=drivers)
        overrides = configured.pop(saved_key, {})
        entry = {**row, **{k: v for k, v in overrides.items() if v is not None}}
        if saved_key[0] in LAN_OPTIONS:
            model = saved_key[0]
            for key in LAN_OPTIONS[model]:
                entry.pop(key, None)
            entry["options"] = {**_lan_options(row, model), **_lan_options(overrides, model)}
        if row.get("device_id"):
            entry["device_id"] = row["device_id"]
        entries.append(entry)
    saved_count = len(entries)
    entries.extend(configured.values())

    validate_identities(entries)

    # Check the entire merged inventory before constructing any LAN client.
    # Resolve physical IDs first so virtual collisions fail in either order.
    used = set(registered)
    plan: list[DriverConfig] = []
    for row in entries:
        driver, key = validate_device_entry(row, drivers=drivers)
        if driver not in LAN_DRIVERS:
            plan.append(_fixed_config(driver, key, row))
            continue
        device_id = row.get("device_id")
        if device_id and slugify_id(device_id) in used:
            raise ValueError(f"Duplicate device ID: {device_id}")
        cfg = physical_config(
            key, device_id, row.get("name"), row.get("sku", driver.upper()), used,
            driver=driver, options=_lan_options(row, driver),
            reverse=row.get("reverse", False), turns=float(row.get("turns", 11.0)),
            top_down=row.get("top_down", False), hardware_id=row.get("hardware_id"),
        )
        used.add(cfg.device_id)
        plan.append(cfg)
    for cfg in plan:
        if cfg.driver not in LAN_DRIVERS:
            if cfg.device_id in used:
                raise ValueError(f"Duplicate device ID: {cfg.device_id}")
            used.add(cfg.device_id)
    return [replace(cfg, restored=True) if i < saved_count else cfg for i, cfg in enumerate(plan)]


def virtual_config(row: dict[str, Any], *, drivers: Container[str] = ()) -> DriverConfig:
    if not isinstance(row, dict):
        raise ValueError("Expected a device object")
    if row.get("driver", "virtual") != "virtual":
        raise ValueError("Expected a virtual device")
    _, device_id = validate_device_entry({"driver": "virtual", **row}, drivers=drivers)
    return _fixed_config("virtual", device_id, row)


def _fixed_config(driver: str, device_id: str, row: dict[str, Any]) -> DriverConfig:
    name = device_id if row.get("name") is None else row["name"]
    if driver == "virtual":
        sku, options = "Virtual RGB", {"pixel_count": row["pixel_count"]}
    else:
        sku, options = driver, row.get("options", {})
    return DriverConfig(
        driver, device_id, name.strip()[:80], sku,
        reverse=row.get("reverse", False), turns=row.get("turns", 11.0), top_down=row.get("top_down", False),
        options=options,
    )


def physical_config(
    ip: str, device_id: str | None, name: str | None, sku: str, used: Container[str], *,
    reverse: bool, turns: float, top_down: bool, hardware_id: str | None,
    driver: str = "h6870", options: dict[str, Any] | None = None,
) -> DriverConfig:
    resolved, suffix = resolve_identity(ip, device_id, used, driver=driver)
    return DriverConfig(
        driver, resolved, (name or f"Govee {sku} ({suffix.upper()})").strip()[:80], sku,
        reverse=reverse, turns=turns, top_down=top_down, ip=ip, hardware_id=hardware_id, options=options or {},
    )


def inventory_entry(device: ManagedDevice) -> dict[str, Any]:
    """Serialize a registration in the same format accepted by plan_inventory."""
    row: dict[str, Any] = {
        "device_id": device.id, "name": device.name,
        "reverse": device.reverse, "turns": device.turns, "top_down": device.top_down,
    }
    if device.driver_type == "virtual":
        row.update(driver="virtual", pixel_count=device.capabilities.pixel_count)
    elif device.driver_type in LAN_DRIVERS:
        # Rows predating driver selection have no driver field.
        row.update(ip=device.ip, hardware_id=device.hardware_id, sku=device.sku)
        if device.driver_type != "h6870":
            row.update(driver=device.driver_type, options=device._driver_options)
    else:
        row.update(driver=device.driver_type, options=device._driver_options)
    return row


def match_registration(
    cfg: DriverConfig, inventory: Iterable[ManagedDevice], *, require_new: bool,
) -> ManagedDevice | None:
    """Only LAN registrations support identifying an existing device by address."""
    if cfg.driver not in LAN_DRIVERS:
        return None
    return match_lan_device(cfg, inventory, require_new=require_new)


def lan_registration(
    row: dict[str, Any], used: Container[str], *, drivers: Container[str],
) -> DriverConfig:
    """Legacy LAN adds and discovery treat device_id as a suggested name."""
    driver, address = validate_device_entry(row, drivers=drivers)
    if driver not in LAN_DRIVERS:
        raise ValueError("Expected an H6870 or another Govee LAN device")
    return physical_config(
        address, row.get("device_id"), row.get("name"), row.get("sku", driver.upper()), used,
        driver=driver, options=_lan_options(row, driver),
        reverse=row.get("reverse", False), turns=row.get("turns", 11.0),
        top_down=row.get("top_down", False), hardware_id=row.get("hardware_id"),
    )


def discovery_registration(
    driver: str, reply: Mapping[str, Any], devices: Mapping[str, ManagedDevice], *, drivers: Container[str],
) -> DriverConfig | None:
    """Resolve discovery against a stable inventory without opening any drivers."""
    if not isinstance(reply, Mapping) or reply.get("driver", driver) != driver:
        raise ValueError(f"Expected a {driver} registration")
    row = copy_config(dict(reply))
    if driver in LAN_DRIVERS:
        sku = row.get("sku")
        if driver_for_sku(sku) != driver:
            return None
        identity = row.get("device_id")
        return lan_registration(
            {"driver": driver, "ip": row.get("ip"), "sku": sku, "device_id": identity, "hardware_id": identity},
            devices, drivers=drivers,
        )

    row["driver"] = driver
    _, key = validate_device_entry(row, drivers=drivers)
    existing = devices.get(key)
    if existing is not None and existing.driver_type == driver:
        return None  # Preserve settings when a provider returns the same device.
    cfg, = plan_inventory([row], [], devices, drivers=drivers)
    return cfg
