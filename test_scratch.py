import json
from pathlib import Path
from random import Random
import subprocess
import sys
import unittest

from scratch import forecast, timeline

HERE = Path(__file__).parent


def fixture():
    return json.loads((HERE / "synthetic-weekend.json").read_text())


class ScratchTests(unittest.TestCase):
    def test_inode_pressure_can_precede_byte_pressure(self):
        result = forecast(fixture())
        windows = result["pressure_windows"]
        self.assertEqual([(w["from_s"], w["until_s"], w["exceeded"]) for w in windows],
                         [(20, 40, ["inodes"]), (40, 45, ["bytes", "inodes"])])
        self.assertEqual(windows[0]["contributors"][0],
                         {"id": "mesh-a", "bytes": 250000, "inodes": 500})
        self.assertEqual(result["peaks"]["bytes"], {"value": 1150000, "at_s": 40})
        self.assertEqual(result["peaks"]["inodes"], {"value": 1001, "at_s": 40})

    def test_exact_capacity_is_safe_and_same_timestamp_cleanup_is_atomic(self):
        result = forecast(fixture())["launch_options"]
        self.assertEqual(result["earliest_safe_s"], 45)
        self.assertEqual([c["status"] for c in result["candidates"]],
                         ["pressure", "pressure", "pressure", "safe", "outside_horizon"])
        safe = result["candidates"][3]
        self.assertEqual(safe["peaks"]["bytes"]["value"], 900000)
        self.assertIsNone(safe["first_pressure"])

    def test_retained_output_closes_pressure_at_horizon(self):
        result = timeline([("a", 8, [(0, (10, 1))])], (4, 0), (13, 1), 12)
        self.assertEqual(result["pressure_windows"][0]["until_s"], 12)

    def test_existing_pressure_makes_all_launches_unsafe(self):
        config = fixture()
        config["baseline"]["inodes"] = 950
        checks = forecast(config)["launch_options"]
        self.assertIsNone(checks["earliest_safe_s"])
        self.assertEqual(checks["candidates"][0]["first_pressure"]["from_s"], 0)

    def test_invalid_cleanup_beyond_horizon_or_duplicate_job(self):
        for edit in ("cleanup", "horizon", "duplicate"):
            config = fixture()
            if edit == "cleanup":
                config["jobs"][0]["events"][1]["delta"]["bytes"] = -250001
            elif edit == "horizon":
                config["horizon_s"] = 45
            else:
                config["jobs"][1]["id"] = "mesh-a"
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                forecast(config)

    def test_sweep_matches_second_by_second_oracle(self):
        rng = Random(17)
        for _ in range(200):
            jobs = []
            for i in range(8):
                start = rng.randrange(12)
                duration = rng.randrange(1, 8)
                size, nodes = rng.randrange(50), rng.randrange(50)
                jobs.append((str(i), start, [(0, (size, nodes)), (duration, (-size, -nodes))]))
            base, limits, horizon = (23, 11), (89, 76), 24
            expected = []
            for t in range(horizon):
                active = [events[0][1] for _, start, events in jobs
                          if start <= t < start + events[-1][0]]
                totals = [v + sum(delta[i] for delta in active) for i, v in enumerate(base)]
                expected.append([key for key, n, cap in zip(("bytes", "inodes"), totals, limits)
                                 if n > cap])
            report = timeline(jobs, base, limits, horizon)
            for t in range(horizon):
                actual = next((w["exceeded"] for w in report["pressure_windows"]
                               if w["from_s"] <= t < w["until_s"]), [])
                self.assertEqual(actual, expected[t])
            first = timeline(jobs, base, limits, horizon, first_pressure_only=True)
            self.assertEqual(first["pressure_windows"], report["pressure_windows"][:1])
            self.assertEqual(first["peaks"], report["peaks"])

    def test_cli_reports_pressure_as_nonzero_with_json(self):
        result = subprocess.run([sys.executable, "scratch.py", "synthetic-weekend.json"],
                                cwd=HERE, capture_output=True, check=False)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)["launch_options"]["earliest_safe_s"], 45)
