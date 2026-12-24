"""Offline H6176 transport, safety, registration, mapping and playback checks."""

import asyncio
import base64
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, patch

from apps.cli import animations, ddp_bridge
from wavefront.engine import DeviceManager, EngineConfig, EngineRuntime
from wavefront.engine.builtin_drivers import _reply_lock
from wavefront.engine.camera_map import check_roll_coverage
from wavefront.engine.inventory import InventoryStore, read_inventory
from wavefront.engine.registration import plan_inventory
from wavefront.outputs import H6176Driver, H6176Output
from wavefront.protocol import GoveeDevice, GoveeLanClient, build_h6176_razer_frame, lan, xor_checksum


IP = "192.0.2.8"
STRIP = {"driver": "h6176", "ip": IP}
REPLY = GoveeDevice(IP, "AA:01", "H6176")
TREE = GoveeDevice("192.0.2.9", "AA:02", "H6870")


def client():
    result = Mock(spec=GoveeLanClient)
    result.get_status.return_value = {"onOff": 1, "brightness": 60, "colorTemInKelvin": 3000}
    result.get_razer_status.return_value = False
    return result


class TestStrip(unittest.TestCase):
    def setUp(self):
        self.lan = client()
        self.clock = self.enterContext(patch("wavefront._h6176_output.time"))
        self.driver = H6176Driver(self.lan, rolls=1, reverse=True, gradient=True)

    def test_wire_vectors_and_physical_roll_order(self):
        for rolls in range(1, 4):
            for reverse in (True, False):
                output = H6176Output(self.lan, rolls=rolls, reverse=reverse, gradient=reverse)
                count = 20 * rolls
                frame = [(i, 127, 254) for i in range(count)]
                output.write_frame(frame)
                packet, = self.lan.send_razer_raw.call_args.args
                self.assertEqual(packet[:6], bytes([0xbb, 0, 182, 0xb0, int(reverse), 60]))
                self.assertEqual((len(packet), xor_checksum(packet)), (187, 0))
                self.assertEqual(packet[6:-1], b"".join(map(bytes, frame[::-1] if reverse else frame))
                                 + bytes(3 * (60 - count)))
                self.assertEqual(output.capabilities.calibration_layout.addresses[-1], (count - 1,))
                self.assertEqual(output.capabilities.display_layout.output_ids[0], "ic_00")
                for bad in (frame[:-1], frame + [(0, 0, 0)]):
                    with self.assertRaises(ValueError):
                        output.write_frame(bad)
        self.assertEqual(self.lan.send_razer_raw.call_count, 6)
        for size in (0, 20, 40, 59, 61, 90, 180, 243):
            with self.assertRaises(ValueError):
                build_h6176_razer_frame([(1, 2, 3)] * size)

    def test_b2_reply_is_distinct_from_dev_status(self):
        with patch("socket.socket"), GoveeLanClient(IP) as udp, patch.object(udp, "_query") as query:
            for value, expected in (("bb0001b20109", True), ("bb0001b20008", False),
                                    ("bb0001b20108", None), ("bb0001b1010a", None)):
                query.return_value = {"pt": base64.b64encode(bytes.fromhex(value)).decode()}
                self.assertIs(udp.get_razer_status(), expected)
                query.assert_called_with("status", .3)
            for malformed in (None, {}, {"pt": "?"}, {"pt": 1}):
                query.return_value = malformed
                self.assertIsNone(udp.get_razer_status())

    def test_start_reuse_live_edits_and_forced_restart(self):
        dev = self.driver
        trace = Mock()
        trace.attach_mock(self.lan, "lan")
        trace.attach_mock(self.clock.sleep, "wait")
        dev.ensure_stream(60)
        dev.ensure_stream(60)
        self.assertEqual(trace.mock_calls, [
            call.lan.get_razer_status(), call.lan.set_power(True), call.lan.set_brightness(100),
            call.wait(.15), call.lan.razer_arm(True), call.wait(.25),
        ])
        trace.reset_mock()
        dev.set_power(True)
        dev.set_brightness(50)
        self.assertFalse(trace.mock_calls)
        dev.write_frame([(40, 60, 90)] * 20)
        self.assertEqual(self.lan.send_razer_raw.call_args.args[0][6:9], bytes((20, 30, 45)))
        trace.reset_mock()
        dev.ensure_stream(50, force=True)
        self.assertEqual(trace.mock_calls[:5], [
            call.lan.razer_arm(False), call.wait(.35), call.lan.get_razer_status(),
            call.lan.set_brightness(50), call.lan.set_power(True),
        ])
        dev.close()
        self.assertEqual(trace.mock_calls[-1], call.lan.close())
        self.assertEqual(self.lan.razer_arm.call_args_list, [call(False), call(True), call(False)])

    def test_restart_while_armed_and_disarm_timeout(self):
        self.lan.get_razer_status.side_effect = [True, None, False]
        self.driver.ensure_stream(60)
        self.assertEqual(self.lan.razer_arm.call_args_list, [call(False), call(False), call(True)])
        self.lan.reset_mock()
        self.lan.get_razer_status.side_effect = [None, True]
        with self.assertRaises(OSError):
            self.driver.set_white(3000)
        self.lan.set_power.assert_not_called()
        self.lan.set_color.assert_not_called()
        with self.assertRaises(ValueError):
            self.driver.write_frame([(0, 0, 0)] * 20)

    def test_calibration_is_crisp_in_wire_order_and_padded(self):
        dev = self.driver
        dev.prepare_calibration(30)
        frame = [(255, 0, 0)] + [(0, 0, 0)] * 19
        for first in (True, False):
            dev.write_calibration(frame, arm=first, rearm=not first, pattern=first)
            packet, = self.lan.send_razer_raw.call_args.args
            self.assertEqual(packet[4:-1], bytes([0, 60, 77]) + bytes(179))
        self.lan.razer_arm.assert_called_once_with(True)
        dev.stop_stream()
        self.lan.reset_mock()
        dev.close()
        self.assertEqual(self.lan.mock_calls, [call.close()])

    def test_wrong_model_cli_never_falls_back(self):
        with (patch.object(lan, "_read_dotenv_var", return_value=""),
              patch.object(lan, "discover", return_value=[REPLY]),
              patch.object(animations, "discover", return_value=[REPLY]),
              patch.object(ddp_bridge, "discover", return_value=[REPLY])):
            with self.assertRaises(RuntimeError):
                lan.resolve_device_ip(env_var="UNSET_TEST_STRIP")
            with self.assertRaises(SystemExit):
                animations.resolve_ip(None)
            with self.assertRaises(SystemExit):
                ddp_bridge.resolve_ips(None)


class TestInventory(unittest.TestCase):
    def setUp(self):
        self.path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.open = self.enterContext(patch("wavefront.engine.builtin_drivers.GoveeLanClient", side_effect=lambda _: client()))
        self.scan = self.enterContext(patch("wavefront.engine.builtin_drivers.discover", return_value=[]))

    def manager(self, **kwargs):
        m = DeviceManager({"auto_discover": False, **kwargs}, self.path)
        self.addCleanup(m.close_all)
        m.initialize_devices()
        return m

    def test_one_scan_per_call_and_no_fallback(self):
        m = self.manager()
        self.scan.return_value = [REPLY, GoveeDevice("192.0.2.5", "", ""), GoveeDevice("192.0.2.6", "", "H1234")]
        self.assertEqual(m.run_discovery(driver="h6870"), [])
        self.open.assert_not_called()
        self.scan.return_value = [REPLY, TREE]
        m.run_discovery()
        self.assertEqual(self.scan.call_count, 2)
        strip, tree = m.ordered_devices()
        self.assertEqual((strip.driver_type, strip.sku, strip.capabilities.pixel_count), ("h6176", "H6176", 60))
        self.assertEqual((tree.driver_type, tree.capabilities.pixel_count), ("h6870", 250))
        self.assertIs(strip._readback_lock, _reply_lock)
        self.assertIs(tree._readback_lock, _reply_lock)
        self.assertEqual(strip.max_fps, 30)
        self.assertFalse(strip.capabilities.onboard_scenes)

    def test_ddp_and_stale_power_readback_never_send_turn_midstream(self):
        m = self.manager(devices=[dict(STRIP, rolls=1)])
        device, = m.ordered_devices()
        udp = device._output.client
        with patch("wavefront._h6176_output.time"):
            device.push_external_ddp_frame([(10, 20, 30)] * 20)
            self.assertEqual(device.mode, "ddp")
            udp.get_status.return_value = {"onOff": 0}
            device.poll_status_once()
            udp.reset_mock()
            device.apply_command({"on": True, "brightness": 40})
            udp.set_power.assert_not_called()
            udp.set_brightness.assert_not_called()
            device.release_realtime_source("ddp")
            self.assertEqual(udp.method_calls[:3], [
                call.razer_arm(False), call.get_razer_status(), call.set_brightness(40),
            ])
            udp.set_color.assert_called_with(0, 0, 0, kelvin=3000)

    def test_legacy_row_migrates_and_dhcp_keeps_options(self):
        InventoryStore(self.path).save(devices=[dict(ip=IP, sku="H6176", device_id="my_strip", hardware_id="AA:01")])
        m = self.manager(devices=[dict(STRIP, rolls=1, gradient=True)])
        strip = m.devices["my_strip"]
        self.assertEqual((strip.driver_type, strip.capabilities.pixel_count), ("h6176", 20))
        self.scan.return_value = [GoveeDevice("192.0.2.10", "aa:01", "h6176")]
        m.run_discovery()
        self.assertEqual(strip.ip, "192.0.2.10")
        saved, = read_inventory(self.path).devices
        self.assertEqual(saved["options"], {"rolls": 1, "gradient": True})
        self.assertEqual(saved["driver"], "h6176")
        m.close_all()
        self.assertEqual(self.manager().devices["my_strip"].capabilities.pixel_count, 20)

    def test_reject_inconsistent_rows_before_io(self):
        for bad in ({"rolls": True}, {"rolls": 4}, {"gradient": 1}, {"rolls": 0}, {"unknown": 2}):
            with self.assertRaises(ValueError):
                plan_inventory([dict(STRIP, options=bad)], [], [])
        for rows in ([dict(ip=IP, sku="H6176")], [dict(STRIP, sku="H6870")],
                     [STRIP, dict(ip=IP)], [dict(STRIP, hardware_id="AA"), dict(ip=TREE.ip, hardware_id="aa")]):
            with self.assertRaises(ValueError):
                plan_inventory(rows, [], [])
        self.open.assert_not_called()

    def test_stale_address_cannot_adopt_other_model_or_send_frames(self):
        m = self.manager(devices=[{"ip": IP}])
        tree, = m.ordered_devices()
        self.scan.return_value = [REPLY]
        with self.assertLogs("wavefront.engine.device_manager", "WARNING"):
            m.run_discovery()
        self.assertIsNone(tree.hardware_id)
        self.assertTrue(tree._output.client.model_conflict)
        with patch("socket.socket") as sock, GoveeLanClient(IP) as udp:
            udp.model_conflict = True
            with self.assertRaises(OSError):
                udp.razer_colors([(1, 2, 3)] * 243)
            sock.return_value.sendto.assert_not_called()

    def test_unobserved_tail_is_a_suggestion_only(self):
        m = self.manager(devices=[{"ip": TREE.ip}, STRIP])
        tree, strip = m.ordered_devices()
        for count in (20, 40):
            points = [{"index": i} for i in range(count)]
            strip.mapper_add_capture(0, points)
            with self.assertRaisesRegex(ValueError, f"rolls={count // 20}"):
                strip.mapper_solve()
            self.assertFalse(strip.map_file.exists())
            self.assertEqual(strip.capabilities.pixel_count, 60)
            with self.assertRaisesRegex(ValueError, f"rolls={count // 20}"):
                check_roll_coverage([tree, strip], [{"points": [{"index": i} for i in range(243 + count)]}])
        check_roll_coverage([strip], [{"points": [{"index": i} for i in (0, 18, 41)]}])


class TestMixedSpace(unittest.IsolatedAsyncioTestCase):
    async def test_real_driver_contract_with_two_wire_sizes(self):
        strip_client, tree_client = client(), client()
        directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        cfg = EngineConfig(data_dir=directory, auto_discover=False, devices=[
            dict(STRIP, device_id="strip", rolls=1), dict(ip=TREE.ip, device_id="tree"),
        ])
        with (patch("wavefront.engine.builtin_drivers.GoveeLanClient", side_effect=[strip_client, tree_client]),
              patch("wavefront._h6176_output.time"), patch("wavefront._h6870_output.time")):
            async with EngineRuntime(cfg) as engine, asyncio.timeout(5):
                selection = {"display_ids": ["device:tree", "device:strip"], "placements": {
                    "device:tree": {"position": [0, 0, 0]}, "device:strip": {"position": [1, 0, 0]},
                }}
                plan = await engine.compile_space(selection)
                self.assertEqual(len(plan.points), 270)
                run = await engine.start_space(selection, revision=plan.revision)
                while not (strip_client.send_razer_raw.called and tree_client.razer_colors.called):
                    await asyncio.sleep(.01)
                await engine.stop_space(run["session_id"])
                self.assertEqual(len(strip_client.send_razer_raw.call_args.args[0]), 187)
                self.assertEqual(len(tree_client.razer_colors.call_args.args[0]), 243)
                strip_client.set_color.assert_called_with(0, 0, 0, kelvin=3000)
