# Wavefront

The app runs the engine and Web UI on your Home Assistant host. Use one engine for all the lights you want to coordinate. The [HACS integration](https://github.com/justinmahood/wavefront/blob/main/docs/HOME_ASSISTANT.md#install-the-integration) adds entities and actions and is optional.

**Moving from Wavefront Engine or Govee H6870 Local?** [Transfer your data before the first start](https://github.com/justinmahood/wavefront/blob/main/docs/HOME_ASSISTANT.md#move-the-app-data). The new `wavefront` app has separate storage. Stop the old app and keep its backup for rollback.

1. Review the [network ports](#network-ports). Keep the app on a trusted LAN. The direct API accepts commands without a login.
2. Select **Start → Open Web UI**. Enable **Show in sidebar** for quick access.
3. For an H6870, enable **LAN Control** in Govee Home. Open **Maps & devices → Add lights**, then **Discover devices** or enter the [strand IP](#static-devices-example). If the Hue picker opens, choose **Other devices**. You can also [add a virtual tree](#virtual-device).
4. Return to **Control**. Select the display, turn it on and choose **Effects → Wave**. Playback starts immediately. For [camera mapping](https://github.com/justinmahood/wavefront/blob/main/docs/MAPPING.md), use an HTTPS Home Assistant URL on your phone and set each strand to **Off (Manual)** under **Control → Live inputs** while scanning.

For automations, install the integration through HACS, restart Home Assistant Core and add **Wavefront** under **Settings → Devices & services**. Use `http://localhost:8099` for this app on the same host or the engine's LAN address and port for a remote install. [Review upgrade notes](https://github.com/justinmahood/wavefront/blob/main/docs/HOME_ASSISTANT.md#upgrading-an-existing-installation) before replacing an existing installation.

## App updates

Update from this app’s page in Home Assistant. Beta installations also receive final releases. Before changing channels, follow the [offline migration guide](https://github.com/justinmahood/wavefront/blob/main/docs/HOME_ASSISTANT.md#beta-releases-and-changing-channels) to keep private app data. The optional integration updates separately through HACS.

## Philips Hue

[Pair your Hue Bridge](https://github.com/justinmahood/wavefront/blob/main/docs/HUE.md#home-assistant-app) once, then select **Maps & devices → Add lights** to choose bulbs and strips by name. Keep keys out of the options below. Upgrades retain your pairing and retire old area registrations. Choose your individual lights again in **Maps & devices**.

## Configuration Options

Set these options on the app's **Configuration** tab.

| Option | Type | Default | Description |
| --- | --- | --- | --- |
| `api_port` | port | `8099` | HTTP/WebSocket API. Keep 8099 for **Open Web UI** because Ingress uses a fixed port. |
| `ddp_port` | int (`0..65535`) | `4048` | DDP pixel receiver UDP port (`0` to disable). |
| `artnet_port` | int (`0..65535`) | `6454` | Art-Net DMX/pixel receiver UDP port (`0` to disable). |
| `default_fps` | int (`5..50`) | `30` | Default real-time streaming frame rate for new strands. |
| `max_fps` | int (`10..50`) | `50` | Cap on the frame rate sent to the strand. The H6176 driver also caps output at 30 FPS. |
| `auto_discover` | bool | `true` | Run LAN UDP discovery (`4001/4002`) at startup. |
| `builtin_drivers` | list | `[h6870, h6176, virtual]` | Enable these device types for startup, registration and discovery. |
| `sendspin_enabled` | bool | `true` | Enable the Music Assistant Sendspin visualizer client. |
| `sendspin_url` | string | `ws://localhost:8927/sendspin` | Music Assistant Sendspin WebSocket URL. |
| `sendspin_name` | string | `Christmas Tree Lights` | Display name shown in Music Assistant when paired. |
| `sendspin_latency_ms` | int (`-500..2000`) | `0` | Initial clock offset in milliseconds to align light flashes with room speakers. |
| `wled_enabled` | bool | `true` | Enable Virtual WLED HTTP JSON API (`:80/json`) and AudioSync V2 receiver. |
| `wled_port` | int (`0..65535`) | `80` | Dedicated Virtual WLED HTTP port (`0` shares `api_port`). |
| `wled_mdns` | bool | `true` | Advertise the Virtual WLED service over mDNS for compatible clients. |
| `wled_audiosync_port` | int (`0..65535`) | `11988` | WLED AudioReactive V2 UDP port (`0` to disable). |
| `devices` | list | `[]` | Optional list of devices to load at startup. |

### H6176 outdoor strip

Enable LAN Control and include `h6176` in `builtin_drivers`. **Discover devices** adds the full 60-pixel kit. For one or two rolls, set the connected length under `devices` and restart. The IP should match the saved device. Each roll has 20 independently controlled groups.

```yaml
devices:
  - driver: h6176
    ip: "192.0.2.8"
    rolls: 1
    gradient: false
```

### Virtual device

Choose **Maps & devices → Add lights → Virtual RGB**, enter a pixel count and choose **Add Device**. Select the virtual device in **Control** to see its output. To configure it here instead, supply a stable lowercase ID and 1–4096 pixels. Omit the IP address. Set `auto_discover: false` to skip startup discovery. Set `builtin_drivers: [virtual]` to disable both Govee drivers. If a saved or configured device needs a disabled driver, startup stops and preserves the inventory. Re-enable that driver to resume.

```yaml
devices:
  - driver: virtual
    device_id: demo
    pixel_count: 37
    name: Desk
```

### Static devices example

An entry with only an IP defaults to H6870. For an H6176, [specify its driver and roll count](#h6176-outdoor-strip). Use a static IP if discovery misses your strand. Set `auto_discover: false` to skip startup discovery. Status replies still use UDP `4002`. Check for other processes using that port if the strand stays unavailable.

```yaml
devices:
  - ip: 192.168.1.50
    name: Christmas Tree
    reverse: false
    turns: 11.0
    top_down: false
```

## Network Ports

The app uses host networking. Keep these ports on a trusted LAN. The engine's direct HTTP and WebSocket listeners have no built-in authentication.

| Port | Protocol | Purpose |
| --- | --- | --- |
| `8099` | TCP | Web UI (Ingress) and REST / WebSocket API for the HACS integration |
| `80` | TCP | Virtual WLED HTTP JSON API (configurable via `wled_port`) |
| `4001` / `4002` / `4003` | UDP | Govee LAN discovery and device control (`razer` / `ptReal`) |
| `4048` | UDP | DDP pixel streaming receiver |
| `6454` | UDP | Art-Net pixel streaming receiver |
| `11988` | UDP | WLED AudioSync V2 multicast/unicast receiver |
| `8927` | TCP (outbound WS) | Music Assistant Sendspin server connection |

If another service on your host already occupies TCP port `80`, set `wled_port: 0` (the WLED JSON routes remain available on port `8099`) or pick an alternate port.

## Music Assistant and external sync

In **Maps & devices → Devices**, choose **Inputs** beside each strand and select a mode under **Music & External Sync**. Home Assistant calls this setting **Live Sync Priority**. These modes govern automatic inputs. Direct effects can bind an audio feed independently. When an external session controls the lights, choose **Take control** on its exact display, device or space before changing color or starting another effect.

| Mode | Behavior |
| --- | --- |
| **Off (Manual)** | Blocks automatic takeover by Sendspin, DDP, Art-Net, and WLED AudioSync. |
| **Displays & spaces only** | Allows targeted Sendspin and manually armed selections. Blocks automatic whole-engine music and external pixel and AudioSync streams. |
| **Sendspin (Clock + Art)** | Gives Sendspin priority. DDP, Art-Net, and WLED AudioSync can drive the strand when higher-priority sources are idle. |
| **WLED Sync / DDP** | Blocks automatic Sendspin takeover. DDP and Art-Net take priority over WLED AudioSync. |

### Sendspin

For a display or space, open **Maps & devices → Music Assistant destinations & pairing**, expand its name, check **Show in Music Assistant** and save. Use **Show pairing token** if prompted. Link the destination to a speaker in Music Assistant. Each has its own pairing, identity and effect. See [music setup](https://github.com/justinmahood/wavefront/blob/main/docs/USER_GUIDE.md#sync-a-display-or-space-to-music).

In **Control → Music effects**, choose how that destination responds. **Ignore music** releases its lights while keeping it linked. Select a visualizer to respond again, even if the song is still playing.

Taking control of a named destination asks Music Assistant to remove just that display or space from the group. An interrupted effect resumes if still active. In Home Assistant, use [`wavefront.take_control`](https://github.com/justinmahood/wavefront/blob/main/docs/HOME_ASSISTANT.md#actions) on one exact target. **Stop Effect** ends direct playback.

For the original whole-engine client, including Talking Tree, use the configured `sendspin_name`.

1. Open **Control → Live inputs**. Select **Sendspin (Clock + Art)** under **Music & External Sync** on each participating device.
2. Copy the `SP:...` token from that panel and paste it into Music Assistant. Keep the token private.
3. If needed, click **Reconnect** and group **Christmas Tree Lights** with your speakers. Use **Sync Offset** to adjust the timing.

If Music Assistant is on another host, set `sendspin_url` to `ws://<MA_HOST>:8927/sendspin`. The default URL uses the engine host's loopback address.

### WLED AudioSync, DDP, and Art-Net

If you already use the Home Assistant WLED integration, [save the existing MAC in `wled_identity.json` before upgrading](https://github.com/justinmahood/wavefront/blob/main/docs/ARCHITECTURE.md#virtual-wled) to keep your pairing.

Select **WLED Sync / DDP** and point your sender at the engine host and the appropriate port above. Compatible WLED clients can use mDNS discovery if `wled_mdns` is enabled. For DDP and Art-Net, use the RGB pixel ranges shown under **Maps & devices → Drivers, order & diagnostics → Registered Strands & Segment Order**. Each H6870 takes 250 pixels and the engine converts them to 243 controller addresses. Each H6176 takes 20 pixels per connected roll. Each virtual strand takes its configured pixel count. A 37-pixel virtual strand followed by an H6870 uses pixels 0–36 and 37–286 respectively.
