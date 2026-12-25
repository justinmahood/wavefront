# Use the lights

[Documentation](README.md) / Web UI

Open Wavefront through [Home Assistant](HOME_ASSISTANT.md) or the [standalone server](STANDALONE.md). If you're running the virtual demo, go straight to [your first effect](#control-a-display).

[Connect lights](#connect-an-h6870) · [Play effects](#control-a-display) · [Save a look](#save-a-look) · [Build a display](#build-a-display) · [Mapping](MAPPING.md) · [Arrange a space](#arrange-a-space) · [Music](#sync-a-display-or-space-to-music) · [External senders](#connect-an-external-sender)

## Install Wavefront as an app

Open Wavefront directly in a browser tab outside the Home Assistant sidebar. On the server computer, use [localhost](http://localhost:8099/). On a phone or another computer, use a [trusted HTTPS address](STANDALONE.md#connect-from-another-host) with WebSocket support. A plain HTTP address on your LAN won't meet the [browser install requirements](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable).

- **Chrome or Edge** — Choose **Install Wavefront** in **Maps & devices** when available. In the earlier Home client, look under **Setup**. You can also use the browser's install menu.
- **Safari on iPhone or iPad** — Choose **Share → Add to Home Screen**, enable [Open as Web App](https://support.apple.com/guide/iphone/open-as-web-app-iphea86e5236/ios) if shown, then tap **Add**.

The app opens the server's default Control page in its own window. Keep the server running to control lights. If the app opens offline, reconnect and choose **Try again**. Wavefront never queues offline commands.

## Find your way around

Wavefront opens **Control**. Tap the name at the top or use the desktop list to choose a display or Space. Look under **Other displays & devices** for individual members. Changing the selection or switching tabs leaves playback alone.

| What you want to do | Where to go |
| --- | --- |
| Change the lights now | **Control → Effects**. Choosing an effect starts it immediately. |
| Decide how a speaker controls the lights | **Control → Music effects**. Changes apply to the current song if the destination is playing and to future music. |
| Try an effect privately | **Library**. Only **Use on** sends your draft to the named lights. |
| Add lights, edit a map or set up Music Assistant | **Maps & devices**. Check the device name in each tool. Returning to Control restores your original selection. |

Copy the current `/next?target=…` address to bookmark your selection. The earlier Home client is at `/home` and the advanced console at `/advanced`. Older `/?target=…` links still open the advanced console.

| You have | Wavefront calls it | Example |
| --- | --- | --- |
| One connection to a light or controller | A **device** | A single Hue bulb, virtual strand or H6870 |
| Lights you want to treat as one object | A **display** | A Govee strand and two Hue lamps mapped together as **Bookcase** |
| Displays you want to coordinate | A **space** | **Living room**, with the bookcase and other displays placed in meters |

Each device gets a display automatically. A **virtual display** is a layout you define in software. It can control real lights from several manufacturers. A **Virtual RGB device** simulates lights for testing.

An automatic display shares its device’s name. In **Maps & devices → Displays**, choose **Edit** beside a single device, change its name and choose **Save**. Use **Map** to change light positions. If the device belongs to a combined display, open **Devices → Details** to rename the device separately.

## Connect your lights

If you have a Hue Bridge, [pair it and select lamps](HUE.md). For a strand or virtual tree, use the device form below.

### Connect an H6870

1. Enable **LAN Control** for the strand in Govee Home. Stop other controllers sending it commands. If the strand already appears in Wavefront, skip to step 3.
2. Open **Maps & devices → Add lights**. If you see the Hue picker, select **Other devices**. Use **Discover devices** (or **Discover LAN**) in the top bar. To add by IP, choose **H6870 LAN** under **Add a device**, enter the strand's IPv4 address and select **Add Device**.
3. Return to **Control**. Select the strand by name, turn it on and lower the brightness. Under **Effects → Solid color**, choose a swatch. The whole strand should match.
4. For white light, adjust the **White** slider under **Solid color** between 2000 and 9000 K. If another source takes over, [switch the strand to manual](#choose-a-live-input) while testing.

[Strand missing or unavailable?](TROUBLESHOOTING.md#a-strand-is-missing-or-unavailable)

### Connect an H6176 outdoor strip

1. Enable **LAN Control** in Govee Home. Open **Maps & devices → Add lights** and choose **Other devices** if the Hue picker appears. Use **Discover devices** for a full three-roll kit. Discovery assumes 60 addressable pixels because the controller cannot report the number of attached rolls.
2. For a shorter strip, choose **H6176 outdoor strip** under **Add a device** before discovery. Enter its IPv4 address and the number of 10 m rolls. Leave **Smooth transitions** off for crisp frames and select **Add Device**. If the device is already registered, use the same IP in the [standalone configuration](STANDALONE.md#connect-an-h6176-outdoor-strip) or [Home Assistant app options](../addon_wavefront/DOCS.md#h6176-outdoor-strip) and restart. Check display bindings and rescan after a length change.
3. In **Control**, try a solid color, then start a moving effect. Each group of nine LEDs acts as one pixel. Use 20 pixels per roll for DDP or Art-Net. Reversal applies only to attached rolls.

The strip uses LAN alone. Wavefront caps its rate at 30 FPS, scales brightness in the frame and restores the hardware level after release. When a scan sees no lights on a trailing roll, check for obstructions before changing the count. For a straight run, use [Strip geometry and fixed angles](MAPPING.md#choose-the-camera-geometry). Onboard scenes are unavailable.

### Add a virtual tree

Open **Maps & devices → Add lights**. If the Hue picker opens, choose **Other devices**. Select **Virtual RGB** under **Device type**. Set **Pixels** to **500**, enter a name and select **Add Device**. Return to **Control** and choose the new display. A virtual device supports 1–4096 RGB pixels, animations, Designer and spaces. It has no camera calibration, white temperature or onboard scenes.

### Other drivers

**Add a device** lists the drivers enabled by the host. For an [application driver](../apps/server/README.md#register-a-custom-driver), supply the stable device ID and options it requests. Options are stored in plain text. Keep credentials out of the form. With multiple discovery providers, **Scan selected driver** scans one and **Discover devices** scans all.

## Control a display

1. In **Control**, choose a display, turn it on and set the brightness. To preview an effect without changing the lights, [open Library](#save-a-look). For immediate playback, choose **Effects → Wave**. Tap the magnifying glass beside the effect list to search by name.
2. Change **Speed** or choose a palette. On a phone, tap **Adjust** to see the settings. Sliders send the change when you release them. **Facing angle** rotates directional effects without moving the saved points. Where available, this setting applies across effects on the selected display or Space.
3. Choose **Stop** to end the session. Closing the page leaves playback running. Reopen the same selection to adjust or stop it, even from another browser. If Wave is missing while a direct device stream is running, stop that stream first.

Check the name and current effect above the tabs, including for playback started from Home Assistant. **Virtual output** shows sampled frames for up to four virtual devices. **Saved layout** shows positions only, including for physical lights. Drag the map to rotate it.

When only some lights are on, **Turn on** powers the whole selection. The brightness slider sets a common level. **Undo** is available for some changes while the target and playback still match. If another session controls the lights, [review the owner](#play-on-lights) before switching.

### Save a look

1. Select a display or Space in **Control**. Open **Library** for your last draft or choose **Edit a copy** to start from the running animation. Each selection has its own draft in this tab.
2. Pick an effect and adjust its speed and palette. Rotate or pause the four-second preview. The lights keep playing their current effect.
3. Under **Save on this browser**, enter a name and choose **Save**. Open **Library → Saved looks** to load it again. Choose **Use on** when you want to play the draft on the named lights.

To make a palette, open the color strip. Start with the custom swatches, or select a named palette and choose **Copy selected** to edit its colors. Edit up to 15 swatches, reorder them with the arrows and choose **Use custom palette**. Some effects and presets have fixed colors.

For a layered effect you can share, [save a Designer preset](PRESETS.md#try-a-starter-template) on the engine. Stream presets appear in **Library → Saved looks** and under **Designer** in effect search. To save a response to a speaker, use [Music effects](#choose-lights-from-music-assistant).

### Try a scene and a stream

On an H6870, open **Control → Effects** and choose **Classic Christmas** from the onboard scene list under **Solid color**. The animation runs on the controller. Open **Onboard scenes** to customize a scene such as **Christmas Stripe B**.

Search for **Double Helix** in **Control → Effects** and select it to have the engine send continuous RGB frames. **Speed** changes the motion. **Control → Stream settings → Stream FPS** changes frame delivery. Start at 30 FPS and lower it if playback stutters.

When you stop a Wavefront animation, the engine tries to restore each light’s previous setting. If you dim during playback, the new level stays with the light. On an assembly with a saved solid color or white temperature, **Recall saved color and brightness** applies it to the whole display. If settings fail to save, choose **Retry save** to try again without repeating the light command.

### Light a roofline

Select your strip in **Control**, then open **Library** and search for **Roofline**. Try the **Default** palette at **50%** speed for a full cycle in the four-second preview. Choose **Use on** to start the lights.

| Effect | What to watch for |
| --- | --- |
| **Eave Lanterns** | Pools of warm light stay evenly spaced along the eaves. Each lantern slowly brightens and dims in turn. |
| **Gable Cascade** | An icy blue wave splits at each mapped peak and runs down both sides. A smaller wave follows. Without a clear peak, the waves start at the middle of the strip. |
| **Peppermint** | Broad red and cream bands with a thin red stripe slide along the trim. |
| **Velvet Sky** | Teal and violet fade into each other behind scattered silver glints. |

All four work on an unmapped [H6176](#connect-an-h6176-outdoor-strip) with one, two or three rolls. For multiple or off-center peaks, [map the strip](MAPPING.md#choose-the-camera-geometry) so Gable Cascade can follow the roof. The other three follow the order of the lights, including around corners.

### Try the tree effects

Choose a [virtual tree](#add-a-virtual-tree) or [mapped tree](MAPPING.md#map-a-tree), then open **Library**. Tap the magnifying glass and look under **Spatial**. Start with the **Default** palette and **50%** speed to see a full cycle in the four-second preview.

| Effect | What to watch for |
| --- | --- |
| **Collider** | Blue and orange waves twist in from the ends. At impact, sparks shoot past the waves as they trade places. |
| **Starfall** | Gold spirals race to the tip. Stars spill down the branches, bounce at the base and leave colored lights glowing until the next launch. |
| **Kaleidoscope** | Pink and turquoise diamonds fold around the tree. White highlights dart along their edges. |

The preview runs at 15 FPS. Choose **Use on** to play the effect. On an H6870, try 40 or 50 FPS under **Control → Stream settings** if your network can keep up. Leave **Speed** unchanged to compare the same motion at different frame rates.

## Build a display

To mix a strand and individual bulbs, follow [Combine Govee and Hue](#combine-govee-and-hue). For a group of strands or a row of bulbs, use the shortcuts below.

Choose **Maps & devices → New display**. Name it, tap at least two devices in order and select **Save display**. Tap a device again to remove it before saving. Open the picker in **Control** to select the result. Its individual devices remain available under **Other displays & devices**.

- **Strands** form an assembly. The tree follows the current strand layouts or a joint camera scan. Use **Maps & devices → Displays → Edit** to rename it while keeping the scan, music pairing and space memberships.
- **Single bulbs** form a fixed layout. They start in a row from left to right in tap order. Use **Maps & devices → Displays → Edit** to change their points. A fixed layout keeps its own positions even when the original maps change.

Home Assistant enables a light, speed and palette for each primary display and standalone device. You can [enable individual members, alternate layouts and saved space lights](HOME_ASSISTANT.md#enable-optional-controls). Use Wavefront for partial layouts and space playback.

### Combine Govee and Hue

[Connect an H6870](#connect-an-h6870) and [add two Hue color lamps](HUE.md#choose-individual-lights) to the same engine. Leave **Combine into one display** unchecked in the Hue picker. Turn on the lights and test a solid color on each. The two arrangements below can coexist.

**Make one virtual display called Bookcase**

1. Open **Maps & devices → Choose individual pixels**. Select **New display**, name it **Bookcase** and choose **Point cloud**.
2. Under **Source device or display**, select the Govee strand and tap **Add available**. Repeat for each Hue lamp. With all three sources available you should see **252 selected**. If an output is greyed out, it already belongs to another [fixed layout](#choose-individual-pixels-or-make-a-fixed-copy).
3. Check the strand’s shape in the preview. The editor copies its current map, which defaults to a cone. Under **Display order**, edit the points to match the shelves. For a strand spanning X = −1 to 1, set **Left / right · X** to −1.2 for the left lamp and 1.2 for the right. Adjust **Height · Z** as needed. These coordinates are relative to the display.
4. Choose **Save display**. In **Control**, select **Bookcase**. Open **Library**, choose **Wave** and check the direction in the preview. Choose **Use on Bookcase**. Stop the effect before trying the next arrangement.

**Keep three displays in a space called Living room**

1. Choose **Maps & devices → New Space**. Select the strand and the two lamps individually, expanding **More displays** if needed. Leave **Bookcase** out of this selection because it uses the same lights.
2. Under **Move**, put the strand at the center and set **Right** to −1.5 m and 1.5 m for the two lamps. Set **Front** and **Height** to match the room. [Adjust the strand’s size](#arrange-a-space) if needed.
3. Choose **Wave** at 1 m/s and **Play preview**. The color at the left lamp reaches the right lamp three seconds later. Name the space **Living room** and tap **Save space**.

Choose either arrangement by name in **Control**. The fixed **Bookcase** layout keeps a copy of the strand’s positions. The separate strand in **Living room** follows changes to its original map. To coordinate **Bookcase** with other lights, include it once in a new space alongside displays that use different outputs.

### Combine strands

Open **Maps & devices → Drivers, order & diagnostics → Registered Strands & Segment Order**. Check each strand's direction and set **Turns** to the number of wraps on the tree. Use **Top-Down** for a strand wound from the top, or **Reverse** to flip the pixel order. Save the changes and test a moving effect. Use **Facing angle** in **Control** to turn a directional effect.

In **Maps & devices → New display**, name the tree and tap each strand in order. Choose a layout and tap **Save display**. For side-by-side strands, **Adjust positions** lets you override their automatic spacing. To clear those adjustments, tap **Restore automatic positions** and save.

| Arrangement | Use it for |
| --- | --- |
| Wrapped around one tree | Multiple strands covering the same tree |
| Stacked bottom to top | Strands covering successive sections from bottom to top |
| Side by side | Adjacent trees that should share one animation |
| Camera scan | Strands you have scanned together from the same viewpoints |

Changing the layout leaves the [external pixel order](#connect-an-external-sender) unchanged. A joint scan depends on the exact strand order. Before reordering a scanned tree, choose another layout. Save the new order and scan again.

### Choose individual pixels or make a fixed copy

In **Maps & devices**, tap **Edit** beside a saved bulb display to open its points in **Display builder**. To start a new layout, tap **Choose individual pixels**. Previewing a display leaves the physical lights alone.

1. Choose **New display** and name it. Pick **Single light** for a bulb, **Ordered strip** for a path or **Point cloud** for a tree or cluster of lights.
2. Select a **Source device or display**. Check the lights you want or choose **Add available**. Switch sources to add lights from another device. A greyed-out light belongs to the display named beside it.
3. Choose a sample under **Display order**. Change its local coordinates or move it earlier or later in the path. Drag the preview to rotate. A multiplier beside a dot means several lights share its position.
4. Choose **Save display**, select an effect and press **Play preview**. The engine renders a four-second clip. **Spin** follows the angle around the center, **Rings** uses height and **Rainbow** follows output order.

To make an independent copy of a calibrated two-strand tree, choose the **tree display** as the source and select **Add available**. This copies the joint scan. Adding the strands separately uses their individual maps instead.

Fixed copies retain their positions when you change the original display. If a light disappears, use **Display order** to remove the missing output and add a replacement. Deleting a fixed copy leaves the original display and calibration intact. To play a complete display on its own, select it in **Control**. For a partial layout, [review the other pixels first](#play-on-lights).

## Arrange a space

Use a space when displays belong together for some effects and play independently the rest of the time. In **Maps & devices**, choose **New Space** or **Arrange** beside a saved Space. Placement edits change the preview.

1. Under **Choose displays**, select your tree and a porch lamp. For an existing Space, expand **Edit space**. Look under **More displays** for individual strands and alternative layouts. Choices that share lights with a selected display are disabled.
2. Choose **Wave** and tap **Play preview**. A four-second wave travels left to right. It starts at 1 m/s. Try 2 m/s to see it cross the same distance in half the time. Displays start in a row. Automatic positions can shift when you change the selection.
3. To arrange the scene, tap **Top view** and drag a numbered marker. For overlapping markers choose a display under **Move**. Positive X moves right, positive Y moves toward the front, and Z sets the height of the display’s base in meters. Switch to **3D** and drag to rotate the view.
4. For a strip or tree, expand **Orientation and size**. Set the meters per local unit along each axis. A tree whose scan runs from 0 to 1 in Z needs scale Z of 2.1 for a height of 2.1 meters. **Reset position** restores automatic placement, orientation and size for that display.
5. To keep an arrangement of two or more displays, enter a name and tap **Save space**. Select it again by name to reopen it. **Edit space** opens its membership controls. Choose **Save changes** after editing an existing Space. **Discard edits** restores the saved arrangement. Deleting a space leaves all its displays available.

Each space stores its own placements. A display can belong to several spaces. If a display goes missing, remove it from the selection or repair it in **Displays**. If another browser has edited the shared catalog, reload before saving again. Return to **Control** and choose the saved space by name to play across it.

### Try it on the virtual tree

With the [virtual demo](STANDALONE.md#try-a-virtual-tree) running, [add a second virtual device](#add-a-virtual-tree) named **Porch lamp** with **1** pixel. Choose **Maps & devices → New Space** and include **Living room tree** and **Porch lamp**. Under **Move**, select each display and enter its position in meters.

| Display | Right | Front | Height |
| --- | ---: | ---: | ---: |
| Living room tree | 0 | 0 | 0 |
| Porch lamp | 2 | 0 | 1 |

Save the space as **Porch**. Select **Wave** at 1 m/s and press **Play preview**. A wave that crosses the center of the tree reaches the lamp two seconds later. Double the speed and replay to see the delay shrink to one second.

## Play on lights

For independent animations, play an effect on the tree in **Control**, switch to a different display and start another effect. Switch back to adjust or stop the tree alone. If a Space already controls the tree, choose **View Space** to edit the shared effect.

To switch from a shared effect to the tree alone, choose **Take over display**. To replace individual effects with one across a Space, choose **Take over Space**. Review the affected outputs and choose the replacement effect before confirming. This stops the listed sessions in full, including on any other members. If the new effect fails to start, the old sessions have already stopped. For a Music Assistant group, [take control of the destination](#choose-lights-from-music-assistant) instead.

For a temporary selection, open **Control → Playback & inputs** or **Maps & devices → Playback sessions & audio bindings**. Choose **New space** to clear the selection, select the displays and try **Play preview**. **Play on lights** starts the effect. **Stop live** releases that session. Editing a layout leaves existing sessions on their starting layout. Stop and restart to use new positions.

**Partial selections** cannot start playback from **Control → Effects**. In **Control → Playback & inputs**, you can explicitly allow the remaining pixels on a strand to go dark. This reserves the entire strand for that session. Individually registered Hue lights count as separate devices.

Closing the browser leaves the effect running. An external input can temporarily interrupt some or all devices. A still-active effect resumes at its current time when the other controller releases the lights. A new solid color or power-off can end direct playback. Wavefront tries to restore previous settings on the devices it still controls. See [Hue restoration limits](HUE.md#behavior-and-limits).

### Check whether displays are in sync

Select a saved Space in **Control** and choose **Effects → Sync Beat**. In search, it’s under **Timing test**. For a one-time check, open **Playback & inputs → New space**. Under **Choose displays**, select the lights to compare. Choose **Effects → Sync Beat** and press **Play on lights**. You can preview the beat first without saving a Space.

Watch the leading edge of each pulse. All selected lights should come on together for a quarter second, once a second. Each group of four starts with cyan followed by three white beats. The pattern uses fixed timing and colors, independent of the previous effect, map and audio. Use one playback session for all the lights. Starting each display separately gives each its own clock.

The test shows timing differences at the hardware. It does not measure latency or correct it. Stop the session when finished.

## Map your lights

### Map a tree

Open **Maps & devices**. Choose **Map** for one strand or **Edit → Map with camera** for a combined tree. [Choose Tree, Strip or Plane](MAPPING.md#choose-the-camera-geometry) to match the installation or refit the last live scan. The [tree walkthrough](MAPPING.md#map-a-tree) covers the flashing patterns, scan results, fixed camera angles and xLights export.

### Place individual lights

In **Maps & devices**, choose **Map** for [editable positions](MAPPING.md#place-individual-lights). Choose **Edit** for the points in a [fixed display](#choose-individual-pixels-or-make-a-fixed-copy).

### Scan an area with your phone

If an editable device offers **Scan with phone**, [scan its channels](MAPPING.md#scan-an-area-with-your-phone) and review the draft before saving.

### Scan displays together

In **Maps & devices → Spaces**, choose **Scan** to [measure distances between displays](MAPPING.md#scan-displays-together). Have the height of a reference display ready, measured from its lowest light to its highest.

## Sync a display or space to music

To try a visualizer with a sample beat, open **Control → Playback & inputs → Music** and choose **Play preview**. To have a speaker take over the lights automatically, set up a Music Assistant destination through Sendspin. Check the [Home Assistant app settings](../addon_wavefront/DOCS.md#sendspin) or [enable Sendspin on the standalone server](STANDALONE.md#enable-only-the-inputs-you-use).

### Choose lights from Music Assistant

1. Open **Maps & devices → Music Assistant destinations & pairing**. You can also choose **Destination settings** in **Control → Music effects**. Expand the display or saved Space you want to follow a speaker. For a two-strand tree, choose the combined tree.
2. If needed, expand **Hidden displays and devices**. Check **Show in Music Assistant**, choose a music effect such as **Bass Pulse** and tap **Save**.
3. If a device blocks input, choose **Allow displays & spaces** for that device. This changes its [live input setting](#choose-a-live-input) for all selections. Turn the lights on.
4. In Music Assistant, link the destination to a speaker or playback group. If pairing is required, use **Show pairing token** on that destination. Keep tokens private.
5. Start music on that speaker. Look for **Playing** beside the destination. Pausing or stopping the group releases the lights. An interrupted animation resumes at its current time if it is still running.

A Space takes priority over its member displays. Automatic music needs every output on each participating device. Renaming a destination keeps its pairing. Hiding it disconnects the client and keeps its settings and identity.

### Adjust the response to music

In **Control**, select the destination and open **Music effects**. If that destination already controls the lights through Music Assistant, this tab opens first. Switching tabs keeps your place in each list. Starting or stopping music leaves the selected tab alone.

- Choose a visualizer such as **3D Spectrum** or **Album Pulse**. The picker lists audio-reactive effects. An older saved choice such as **Rings** can still run until you replace it. You can save preferences even while the destination is hidden or Sendspin is disabled.
- For **Bass Pulse** in a Space, choose **Pulse from** and set the speed. At 3 m/s, a lamp three meters from the origin lights up one second after the beat.
- Where available, raise **Sensitivity** above 100% to bring out quieter sounds or increase **Smoothing** to slow the fade between beats. These [settings](API.md#target-tuning) apply across effects on this display or Space. A Space keeps its own settings independently of its members.

| What you want | What to choose |
| --- | --- |
| Stay linked but stop responding to this destination | **Music effects → Ignore music** releases the lights, even mid-song. Select a visualizer to respond again. A Space can still control a member that ignores its own music. |
| Leave the playing group | **Take control** on the owning display or Space. Wavefront releases the lights locally and asks Music Assistant to remove just that destination. If departure is unconfirmed, check the group in Music Assistant. |
| Remove the destination from Music Assistant | Clear **Show in Music Assistant** in destination settings and save. |

### Take control from a one-way sender

For automatic WLED AudioSync or the whole-engine Sendspin connection, choose **Take control** on the display or device that is following the feed. Wavefront ignores the feed there until it ends or sends no updates for 2.5 seconds. A quiet passage still counts as playback if updates keep arriving. A visualizer you start yourself can still use that audio.

For DDP or Art-Net, choose the individual device receiving pixels. The sender must stop sending to that device for three seconds before it can take over again. Other strands can keep playing. Neither action changes your saved Live Sync settings.

### Use the original whole-engine connection

The original **Christmas Tree Lights** client remains available for existing links, visualizers and speech. [Pair that client](../addon_wavefront/DOCS.md#sendspin) and choose **Sendspin (Clock + Art)** on each participating device.

### Choose an audio input for direct playback

Open **Control → Playback & inputs**, choose displays or a space and tap **Music**. Under **Audio input**, pick an available feed such as Sendspin or WLED AudioSync. **Play preview** uses a synthetic 120 BPM beat. **Sync lights** starts listening. If the status says **Waiting for Sendspin**, play music through the linked speaker.

You can change the input while the visualizer is playing. Other displays keep their own input. For a saved Designer preset under **Effects**, choose a feed to drive its audio controls, or **No audio** to run it on its own. These direct choices work with automatic Live Sync switched off.

For visualizers that require audio, pausing releases the lights but leaves the selection ready for the next track. **Stop sync** ends the shared effect, even while paused. Devices with automatic sync enabled can still react independently.

## Choose a live input

Choose **Inputs** beside a device under **Maps & devices → Devices**, or select it in **Control** and open **Live inputs**. Check the name in the top bar before changing **Music & External Sync**. Home Assistant calls this **Live Sync Priority**.

| Mode | What can take over automatically |
| --- | --- |
| **Off (Manual)** | No automatic inputs. Explicit commands, including Virtual WLED JSON writes, still work. |
| **Displays & spaces only** | Targeted Sendspin and manually armed Sendspin selections |
| **Sendspin (Clock + Art)** | Sendspin first, then DDP or Art-Net, then WLED AudioSync |
| **WLED Sync / DDP** | DDP or Art-Net first, then WLED AudioSync |

An assembly's setting applies to its own music. To block automatic inputs on a strand, set the strand itself to manual. Stop competing senders and allow a few seconds for release. See [how the engine selects a source](ARCHITECTURE.md#live-input-priority).

## Connect an external sender

Enable the [standalone inputs](STANDALONE.md#enable-only-the-inputs-you-use) or check the [app ports](../addon_wavefront/DOCS.md#network-ports). On each participating device, choose **WLED Sync / DDP** for automatic inputs. Point the sender at the **engine host** on your trusted LAN.

| Sender | Default destination | Format |
| --- | --- | --- |
| DDP, including xLights | UDP 4048 | RGB, 3 bytes per logical pixel. One H6870 uses 750 bytes. |
| Art-Net | UDP 6454 | ArtDMX starting at universe 0, 510 channels per universe. One H6870 uses 510 channels in universe 0 and 240 in universe 1. |
| WLED AudioSync | UDP 11988 | AudioReactive V2 data for the engine's music visualizer |
| Virtual WLED client | HTTP port 80 or the engine port | Read `/json/info` or send commands to `/json/state`. The engine emulates a WLED controller. |

For DDP and Art-Net, follow **Maps & devices → Drivers, order & diagnostics → Registered Strands & Segment Order**. A 37-pixel virtual strand followed by one H6870 uses zero-based pixels 0–36 and 37–286. For an H6176, allocate 20 pixels per connected roll. The engine handles the H6870's [shared addresses](PROTOCOL.md#datagram-size-and-pixel-mapping). Recheck the sender's ranges after reordering devices.

[Back to documentation](README.md) · [Troubleshooting](TROUBLESHOOTING.md)
