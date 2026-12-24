# Map lights and place displays

[Documentation](README.md) / [Web UI](USER_GUIDE.md) / Mapping

Start with the default layout. In **Library**, preview **Wave** or **Rings**. If the effect travels in the wrong direction, [check the strand order and direction](USER_GUIDE.md#combine-strands) first. If a wave appears to jump between branches or cross the room out of order, choose which positions to change.

| What needs adjusting? | Where to start | What gets saved |
| --- | --- | --- |
| A strip or lights on a flat surface | [Choose the camera geometry](#choose-the-camera-geometry) | One map for the selected device or assembly |
| LEDs on one tree | [Map a tree](#map-a-tree) | A map for the strand or the exact combination of strands |
| Channels on one editable device | [Place by hand](#place-individual-lights) or [scan an area](#scan-an-area-with-your-phone) | Positions relative to that device |
| Bulbs combined into a fixed display | [Scan ceiling lights](#scan-ceiling-lights) or [edit the display](USER_GUIDE.md#choose-individual-pixels-or-make-a-fixed-copy) | Independent points in that layout |
| Distances between a tree and lamps | [Scan the space](#scan-displays-together) or [arrange it by hand](USER_GUIDE.md#arrange-a-space) | Positions and sizes in meters for that space only |

**Before scanning**, pause playback and stop external senders. Scans flash the lights in patterns. Choose a time when that won't disturb anyone. Open the Web UI over HTTPS on your phone and grant camera access. The browser decodes the video locally and sends light observations to the engine. Virtual lights have no physical signals for the camera to see.

## Choose the camera geometry

In **Maps & devices**, choose **Map** for a strand or **Edit → Map with camera** for a combined display. In **3D camera calibration**, choose a geometry before starting the scan. The selection applies to the whole target. With **Device default**, a group of strips uses Strip, a group of scannable areas uses Plane, and mixed or other strands use Tree. You can override the default for the way the lights are installed.

| Geometry | What to capture | What gets saved |
| --- | --- | --- |
| Tree | Walk around the tree with overlapping views. | The existing trunk alignment and cylindrical interpolation. |
| Strip | Follow the run from several angles. Include both ends of every strand. | The measured 3D path with straight interpolation across gaps of up to three pixels within one strand. |
| Plane | Capture each light from multiple angles, including sideways views. | A best-fit plane that preserves the tilt and spacing. Narrow or uneven depth estimates can cause rejection. |

For a **straight strip**, use the fixed-angle controls. A straight line alone gives a walking camera too little information to estimate depth reliably. One fixed view saves a flat projection. For depth, capture at least two distinct angles with overlapping views. Avoid looking straight along the strip. Keep the camera height, distance and zoom consistent. If the scanner flags an unseen H6176 roll, check for obstructions and [confirm the configured length](USER_GUIDE.md#connect-an-h6176-outdoor-strip) before rescanning.

**Refit last scan** solves the last live scan with the selected geometry and replaces the active map on success. The original observations remain available. A changed member order or wiring, incomplete coverage or a failed fit leaves the existing map in place. For a separate copy, download the scan and run `python -m scripts.replay_mapper scan.json --geometry strip --output strip.json`. Old scans without a recorded geometry use Tree for offline replay.

Editable area scans and Space placement have separate workflows below.

## Map a tree

1. For multiple strands, [combine them](USER_GUIDE.md#combine-strands) before scanning. In **Maps & devices → Devices**, choose **Inputs** beside each strand and set it to **Off (Manual)**. Leave power on.
2. Return to **Maps & devices**. For a single strand select **Map**. For a combined tree select **Edit → Map with camera**. Check the target in the top bar. A joint scan belongs to the combined display.
3. Choose **Scan lights in 3D**. Keep the tree in frame and walk slowly around it. Pause at each viewpoint. The same lights should stay visible as you move. White means the camera is reading, blue means it has seen a light once and green means it has located the light in 3D.
4. When **Done** becomes available, look for gaps before finishing. Move to another angle if a section still has many blue points. Tap **Done** to solve and save. If the solver rejects the scan, the previous map stays active.
5. Inspect **Current 3D LED Map** from the front, side and top. Try **Rings** to check height and **Spin** to check the wrap. Restore the [live input setting](USER_GUIDE.md#choose-a-live-input) you want on each strand.

The live counter counts independently controlled lights decoded from at least two views before filtering. An H6870 has [243 addresses for 250 LEDs](PROTOCOL.md#datagram-size-and-pixel-mapping). A pair that always lights together counts once.

### Read the scan results

| Indicator | What it tells you |
| --- | --- |
| **2+ views** | The engine triangulated the LED, possibly with a later depth repair. |
| **1 view** | The engine estimated depth from neighboring lights. |
| **Interpolated** | The engine filled in a gap along the strand. If many positions fall in this category, rescan from another side even if the reported error is small. |
| **Final error** | How far the saved positions project from the accepted observations, as a percentage of frame height. Half the observations fall at or below the median and 95% at or below p95. Older scans report the median before final adjustments. |
| **Depth repairs** | Nearby LEDs helped correct depth when camera angles were too similar. Move sideways between views. |
| **Unconfirmed readings skipped** | A corrected ID could not be verified in a neighboring burst. One light can have multiple skipped readings. Pause longer at each angle. |
| **Camera jump** or **Skipped views** | Tracking lost continuity. Move more slowly with overlapping views. The solver can omit isolated bad views. |
| **Positions protected** | The solver skipped adjustments to preserve observed positions. |

A large gap between viewpoints and a high final error can trigger a second solve. **Camera fit improved on second pass** means the second pass found a smoother path with lower error while retaining at least as many camera views and triangulated LEDs. It uses the same capture.

### Capture from fixed angles

Open **Advanced Settings & Classic Tripod Mode → Start Tripod Camera**. Start at 0°, hold still during **Capture Angle**, then move to the next indicated angle. Repeat from several sides and select **Solve & Save 3D Map**.

### Export or reset a map

- **Download .xmodel** exports an xLights model. **Download .json** exports the coordinates.
- **Download last scan** saves decoded observations and wiring for [offline replay](../CONTRIBUTING.md#replay-a-live-scan). Each strand or tree keeps one finished live scan with at least two usable views, even when the solver rejected it. Download it before finishing another scan. Cancelling keeps the previous scan. Older maps may contain only coordinates.
- **Clear Captures** clears tripod observations. **Revert to Cone Spiral** or **Restore driver layout** removes the saved map and last live scan. Export both first if you want to keep them.

## Scan ceiling lights

For [Hue lights](HUE.md#choose-individual-lights) at the same height, [combine the bulbs into one display](USER_GUIDE.md#build-a-display). An existing group works as it is. Pause playback and open Wavefront over HTTPS on your phone.

1. In **Maps & devices → Displays**, tap **Map** next to the group. Plane is selected for you.
2. Point the rear camera straight up. Fit every light in the frame, tap **Scan plane** and hold still. The bulbs flash in two or more patterns.
3. Wavefront stops automatically and shows the saved top view. The top of the camera image becomes the front of the map. **Undo** restores the previous layout while the result is open.

The scan needs at least two individually controlled point lights. It estimates relative spacing from one camera angle, so tilting the phone distorts the map. It cannot measure ceiling height. If the scanner loses a light or the phone moves, it waits for two consistent readings of every light. Cancelling or timing out leaves the map unchanged. For lights that do not fit in one view, use [Edit](USER_GUIDE.md#choose-individual-pixels-or-make-a-fixed-copy).

## Place individual lights

In **Maps & devices → Devices**, choose **Map** beside a device with editable outputs, such as a single [Hue light](HUE.md). If offered a phone scan, choose **Adjust by hand**. To move a lamp relative to a tree, change the lamp's [position in the space](USER_GUIDE.md#arrange-a-space). A single point sits exactly at its space position.

1. Choose a light by name. Use **Next** to step through overlapping dots. A badge such as ×3 counts lights at that spot.
2. Tap the grid to place the light or drag an existing dot. The top is the back of the display. Use the height slider, or enter X and Y from −1 to 1 and Z from 0 to 1.
3. Switch to **3D preview** and drag to rotate. The selected light is gold. Choose **Save positions** to commit or **Discard edits** to return to the last saved layout.
4. Restart any manual display or space playback to pick up the change. Effects running directly on the device pick up edits immediately. **Restore defaults** clears the local override after confirmation. These changes leave the vendor configuration and external RGB order intact.

**Identify** briefly turns one channel white and the others on that device black. Pause playback first. After about 1.2 seconds the engine restores its last known state unless another command takes over. Opening the editor or dragging points only changes the preview.

If another editor saved first, discard your draft to reload the layout. If the set of outputs changed, the engine uses the driver defaults and retains the incompatible file until you explicitly reset it.

## Scan an area with your phone

This option appears for a single editable area device with 8–128 channels. Each channel is one point, even if it lights a whole strip. For a group of Hue bulbs, [scan a ceiling](#scan-ceiling-lights), use the [display editor](USER_GUIDE.md#choose-individual-pixels-or-make-a-fixed-copy) or a [space](#scan-displays-together).

1. Finish or discard any manual edits. In **Maps & devices → Devices**, choose **Map → Scan with phone**. Frame at least eight distinct lights at different heights and depths. Opening the camera leaves the lights alone.
2. Tap **Start light scan**. The area flashes red, green and blue for up to two minutes. Hold still for the first pattern, then walk slowly sideways with the phone level. Keep most lights in frame from multiple angles. Turning in place gives little depth information.
3. Choose **Review positions** once you have at least four usable views and enough depth. This stops the patterns. Unresolved channels keep their previous positions. Use **Next** to check and adjust each one.
4. **Save positions** applies the draft. **Discard edits** keeps the previous layout. **Download scan** exports observations for [offline replay](../CONTRIBUTING.md#replay-a-live-scan).

Leaving the page stops an active scan. The engine tries to restore its last known light state. Reflections, flat rows and hidden bulbs can make positions hard to resolve. Use [manual placement](#place-individual-lights) to fill any gaps.

## Scan displays together

A space scan measures distances between upright displays. Each must already have a usable local layout. Check any fixed copies of a tree because they keep the geometry they originally copied.

Use 8–900 independently controlled channels across the space. You need at least eight well-observed lights at different heights and depths. A single bulb can be placed as a point. Each larger display needs at least four distinct positions. If all your lamps are single points, or you cannot see enough lights together, [arrange the space manually](USER_GUIDE.md#arrange-a-space).

1. [Save a space](USER_GUIDE.md#arrange-a-space) that includes every output on each participating device. In **Maps & devices → Spaces**, choose **Scan** beside it. Follow any prompt to finish an individual map first.
2. Pick a tall reference display. Measure vertically from its **lowest light to its highest light** and enter that distance in meters. Its bottom center becomes the origin. This measurement determines the scale of the whole space.
3. Tap **Open camera**, frame the displays together and tap **Start light scan**. All members flash red, green and blue for up to two minutes. Walk slowly sideways with the phone level. Show the top and bottom of the reference, and keep at least four lights on each larger display visible in overlapping views.
4. Choose **Review placements**. Rotate the preview and compare the distances with the room. Median fit error measures agreement with each display's existing shape. Even a small error can accompany an incorrect reference height. **Download scan** exports observations.
5. **Save placements** updates only this space. Each display keeps its own map and channel order. **Discard** leaves the saved placements alone. For fine adjustments, choose **Arrange** beside the Space.

[Play on lights](USER_GUIDE.md#play-on-lights) · [How the coordinates work](SPATIAL.md#placement-in-a-space) · [Mapping problems](TROUBLESHOOTING.md#camera-access-or-mapping-fails)
