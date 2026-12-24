"""Surface fits share the production calibration, replay and persistence paths."""

import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from scripts.replay_mapper import replay
from wavefront.devices import CalibrationLayout
from wavefront.effects.calibration import triangulate_captures
from wavefront.effects.mapper_sfm import solve_sfm_keyframes
from wavefront.engine import EngineConfig, EngineRuntime
from wavefront.engine.camera_map import encode_layouts, replay_path


def walk(points, arc=90):
    frames = []
    for i in range(7):
        angle = math.radians(arc * (i / 6 - .5))
        s, c = math.sin(angle), math.cos(angle)
        observations = []
        for j, (x,y,z) in enumerate(points):
            depth = 3 + y*c - x*s
            u = 1.6*(x*c + y*s)/depth
            v = .5 + .8*z/depth
            observations.append({"index": j, "u": u, "v": v, "conf": 1.0})
        frames.append({"burst": i, "aspect": 1., "points": observations})
    return frames

def grid(tilt=.3):
    return [(x / 2, x / 2 * tilt, z / 3) for z in (-1.5, -.5, .5, 1.5) for x in range(-2,3)]

def bent():
    return [(i / 10, .3*math.cos(i / 3), .35*math.sin(i / 2)) for i in range(-10,10)]


def fixed(points, missing=(), angles=(45, 135)):
    return [
        {"angle_deg": angle, "aspect": 1.5, "points": [
            {"index": i, "v": z,
             "u": (y * math.cos(math.radians(angle)) - x * math.sin(math.radians(angle))) * 2 / 1.5}
            for i, (x, y, z) in enumerate(points) if i not in missing
        ]} for angle in angles
    ]


def xyz(result):
    return [tuple(row[k] for k in "xyz") for row in result["leds"]]


ONE_ROLL = CalibrationLayout.one_to_one(20)


class TestCameraGeometry(unittest.TestCase):
    def test_multi_view_accuracy_and_replay(self):
        for shape, points in (("strip", bent()), ("plane", grid()), ("plane", grid(0))):
            for arc in (70, 120):
                with self.subTest(shape=shape, arc=arc, tilt=points[0][1]):
                    scan = {"format": "live_video_sfm_v1", "keyframes": walk(points, arc),
                            "geometry": shape, "calibration_layouts": encode_layouts([ONE_ROLL])}
                    result = replay(scan)
                    actual = xyz(result)
                    self.assertEqual(result["stats"]["multi_view_leds"], 20)
                    ratios = [math.dist(actual[i], actual[j]) / math.dist(points[i], points[j])
                              for i in range(20) for j in range(i)]
                    self.assertLess(max(ratios) / min(ratios), 1.01)
                    self.assertEqual(result["geometry"], shape)
                    self.assertLess(result["stats"]["final_reproj_p95_pct"], .1)
                    preview = solve_sfm_keyframes(scan["keyframes"], layouts=[ONE_ROLL], fast_preview=True,
                                                  shape=shape)
                    self.assertEqual(preview["geometry_parameters"], result["geometry_parameters"])
                    self.assertEqual(len(preview["cameras"]), 7)

    def test_strip_inner_gaps_and_endpoint_guards(self):
        points = [(i / 20, 0., .5) for i in range(20)]
        with self.assertRaisesRegex(ValueError, "fixed angles"):
            solve_sfm_keyframes(walk(points), layouts=[ONE_ROLL], shape="strip")
        for missing in ([0], [19], [6, 7, 8, 9], list(range(12, 20))):
            with self.subTest(missing=missing), self.assertRaisesRegex(ValueError, "ends|consecutive"):
                triangulate_captures(fixed(points, missing), layouts=[ONE_ROLL], shape="strip")
        result = triangulate_captures(fixed(points, [2, 3, 4]), layouts=[ONE_ROLL], shape="strip")
        self.assertEqual(result["stats"]["interpolated_leds"], 3)
        self.assertEqual(result["stats"]["multi_view_leds"], 17)
        self.assertEqual(result["leds"][3]["observed_views"], 0)
        for i, (x, y, z) in enumerate(xyz(result)):
            self.assertAlmostEqual(x, 2 * i / 19 - 1, places=4)
            self.assertEqual((y, z), (0, .5))
        flat = triangulate_captures(fixed(points, angles=(90,)), layouts=[ONE_ROLL], shape="strip")
        self.assertEqual(flat["method"], "fixed_projection")
        self.assertEqual(flat["stats"]["single_view_leds"], 20)
        self.assertEqual(xyz(flat), xyz(result))

    def test_assembly_uses_one_scale_and_does_not_bridge_wires(self):
        points = [(i * .1, 0., i * .01) for i in range(6)] + [(1 + i * .1, 1., .2) for i in range(14)]
        layouts = [CalibrationLayout.one_to_one(6), CalibrationLayout.one_to_one(14)]
        result = triangulate_captures(fixed(points, [1, 8]), layouts=layouts, shape="strip")
        a, b = points, xyz(result)
        self.assertEqual([p["strand_index"] for p in result["leds"]], [0] * 6 + [1] * 14)
        for i, j in ((0, 1), (5, 6), (10, 19)):
            self.assertAlmostEqual(math.dist(a[i], a[j]) / math.dist(a[0], a[-1]),
                                   math.dist(b[i], b[j]) / math.dist(b[0], b[-1]), places=3)
        with self.assertRaisesRegex(ValueError, "ends"):
            triangulate_captures(fixed(points, [5]), layouts=layouts, shape="strip")

    def test_plane_fits_unordered_lights_and_rejects_unreliable_clouds(self):
        points = list(reversed(grid()[::2])) + grid()[1::2]
        result = triangulate_captures(fixed(points), layouts=[ONE_ROLL], shape="plane")
        for x, y, _ in xyz(result):
            self.assertAlmostEqual(y, .3 * x, places=4)
        for frames in (fixed(points, [1]), fixed(bent()), fixed([(i, i, i) for i in range(20)])):
            with self.assertRaises(ValueError):
                triangulate_captures(frames, layouts=[ONE_ROLL], shape="plane")
        with self.assertRaisesRegex(ValueError, "geometry"):
            triangulate_captures(fixed(points), layouts=[ONE_ROLL], shape="sphere")

    def test_legacy_replay_defaults_to_tree_and_overrides_are_explicit(self):
        scan = {"format": "live_video_sfm_v1", "keyframes": walk(grid()),
                "calibration_layouts": encode_layouts([ONE_ROLL])}
        self.assertEqual(replay(scan)["geometry"], "tree")
        self.assertEqual(replay(scan, geometry="plane")["geometry"], "plane")
        with self.assertRaisesRegex(ValueError, "parameters"):
            replay(dict(scan, geometry_parameters={"version": 500}))


class TestRefit(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory()))
        config = EngineConfig(data_dir=path, auto_discover=False, devices=[
            {"driver": "h6176", "rolls": 1, "device_id": "strip", "ip": "192.0.2.8", "reverse": True},
        ])
        self.client = self.enterContext(patch("wavefront.engine.builtin_drivers.GoveeLanClient")).return_value
        self.client.get_status.return_value = {"onOff": 1}
        self.client.get_razer_status.return_value = False
        self.enterContext(patch("wavefront._h6176_output.time"))
        self.runtime = await self.enterAsyncContext(EngineRuntime(config))
        self.target = self.runtime.devices["strip"]
        self.device = self.runtime.manager.devices["strip"]

    async def test_live_refit_and_reverse_do_not_relight_or_mutate_scan(self):
        async with self.target.live_calibration() as scan:
            self.assertEqual(scan.info["geometry"], "strip")
            for frame in walk(grid()):
                scan.submit_keyframe(**frame)
            saved = await scan.finish()
        record = await self.target.calibration_replay()
        self.assertEqual(record["geometry"], "strip")
        self.assertEqual(replay(record)["leds"], saved["leds"])
        self.client.reset_mock()
        refitted = await self.target.refit_calibration(geometry="plane")
        self.assertEqual(refitted["geometry"], "plane")
        self.assertEqual((await self.target.map_info())["geometry"], "plane")
        self.assertEqual(xyz(await self.target.map_info()), xyz(refitted)[::-1])
        self.assertEqual(record, await self.target.calibration_replay())
        self.client.send_razer_raw.assert_not_called()
        self.client.razer_arm.assert_not_called()
        path = replay_path(self.device.map_file)
        path.write_text(json.dumps({**json.loads(path.read_text()), "member_ids": ["other"]}))
        with self.assertRaisesRegex(ValueError, "strand order"):
            await self.target.refit_calibration(geometry="plane")

    async def test_assembly_reverses_only_the_reversed_member(self):
        await self.runtime.add_device({"driver": "h6176", "ip": "192.0.2.9", "device_id": "second",
                                       "options": {"rolls": 1}})
        joint = await self.runtime.assemble_display(name="Path", member_ids=["strip", "second"])
        points = bent() + [(x + 2, y + .6, z) for x, y, z in bent()]
        for frame in fixed(points, [2, 24]):
            await joint.add_calibration_capture(**frame)
        solved = await joint.solve_calibration()
        raw = xyz(solved)
        active = await joint.map_info()
        self.assertEqual(active["geometry"], "strip")
        self.assertEqual(xyz(active), raw[:20][::-1] + raw[20:])
        self.assertEqual([i for i, p in enumerate(active["leds"]) if not p["observed_views"]], [17, 24])

    async def test_refit_rejects_failed_and_stale_results(self):
        async with self.target.live_calibration() as scan:
            for frame in walk(bent()):
                scan.submit_keyframe(**frame)
            await scan.finish()
        original = self.device.map_file.read_bytes()
        with self.assertRaisesRegex(ValueError, "plane"):
            await self.target.refit_calibration(geometry="plane")
        self.assertEqual(self.device.map_file.read_bytes(), original)

        def changed(*args, **kwargs):
            self.device.mapper_reset()
            return solve_sfm_keyframes(*args, **kwargs)

        with patch("wavefront.engine.live_calibration.solve_sfm_keyframes", side_effect=changed):
            with self.assertRaisesRegex(ValueError, "changed"):
                await self.target.refit_calibration(geometry="strip")
        self.assertEqual(self.device.map_file.read_bytes(), original)

    async def test_fixed_solve_defaults_to_strip_and_retains_map_after_missing_tail(self):
        for capture in fixed(bent()):
            await self.target.add_calibration_capture(**capture)
        solved = await self.target.solve_calibration()
        self.assertEqual(solved["geometry"], "strip")
        self.assertEqual((await self.target.map_info())["leds"][0]["x"], solved["leds"][-1]["x"])
        previous = self.device.map_file.read_bytes()
        await self.target.reset_calibration()
        for capture in fixed(bent(), [19]):
            await self.target.add_calibration_capture(**capture)
        with self.assertRaisesRegex(ValueError, "ends"):
            await self.target.solve_calibration()
        self.assertEqual(self.device.map_file.read_bytes(), previous)
