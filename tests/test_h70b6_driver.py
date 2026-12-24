"""Offline curtain tests using the production grid, codecs, discovery and playback path."""

import asyncio
from pathlib import Path
import struct
import tempfile
import threading
import unittest
from unittest.mock import Mock, call, patch
import zlib

from wavefront.devices import StreamUnavailableError
from wavefront.engine import DeviceManager, EngineConfig, EngineRuntime
from wavefront.engine.builtin_drivers import _reply_lock
from wavefront.engine.registration import plan_inventory
from wavefront.outputs import H70B6Driver
from wavefront.protocol import (
    GoveeDevice, GoveeLanClient, H70B6BleTransport, NimbleGateway, curtain_mac, curtain_png, curtain_zones,
)


MAC = "CA:12:34:56:78:90"
ID = "66:0E:" + MAC
ADDRESS = bytes.fromhex("ca1234567890")
IP = "192.0.2.32"
ROW = {"driver": "h70b6", "ip": IP}
FRAME = [(x, y, 128) for y in range(32) for x in range(30)]


def client():
    result = Mock(spec=GoveeLanClient)
    result.get_status.return_value = {"onOff": 1, "brightness": 60, "colorTemInKelvin": 3000}
    result.get_razer_status.return_value = False
    return result


class TestGateway(unittest.TestCase):
    def setUp(self):
        self.gateway = NimbleGateway(ID)
        self.resolve = self.enterContext(patch("socket.gethostbyname", return_value="192.0.2.33"))
        self.udp = self.enterContext(patch("socket.socket")).return_value
        self.connect = self.enterContext(patch("socket.create_connection"))
        self.peer = self.connect.return_value.__enter__.return_value
        self.addCleanup(self.gateway.release)

    def test_identity_and_wrong_peer_before_power(self):
        self.assertEqual(curtain_mac(ID), ADDRESS)
        self.assertEqual(curtain_mac(MAC.lower()), ADDRESS)
        for bad in (None, "66:0E", "ff:" + MAC, "gg:" + ID, "not-a-device"):
            self.assertIsNone(curtain_mac(bad))
        lan = client()
        d = H70B6Driver(lan, transport=self.gateway)
        self.peer.recv.side_effect = [b"\0" * 10, b"", b"\1" * 10]
        for _ in range(3):
            with self.assertRaises(StreamUnavailableError):
                d.ensure_stream(100)
        self.resolve.assert_called_with("wf-ca1234567890.local")
        lan.set_power.assert_not_called()
        self.udp.sendto.assert_not_called()

    def test_datagrams_renew_and_release(self):
        self.peer.recv.side_effect = [b"\0", ADDRESS, b"\0\2\xce"]
        self.gateway.prepare(matrix=False)
        self.connect.assert_called_once_with(("192.0.2.33", 4051), timeout=2)
        self.peer.sendall.assert_called_once_with(bytes(5))
        rgb = bytes(range(18))
        renewed = threading.Event()
        self.udp.sendto.side_effect = lambda packet, _: renewed.set() if packet[1:3] == b"\2\0" else None
        self.gateway.write_zones(rgb)
        self.assertTrue(renewed.wait(2))
        self.gateway.release()
        dest = ("192.0.2.33", 4050)
        self.assertEqual(self.udp.sendto.call_args_list[:2], [
            call(b"\1\1\0" + rgb, dest), call(b"\1\2\0" + rgb, dest),
        ])
        self.udp.sendto.assert_called_with(b"\0", dest)
        self.assertIsNone(self.gateway._worker)

    def test_canvas_requires_mtu_and_success(self):
        self.peer.recv.side_effect = [b"\0" + ADDRESS + struct.pack("<Hb", mtu, -54) for mtu in (247, 512)]
        with self.assertRaisesRegex(OSError, "512"):
            self.gateway.prepare(matrix=True)
        self.gateway.prepare(matrix=True)
        self.peer.recv.side_effect = [b"\4", b"\0"]
        png = curtain_png(FRAME)
        with self.assertRaises(OSError):
            self.gateway.upload_png(png)
        self.gateway.upload_png(png)
        self.peer.sendall.assert_called_with(struct.pack("<BI", 0x5e, len(png)) + png)
        self.udp.sendto.assert_not_called()


class TestCurtain(unittest.TestCase):
    def setUp(self):
        self.lan = client()
        self.ble = Mock(spec=H70B6BleTransport)
        self.driver = H70B6Driver(self.lan, transport=self.ble, reverse=True)
        self.addCleanup(self.driver.close)

    def test_full_grid_and_six_bands(self):
        d = self.driver
        c = d.capabilities
        self.assertEqual((d.pixel_count, c.calibration_pixel_count, c.onboard_scenes), (960, 0, False))
        self.assertEqual(c.display_layout.kind, "area")
        self.assertEqual(c.display_layout.points[0], (-1, 0, 1))
        self.assertEqual(c.display_layout.points[-1], (1, 0, 0))
        self.assertEqual(d.max_fps, 30)
        self.assertEqual(d.read_status(), {"on": True, "brightness": 60, "kelvin": 3000})
        d.ensure_stream(60)
        d.ensure_stream(60)
        self.ble.prepare.assert_called_once_with(matrix=False)
        self.lan.set_brightness.assert_called_once_with(60)
        d.write_frame(FRAME)
        bands = bytes(v for x in (27, 22, 17, 12, 7, 2) for v in (x, 16, 128))
        self.ble.write_zones.assert_called_once_with(bands)
        with self.assertRaises(ValueError):
            d.write_frame(FRAME[:-1])
        with patch("wavefront._govee_lan_base.time.sleep"):
            d.set_white(2800, brightness=50)
        self.ble.release.assert_called_once()
        self.lan.set_color.assert_called_once_with(0, 0, 0, kelvin=2800)
        self.lan.send_pt_real.assert_not_called()
        self.lan.razer_arm.assert_not_called()
        self.lan.get_razer_status.assert_not_called()
        self.lan.send_razer_raw.assert_not_called()
        self.lan.razer_colors.assert_not_called()
        with self.assertRaises(ValueError):
            d.write_frame(FRAME)
        d.close()
        with self.assertRaises(OSError):
            d.ensure_stream(100)

    def test_truecolor_grid_and_no_swap_after_failed_upload(self):
        d = H70B6Driver(self.lan, transport=self.ble, reverse=True, stream_mode="matrix_png")
        self.addCleanup(d.close)
        d.ensure_stream(75)
        self.ble.prepare.assert_called_once_with(matrix=True)
        self.ble.upload_png.side_effect = [TimeoutError(), None]
        with self.assertRaises(TimeoutError):
            d.write_frame(FRAME)
        self.lan.send_pt_real.assert_not_called()
        d.write_frame(FRAME)
        self.lan.send_pt_real.assert_called_once_with([bytes.fromhex("33050a200300") + bytes(13) + b"\x1f"])
        png, = self.ble.upload_png.call_args.args
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        pos = 8
        for kind in (b"IHDR", b"IDAT", b"IEND"):
            length = int.from_bytes(png[pos:pos+4], "big")
            self.assertEqual(png[pos+4:pos+8], kind)
            payload = png[pos+8:pos+8+length]
            pos += 12 + length
            self.assertEqual(int.from_bytes(png[pos-4:pos], "big"), zlib.crc32(kind + payload))
            if kind == b"IHDR":
                self.assertEqual(struct.unpack(">IIBBBBB", payload), (30, 32, 8, 2, 0, 0, 0))
            if kind == b"IDAT":
                raw = zlib.decompress(payload)
                self.assertEqual(len(raw), 91 * 32)
                self.assertEqual(raw[:4], bytes([0, 29, 0, 128]))
                self.assertEqual(raw[-3:], bytes([0, 31, 128]))
        self.assertEqual(pos, len(png))
        self.ble.write_zones.assert_not_called()

    def test_static_only_then_discovery_and_rate_limit(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        m = DeviceManager({"auto_discover": False, "devices": [
            dict(ROW, stream_mode="matrix_png", reverse=True),
        ]}, path)
        self.addCleanup(m.close_all)
        with patch("wavefront.engine.builtin_drivers.GoveeLanClient", return_value=self.lan):
            m.initialize_devices()
        d, = m.ordered_devices()
        self.assertIs(d._readback_lock, _reply_lock)
        self.assertEqual(d.points_3d[0], (1, 0, 1))
        self.assertEqual(d.points_3d[-1], (-1, 0, 0))
        self.assertEqual((d.stream_fps, d.max_fps), (4, 4))
        d.stream_fps = 30
        self.assertEqual(d.stream_fps, 4)
        with self.assertRaises(StreamUnavailableError):
            d._output.ensure_stream(100)
        with patch("wavefront._govee_lan_base.time.sleep"):
            d.apply_command({"rgb": [50, 60, 70]})
        self.lan.set_color.assert_called_with(50, 60, 70, kelvin=0)
        found = GoveeDevice(IP, ID, "H70B6")
        with patch("wavefront.engine.builtin_drivers.discover", return_value=[found]):
            m.run_discovery()
        self.assertEqual(d._output._ble.mac, ADDRESS)
        self.assertEqual(d.hardware_id, ID)

    def test_reject_invalid_options_and_wrong_identity(self):
        for bad in ({"rolls": 1}, {"gateway_port": 65535}, {"gateway_port": True}, {"ble_mac": ID},
                    {"stream_mode": "gif"}, {"gateway_type": "other"}, {"gateway_host": "no:port"}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                plan_inventory([dict(ROW, options=bad)], [], [])
        d = H70B6Driver(self.lan, ble_mac="01:23:45:67:89:AB", hardware_id=ID)
        with self.assertRaises(StreamUnavailableError):
            d.ensure_stream(100)
        self.lan.set_power.assert_not_called()
        for encoder in (curtain_png, curtain_zones):
            with self.assertRaises(ValueError):
                encoder(FRAME[:-1])


class TestMixedSpace(unittest.IsolatedAsyncioTestCase):
    async def test_curtain_tree_and_strip(self):
        curtain, tree, strip = client(), client(), client()
        path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        config = EngineConfig(data_dir=path, auto_discover=False, devices=[
            dict(ROW, device_id="curtain", options={"ble_mac": MAC}),
            dict(ip="192.0.2.1", device_id="tree"),
            dict(ip="192.0.2.2", driver="h6176", device_id="strip", rolls=1),
        ])
        with (patch("wavefront.engine.builtin_drivers.GoveeLanClient", side_effect=[curtain, tree, strip]),
              patch.object(NimbleGateway, "prepare"), patch.object(NimbleGateway, "write_zones") as zones,
              patch("wavefront._h6176_output.time"), patch("wavefront._h6870_output.time")):
            async with EngineRuntime(config) as engine, asyncio.timeout(6):
                ids = ["device:curtain", "device:tree", "device:strip"]
                selection = {"display_ids": ids, "placements": {
                    k: {"position": [i, 0, 0]} for i, k in enumerate(ids)
                }}
                plan = await engine.compile_space(selection)
                self.assertEqual(len(plan.points), 1230)
                run = await engine.start_space(selection, revision=plan.revision)
                while not (zones.called and strip.send_razer_raw.called and tree.razer_colors.called):
                    await asyncio.sleep(.01)
                await engine.stop_space(run["session_id"])
                self.assertEqual(len(zones.call_args.args[0]), 18)
                curtain.set_color.assert_called_with(0, 0, 0, kelvin=3000)
                curtain.razer_arm.assert_not_called()
