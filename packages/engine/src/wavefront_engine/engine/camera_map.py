"""Validate camera geometry before either activating or replacing a saved map."""

from __future__ import annotations

from copy import deepcopy
import math
from pathlib import Path
from typing import Any, Mapping, Sequence

from .._legacy_calibration import LEGACY_LAYOUT
from ..devices import CalibrationLayout
from ..effects.calibration import geometry_parameters
from ..rendering import Point3D
from ..rendering.geometry import pixel_spans

_METADATA_KEYS = ("saved_at", "captures_used", "stats", "cameras", "method", "geometry", "geometry_parameters")


class CalibrationConflictError(ValueError):
    """The target layout or current control lease prevents calibration."""


def calibration_shape(members: Sequence[Any], requested: str | None) -> str:
    """Choose one common frame for the target, independent of its address wiring."""
    if requested is None:
        kinds = {member.display_type for member in members}
        return "strip" if kinds == {"strip"} else "plane" if kinds == {"area"} else "tree"
    geometry_parameters(requested)
    return requested


def check_roll_coverage(members: Sequence[Any], captures: Sequence[Mapping[str, Any]]) -> None:
    """Use raw observations before a solver can fill an unobserved tail."""
    if not any(member.driver_type == "h6176" for member in members):
        return
    seen = {point["index"] for capture in captures for point in capture.get("points", ())
            if isinstance(point, Mapping) and type(point.get("index")) is int}
    offset = 0
    for member in members:
        count = member.calibration_layout().address_count
        if member.driver_type == "h6176":
            visible = [not seen.isdisjoint(range(start, start + 20))
                       for start in range(offset, offset + count, 20)]
            if visible[0] and not visible[-1]:
                rolls = len(visible) - visible[::-1].index(True)
                if all(visible[:rolls]):
                    raise ValueError(
                        f"{member.name}: no detections after IC {rolls * 20 - 1}. "
                        f"If only {rolls} roll(s) are connected, set rolls={rolls} and rescan. "
                        "Otherwise bring the remaining lights into view. The saved map is unchanged."
                    )
        offset += count


def replay_path(map_file: Path) -> Path:
    """Keep only the last finished live scan, independently of the active geometry."""
    return map_file.with_name(f"scan_{map_file.name}")


def camera_metadata(data: Mapping[str, Any]) -> dict[str, Any]:
    """Detach the public metadata without duplicating the per-LED observations."""
    return {key: deepcopy(data.get(key)) for key in _METADATA_KEYS}


def encode_layouts(layouts: Sequence[CalibrationLayout]) -> list[dict[str, Any]]:
    """Keep the scan order on disk so even equal-size rewiring is detectable."""
    return [
        {"pixel_count": layout.pixel_count, "addresses": [list(group) for group in layout.addresses]}
        for layout in layouts
    ]


def _map_blocks(
    data: dict[str, Any], count: int, member_ids: Sequence[str] | None, layouts: Sequence[CalibrationLayout],
) -> tuple[tuple[slice, ...], list[int]]:
    """Return logical blocks in file order and their indices in the requested order."""
    if member_ids is None:
        ordered = list(layouts)
        order = [0]
    else:
        saved = data.get("member_ids")
        if (
            not isinstance(saved, list)
            or not all(isinstance(mid, str) for mid in saved)
            or len(saved) != len(member_ids)
            or len(layouts) != len(member_ids)
            or not all(isinstance(mid, str) for mid in member_ids)
            or len(set(saved)) != len(saved)
            or set(saved) != set(member_ids)
        ):
            raise ValueError("Saved camera map does not match this display's members")
        by_id = dict(zip(member_ids, layouts))
        ordered = [by_id[mid] for mid in saved]
        positions = {mid: i for i, mid in enumerate(saved)}
        order = [positions[mid] for mid in member_ids]

    if "calibration_layouts" in data:
        raw = data["calibration_layouts"]
        if not ordered or not isinstance(raw, list) or len(raw) != len(ordered):
            raise ValueError("Invalid saved calibration layouts")
        for item, expected in zip(raw, ordered):
            if (not isinstance(item, dict) or not isinstance(item.get("addresses"), list)
                    or CalibrationLayout(item.get("pixel_count"), item["addresses"]) != expected):
                raise ValueError("Saved camera map does not match the calibration layout")
    elif any(layout != LEGACY_LAYOUT for layout in ordered):
        raise ValueError("Cannot verify a legacy map against this calibration layout")

    sizes = tuple(layout.pixel_count for layout in ordered) or (count,)
    if len(sizes) != len(order) or sum(sizes) != count:
        raise ValueError("Camera map sizes do not match the device layout")
    return pixel_spans(sizes), order


def decode_camera_map(
    data: dict[str, Any], count: int, *, member_ids: Sequence[str] | None = None,
    layouts: Sequence[CalibrationLayout] = (),
) -> tuple[list[Point3D], dict[str, Any]]:
    """Decode physical LED order, matching complete strand blocks by stable ID."""
    if not isinstance(data, dict):
        raise ValueError("Expected a camera map object")
    leds = data.get("leds")
    size = data.get("led_count", count)
    if type(size) is not int or size != count or count <= 0 or not isinstance(leds, list) or len(leds) != count:
        raise ValueError(f"Expected a camera map with {count} LEDs")

    blocks, order = _map_blocks(data, count, member_ids, layouts)
    points: list[Point3D] = []
    views: list[int] = []
    strand = 0
    for i, led in enumerate(leds):
        if i == blocks[strand].stop:
            strand += 1
        if not isinstance(led, dict):
            raise ValueError(f"Expected a camera map object at LED {i}")
        index, block = led.get("index", i), led.get("strand_index", strand)
        if type(index) is not int or type(block) is not int or index != i or block != strand:
            raise ValueError(f"Invalid camera map index at LED {i}")
        if any(type(led.get(key)) not in (int, float) for key in ("x", "y", "z")):
            raise ValueError(f"Invalid coordinates at LED {i}")
        try:
            point = (float(led["x"]), float(led["y"]), float(led["z"]))
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Invalid coordinates at LED {i}") from exc
        if not all(math.isfinite(v) for v in point):
            raise ValueError(f"Non-finite coordinates at LED {i}")
        observed = led.get("observed_views", 0)
        if type(observed) is not int or observed < 0:
            raise ValueError(f"Invalid observation count at LED {i}")
        points.append(point)
        views.append(observed)

    # Validate in scan order first. Reorder only the in-memory view.
    if order != list(range(len(blocks))):
        points = [point for i in order for point in points[blocks[i]]]
        views = [n for i in order for n in views[blocks[i]]]

    meta = camera_metadata(data)
    meta["observed_views"] = views
    return points, meta
