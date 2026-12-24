"""Camera-derived positions for individually addressable lights without a wire model."""

from __future__ import annotations

from itertools import combinations
import math
from statistics import median
from typing import Any

from .reconstruction import (
    Reconstruction, _cross3, _jacobi_eigh, _vec_dot, _vec_norm, _vec_unit,
    image_observations, reconstruct,
)

MIN_FIXTURES = 8
MAX_FIXTURES = 128
MIN_VIEWS = 4


def _spread(points: list[list[float]]) -> list[float]:
    center = [sum(axis) / len(points) for axis in zip(*points)]
    rows = [[v - mean for v, mean in zip(p, center)] for p in points]
    values, _ = _jacobi_eigh([[sum(p[i] * p[j] for p in rows) for j in range(3)] for i in range(3)])
    return values


def _align(fit: Reconstruction, ids: list[int], *, canonical_front: bool = True) -> dict[int, list[float]]:
    """Keep one scale for all axes. Positive Y faces the camera, Z points up."""
    up = fit.up
    right = [sum(fit.rotations[j][0][i] for j in fit.good_views) for i in range(3)]
    if _vec_norm(right) < .25 * len(fit.good_views):
        if canonical_front:
            raise ValueError("Scan from one side with the phone upright")
        first = fit.rotations[fit.good_views[0]][0]
        dot = _vec_dot(first, up)
        right = [first[i] - dot * up[i] for i in range(3)]
        if _vec_norm(right) < 1e-6:
            right = [1.0, 0.0, 0.0] if abs(up[0]) < 0.8 else [0.0, 1.0, 0.0]
    front = _vec_unit(_cross3(right, up))
    right = _cross3(up, front)
    rows = {i: [_vec_dot(fit.points[i], axis) for axis in (right, front, up)] for i in ids}
    # A line or a near-planar set can fit many camera paths equally well.
    largest, _, smallest = _spread(list(rows.values()))
    if largest < 1e-8 or smallest < .001 * largest:
        raise ValueError("Include lights at different depths and heights")
    axes = list(zip(*rows.values()))
    center = [(min(axis) + max(axis)) / 2 for axis in axes]
    scale = max((max(axis) - min(axis)) / extent for axis, extent in zip(axes, (2, 2, 1)))
    return {
        i: [round((p[k] - center[k]) / scale + (0.5 if k == 2 else 0), 5) for k in range(3)]
        for i, p in rows.items()
    }


def solve_ceiling(frames: list[dict[str, Any]], count: int) -> dict[str, Any]:
    """Project two matching patterns from a stationary upward-facing camera onto X/Y."""
    if type(count) is not int or not 2 <= count <= MAX_FIXTURES:
        raise ValueError(f"Ceiling scans support 2 to {MAX_FIXTURES} lights")
    if len(frames) < 2:
        raise ValueError("Keep the phone still for two patterns")
    first, second = frames[-2:]
    if first["aspect"] != second["aspect"] or first["burst"] >= second["burst"]:
        raise ValueError("Keep the phone in the same orientation for two patterns")

    def positions(frame: dict) -> dict[int, tuple[float, float]]:
        # u spans [-1, 1], v spans [0, 1] upward. In a top view the
        # top of an upward-facing camera image is the front (+Y).
        return {p["index"]: (p["u"] * frame["aspect"] / 2, p["v"] - .5)
                for p in frame["points"] if p["conf"] >= .9 and -1 <= p["u"] <= 1 and 0 <= p["v"] <= 1}

    a, b = positions(first), positions(second)
    matched = a.keys() & b.keys()
    if matched != set(range(count)):
        raise ValueError(f"Confirmed {len(matched)} of {count} lights. Keep every light in view.")
    if any(math.dist(a[i], b[i]) > .025 for i in matched):
        raise ValueError("The lights moved in the frame. Hold still for two patterns.")
    points = [tuple((x + y) / 2 for x, y in zip(a[i], b[i])) for i in range(count)]
    if any(math.dist(x, y) < .015 for x, y in combinations(points, 2)):
        raise ValueError("Two lights overlap. Move closer and keep all lights in view.")
    axes = list(zip(*points))
    center = [(min(axis) + max(axis)) / 2 for axis in axes]
    scale = max(max(axis) - min(axis) for axis in axes) / 2
    channels = [
        {"index": i, "views": 2, "point": [round((v - c) / scale, 5) for v, c in zip(point, center)] + [.5]}
        for i, point in enumerate(points)
    ]
    return {"geometry": "plane", "channels": channels, "stats": {"measured": count}}


def solve_fixture_keyframes(
    frames: list[dict[str, Any]], count: int, *, fast_preview: bool = False,
) -> dict[str, Any]:
    """Propose local points in logical frame order. Missing positions stay unknown."""
    if type(count) is not int or not MIN_FIXTURES <= count <= MAX_FIXTURES:
        raise ValueError(f"Standalone capture supports {MIN_FIXTURES} to {MAX_FIXTURES} channels")
    return measure_channels(frames, count, fast_preview=fast_preview)


def measure_channels(
    frames: list[dict[str, Any]], count: int, *, fast_preview: bool = False, canonical_front: bool = True,
) -> dict[str, Any]:
    """Estimate a shared relative point cloud for a fixture or a whole installation."""
    views = []
    for frame in frames:
        # Sparse highlights have few neighboring tracks to disprove incorrect
        # IDs. Only use exact codes and unambiguous single erasures.
        view = {i: obs for i, obs in image_observations(frame, count).items() if obs[2] >= .9}
        if len(view) >= 6:
            views.append(view)
    if len(views) < MIN_VIEWS:
        raise ValueError("Capture at least four overlapping views with six lights visible in each")
    fit = reconstruct(views, count, fast_preview=fast_preview, minimum_points=MIN_FIXTURES)
    good = fit.good_views
    if len(good) < MIN_VIEWS:
        raise ValueError("Keep more lights in view and move slowly")
    rows = []
    accepted = []
    for i in range(count):
        seen = [j for j in good if i in views[j]]
        support = [j for j in seen if (j, i) in fit.inliers and fit.errors.get((j, i), 10) <= .03]
        rays = [_vec_unit([v - c for v, c in zip(fit.points[i], fit.centers[j])]) for j in support]
        angle = max((math.degrees(math.acos(min(1, abs(_vec_dot(a, b)))))
                     for a, b in combinations(rays, 2)), default=0)
        reason = None
        if len(seen) < 3:
            reason = "visibility"
        elif len(support) < max(3, .6 * len(seen)):
            reason = "fit"
        elif angle < 10:
            reason = "parallax"
        else:
            accepted.append(i)
        errors = [fit.errors[j, i] * 50 for j in support]
        rows.append(dict(index=i, views=len(support), angle_deg=round(angle, 1), reason=reason,
                         median_error_pct=round(median(errors), 3) if errors else None))
    if len(accepted) < MIN_FIXTURES:
        raise ValueError("Move sideways for more depth and keep at least eight lights visible across views")
    points = _align(fit, accepted, canonical_front=canonical_front)
    for row in rows:
        row["point"] = points.get(row["index"])
    return {
        "method": "fixture_sfm", "captures_used": len(good), "channels": rows,
        "stats": {"measured": len(accepted), "unresolved": count - len(accepted)},
    }
