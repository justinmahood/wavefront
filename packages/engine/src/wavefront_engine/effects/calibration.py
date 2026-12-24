"""Camera scan geometry and fixed-angle calibration in raw address order."""

from __future__ import annotations

from collections import Counter
import math
from typing import Any, Iterable

from .._legacy_calibration import LEGACY_LAYOUT, LEGACY_SKU
from ..devices import CalibrationLayout
from ..rendering import Point3D
from .reconstruction import _jacobi_eigh


def geometry_parameters(shape: str) -> dict[str, Any]:
    """Version the fitting policy separately from the raw wiring."""
    if shape == "tree":
        return {"version": 1}
    if shape == "strip":
        return {"version": 1, "max_gap": 3}
    if shape == "plane":
        return {"version": 1, "max_rms_ratio": 0.12}
    raise ValueError("Choose tree, strip or plane for camera geometry")


class CalibrationGeometry:
    """Expand raw observations once per solve, keeping logical strand boundaries."""

    def __init__(
        self, layouts: Iterable[CalibrationLayout] | None, count: int | None, strand_count: int | None, *, shape: str = "tree",
    ) -> None:
        if layouts is None:
            # Compatibility for callers that only supply H6870 counts.
            size = LEGACY_LAYOUT.pixel_count
            if count is None:
                count = size * (strand_count or 1)
            strands = strand_count if strand_count is not None else max(1, round(count / size))
            layouts = (LEGACY_LAYOUT,) * strands
        else:
            layouts = tuple(layouts)
            total = sum(layout.pixel_count for layout in layouts)
            if ((count is not None and count != total)
                    or (strand_count is not None and strand_count != len(layouts))):
                raise ValueError("Calibration layouts do not match the requested counts")
            count = total
        if not layouts or count < 1:
            raise ValueError("Expected at least one calibration layout")
        self.count = count
        self.legacy = all(layout == LEGACY_LAYOUT for layout in layouts)
        self.shape = shape
        self.parameters = geometry_parameters(shape)
        self.metadata = {"geometry": shape, "geometry_parameters": self.parameters}
        if self.legacy:
            self.metadata["sku"] = LEGACY_SKU
        self.addresses: list[tuple[int, ...]] = []
        self.spans: list[tuple[int, int]] = []
        self.strand_indices: list[int] = []
        start = 0
        for strand, layout in enumerate(layouts):
            end = min(count, start + layout.pixel_count)
            self.spans.append((start, end))
            self.strand_indices.extend([strand] * (end - start))
            self.addresses.extend(
                tuple(start + i for i in group if start + i < count) for group in layout.addresses
            )
            start = end
        if start < count:
            raise ValueError("Too few strands for the requested LED count")

    def fit_surface(
        self, measured: dict[int, Point3D],
    ) -> tuple[list[Point3D], tuple[float, float, float, float]]:
        """Complete in camera units before placing all members in one isotropic frame."""
        if not all(math.isfinite(v) for point in measured.values() for v in point):
            raise ValueError("Non-finite camera coordinates")
        if self.shape == "strip":
            points = self._strip(measured)
        elif self.shape == "plane":
            if len(measured) != self.count:
                raise ValueError("Capture each planar light from multiple angles. Wire order cannot fill a plane.")
            points = self._plane([measured[i] for i in range(self.count)])
        else:
            raise ValueError("Surface fitting requires strip or plane geometry")

        # X and Y span [-1, 1], Z spans [0, 1]. Use one divisor for all three
        # axes and the camera trail, including a perfectly horizontal strip.
        bounds = [(min(axis), max(axis)) for axis in zip(*points)]
        cx, cy, cz = [(lo + hi) / 2 for lo, hi in bounds]
        dx, dy, dz = [hi - lo for lo, hi in bounds]
        scale = max(dx / 2, dy / 2, dz)
        if scale < 1e-8 or not all(math.isfinite(v) for v in (scale, cx, cy, cz)):
            raise ValueError("Insufficient separation between measured lights")
        return points, (cx, cy, cz - scale / 2, scale)

    def _strip(self, measured: dict[int, Point3D]) -> list[Point3D]:
        points = measured.copy()
        for first, stop in self.spans:
            known = [i for i in range(first, stop) if i in measured]
            if first not in measured or stop - 1 not in measured:
                raise ValueError("Capture both ends of each strip before saving")
            for left, right in zip(known, known[1:]):
                gap = right - left - 1
                if gap > self.parameters["max_gap"]:
                    raise ValueError(f"Missing {gap} consecutive strip pixels after {left}. Capture more views.")
                for i in range(left + 1, right):
                    t = (i - left) / (right - left)
                    a, b = measured[left], measured[right]
                    points[i] = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]), a[2] + t * (b[2] - a[2]))
        return [points[i] for i in range(self.count)]

    def _plane(self, points: list[Point3D]) -> list[Point3D]:
        # Orthogonal least squares. Retain the physical tilt and all in-plane
        # offsets. A nearly linear cloud cannot constrain a surface normal.
        center = [sum(axis) / len(points) for axis in zip(*points)]
        offsets = [[x - c for x, c in zip(p, center)] for p in points]
        scatter = [[sum(p[i] * p[j] for p in offsets) for j in range(3)] for i in range(3)]
        values, vectors = _jacobi_eigh(scatter)
        if values[0] <= 1e-12 or values[1] <= 1e-4 * values[0]:
            raise ValueError("Plane fit needs measurements spanning both width and height")
        if values[2] > values[1] * self.parameters["max_rms_ratio"] ** 2:
            raise ValueError("Measured lights do not form a reliable plane. Try a wider camera arc.")
        normal = [row[2] for row in vectors]
        projected = []
        for point, offset in zip(points, offsets):
            distance = sum(n * v for n, v in zip(normal, offset))
            projected.append((point[0] - distance * normal[0], point[1] - distance * normal[1],
                              point[2] - distance * normal[2]))
        return projected

    def repair_outliers(self, points: list[Point3D], threshold: float) -> int:
        """Apply strand-local median repairs in place, using the original neighbors."""
        repaired = 0
        for start, end in self.spans:
            candidates: list[tuple[int, Point3D]] = []
            for i in range(start, end):
                win = points[max(start, i - 4) : min(end, i + 5)]
                mx = _median([p[0] for p in win])
                my = _median([p[1] for p in win])
                mz = _median([p[2] for p in win])
                x, y, z = points[i]
                if math.sqrt((x - mx) ** 2 + (y - my) ** 2 + (z - mz) ** 2) > threshold:
                    candidates.append((i, (mx, my, mz)))
            # On a sparsely sampled curve this window can span a whole turn.
            # Require a majority of points to support the filter on new layouts.
            if not self.legacy and len(candidates) * 2 >= end - start:
                continue
            for i, point in candidates:
                points[i] = point
            repaired += len(candidates)
        return repaired


def _median(vals: list[float]) -> float:
    s = sorted(vals)
    return s[len(s) // 2]


def triangulate_captures(
    captures: list[dict[str, Any]],
    count: int | None = None,
    *,
    strand_count: int | None = None,
    layouts: Iterable[CalibrationLayout] | None = None,
    shape: str = "tree",
) -> dict[str, Any]:
    if not captures:
        raise ValueError("No captures available.")
    geometry = CalibrationGeometry(layouts, count, strand_count, shape=shape)
    count = geometry.count
    obs: dict[int, list[tuple[float, float, float]]] = {}
    for cap in captures:
        theta = math.radians(float(cap["angle_deg"]))
        pts_list = cap.get("points", [])
        if not pts_list:
            continue
        bins = Counter((round(float(p["u"]) * 25), round(float(p["v"]) * 25)) for p in pts_list)
        bad_bins = {b for b, cnt in bins.items() if cnt >= 4}
        clean_pts = [
            p for p in pts_list if (round(float(p["u"]) * 25), round(float(p["v"]) * 25)) not in bad_bins
        ]
        if not clean_pts:
            continue
        u_med = _median([float(p["u"]) for p in clean_pts])
        for item in clean_pts:
            r_idx = int(item["index"])
            if 0 <= r_idx < len(geometry.addresses):
                u = float(item["u"]) - u_med
                if shape != "tree":
                    # In browser captures u spans two widths and v spans one height.
                    u *= float(cap.get("aspect", 2.0)) / 2
                v = float(item["v"])
                for target_idx in geometry.addresses[r_idx]:
                    obs.setdefault(target_idx, []).append((theta, u, v))
    if not obs:
        raise ValueError("No valid LED observations found across captures.")

    raw_pts: dict[int, Point3D] = {}
    multi_view = 0
    single_view = 0
    for idx, samples in obs.items():
        z_est = sum(v for _, _, v in samples) / len(samples)
        if len(samples) >= 2:
            a00 = a01 = a11 = b0 = b1 = 0.0
            for th, u, _v in samples:
                c0, c1 = -math.sin(th), math.cos(th)
                a00 += c0 * c0
                a01 += c0 * c1
                a11 += c1 * c1
                b0 += c0 * u
                b1 += c1 * u
            det = a00 * a11 - a01 * a01
            if abs(det) > 1e-3:
                raw_pts[idx] = ((a11 * b0 - a01 * b1) / det, (-a01 * b0 + a00 * b1) / det, z_est)
                multi_view += 1
                continue
        if shape == "strip" and len(captures) == 1:
            # A single fixed view is an explicitly flat projection. Keep its
            # measured spacing, including straight strips that cannot seed SfM.
            th, u, _v = samples[0]
            raw_pts[idx] = (-u * math.sin(th), u * math.cos(th), z_est)
            single_view += 1
            continue
        if shape != "tree":
            continue  # A lone ray gives no measured depth in a multi-view scan.
        th, u, _v = samples[0]
        raw_pts[idx] = (-u * math.sin(th) + 0.15 * math.cos(th), u * math.cos(th) + 0.15 * math.sin(th), z_est)
        single_view += 1

    if shape != "tree":
        points, (cx, cy, zmin, scale) = geometry.fit_surface(raw_pts)
        leds = [
            {"index": i, "strand_index": geometry.strand_indices[i],
             "x": round((x - cx) / scale, 4), "y": round((y - cy) / scale, 4),
             "z": round((z - zmin) / scale, 4), "observed_views": len(obs[i]) if i in raw_pts else 0}
            for i, (x, y, z) in enumerate(points)
        ]
        return {
            **geometry.metadata, "led_count": count, "captures_used": len(captures), "leds": leds,
            "method": "fixed_projection" if single_view else "fixed_angles",
            "stats": {"multi_view_leds": multi_view, "single_view_leds": single_view,
                      "interpolated_leds": count - len(raw_pts), "outliers_repaired": 0},
        }

    if geometry.legacy:
        # Preserve the original canvas-wide interpolation for sparse H6870 scans.
        known_by_strand = [sorted(raw_pts)] * len(geometry.spans)
    else:
        known_by_strand = [
            [i for i in range(start, end) if i in raw_pts] for start, end in geometry.spans
        ]
        if not all(known_by_strand):
            raise ValueError("Need observations on every strand to calibrate this display")
    pts: list[Point3D] = [(0.0, 0.0, 0.0)] * count
    for i in range(count):
        if i in raw_pts:
            pts[i] = raw_pts[i]
        else:
            known = known_by_strand[geometry.strand_indices[i]]
            prev_i = max((k for k in known if k < i), default=None)
            next_i = min((k for k in known if k > i), default=None)
            if prev_i is not None and next_i is not None:
                a = (i - prev_i) / (next_i - prev_i)
                p0, p1 = raw_pts[prev_i], raw_pts[next_i]
                pts[i] = (p0[0] + a * (p1[0] - p0[0]), p0[1] + a * (p1[1] - p0[1]), p0[2] + a * (p1[2] - p0[2]))
            elif prev_i is not None:
                pts[i] = raw_pts[prev_i]
            else:
                assert next_i is not None
                pts[i] = raw_pts[next_i]

    cx = sum(p[0] for p in pts) / count
    cy = sum(p[1] for p in pts) / count
    zs = [p[2] for p in pts]
    zmin, zmax = min(zs), max(zs)
    zspan = max(1e-4, zmax - zmin)
    radii = sorted(math.hypot(p[0] - cx, p[1] - cy) for p in pts)
    scale_r = max(1e-4, radii[int(len(radii) * 0.97)])
    # Clamping a NaN would turn overflow into a plausible, but corrupt, map.
    if not all(math.isfinite(n) for n in (cx, cy, zmin, zmax, zspan, scale_r, max(radii))):
        raise ValueError("Calibration coordinates out of range")

    norm = [
        (max(-1.1, min(1.1, (x - cx) / scale_r)), max(-1.1, min(1.1, (y - cy) / scale_r)), (z - zmin) / zspan)
        for x, y, z in pts
    ]

    outliers = geometry.repair_outliers(norm, 0.40)
    final_leds = []
    for i, (x, y, z) in enumerate(norm):
        final_leds.append(
            {"index": i, "x": round(x, 4), "y": round(y, 4), "z": round(z, 4), "observed_views": len(obs.get(i, []))}
        )

    return {
        **geometry.metadata,
        "led_count": count,
        "captures_used": len(captures),
        "stats": {
            "multi_view_leds": multi_view,
            "single_view_leds": single_view,
            "interpolated_leds": count - multi_view - single_view,
            "outliers_repaired": outliers,
        },
        "leds": final_leds,
    }
