"""H6176 RGBIC outdoor strip. Always address the full 60-IC controller."""

from collections.abc import Sequence

from .colors import RGB
from .lan import build_razer_frame

ICS_PER_ROLL = 20
MAX_ROLLS = 3
WIRE_COUNT = ICS_PER_ROLL * MAX_ROLLS


def h6176_pixel_count(rolls: int) -> int:
    if type(rolls) is not int or not 1 <= rolls <= MAX_ROLLS:
        raise ValueError("H6176 rolls must be 1, 2 or 3")
    return rolls * ICS_PER_ROLL


def map_h6176_frame(colors: Sequence[RGB], rolls: int = MAX_ROLLS, *, reverse: bool = False) -> list[RGB]:
    count = h6176_pixel_count(rolls)
    pixels = list(colors)
    if len(pixels) != count:
        raise ValueError(f"Expected {count} logical H6176 pixels")
    if reverse:
        pixels.reverse()
    # Short B0 packets stretch across the kit. Only the active span reverses.
    return pixels + [(0, 0, 0)] * (WIRE_COUNT - count)


def build_h6176_razer_frame(pixels: Sequence[RGB], *, gradient: bool = False) -> bytes:
    """Last check before transmission. Oversize frames can wedge the controller."""
    if len(pixels) != WIRE_COUNT:
        raise ValueError("H6176 requires exactly 60 wire pixels")
    packet = build_razer_frame(pixels, gradient=gradient)
    if len(packet) != 187 or packet[5] != WIRE_COUNT:
        raise ValueError("Invalid H6176 frame size")
    return packet
