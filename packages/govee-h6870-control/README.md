# Govee H6870 and H6176 control

Control H6870 strands and H6176 outdoor strips over the local network with Python 3.11 or later. Discovery, LAN commands and streaming packets use only the standard library. The 161 onboard scenes and optional Bluetooth client are for the H6870.

From this directory, install with `python -m pip install .` or `python -m pip install ".[ble]"` for the encrypted Bluetooth client in `govee_h6870_control.ble`.

## Play an H6870 scene

Enable LAN control on the strand and stop any other process streaming frames to it. Replace the example address with the controller's IP.

```python
from govee_h6870_control import GoveeLanClient, SceneCatalog, build_scene_frames

scene = SceneCatalog().find("Classic Christmas")
if scene is None:
    raise LookupError("Scene unavailable")
frames = build_scene_frames(scene)

with GoveeLanClient("192.168.1.50") as client:
    client.set_power(True)
    client.send_pt_real(frames)
```

Use `discover()` to list LAN devices. `resolve_device_ip()` accepts an explicit address, then checks `GOVEE_H6870_IP`, a local `.env`, and finally LAN discovery.

The built-in `PALETTES` mapping and its color tuples are read-only. To customize a scene, edit a copy such as `colors = list(PALETTES["Aurora"])` and pass it to `build_scene_frames(scene, colors=colors)`.

## Stream RGB frames

Each input frame has 250 RGB tuples in physical order. The H6870 accepts 243 Razer pixels, so the mapping averages the seven pairs that share a pixel. The caller controls timing and releases streaming mode when finished.

```python
from govee_h6870_control import GoveeLanClient, map_250_to_243

def stream(ip, timed_frames):
    with GoveeLanClient(ip) as client:
        client.razer_arm(True)
        try:
            for frame in timed_frames:
                client.razer_colors(map_250_to_243(frame))
        finally:
            client.razer_arm(False)
```

For offline use, `build_razer_frame(map_250_to_243(frame))` returns the encoded bytes. `razer_index_to_physical_250(index)` gives the physical LEDs associated with a Razer pixel.

## Encode an H6176 strip frame

Use 20 RGB tuples per connected 10 m roll (1–3 rolls). The strip needs all 60 controller addresses even for a shorter run. This offline example reverses two rolls and pads the unused addresses with black.

```python
from govee_h6870_control import build_h6176_razer_frame, h6176_pixel_count, map_h6176_frame

frame = [(0, 0, 0)] * h6176_pixel_count(2)
frame[0] = (255, 0, 0)
pixels = map_h6176_frame(frame, rolls=2, reverse=True)
assert pixels[39] == (255, 0, 0) and pixels[40:] == [(0, 0, 0)] * 20
packet = build_h6176_razer_frame(pixels, gradient=False)
assert len(packet) == 187
```

Use Wavefront’s [H6176 driver](../../docs/STANDALONE.md#connect-an-h6176-outdoor-strip) for live output. It manages stream activation and release, brightness scaling and the 30 FPS limit.
