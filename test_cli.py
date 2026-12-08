import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class CliTest(unittest.TestCase):
    def invoke(self, *args):
        return subprocess.run([sys.executable, "main.py", *map(str, args)], cwd=ROOT,
                              capture_output=True, text=True, timeout=10)

    def file(self, raw):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        target = Path(temp.name) / "input.json"
        target.write_text(json.dumps(raw), encoding="utf-8")
        return target

    def fixture(self, name):
        return json.loads((ROOT / name).read_text(encoding="utf-8"))

    def result(self, code, *args):
        out = self.invoke(*args)
        self.assertEqual(out.returncode, code, out.stderr)
        return json.loads(out.stdout)

    def test_health_passes_all_three_stages(self):
        result = self.result(0, "healthy.json")
        trace = result["trace"]
        self.assertEqual(result["candidate_traffic_percent"], 100)
        self.assertEqual([row["next_stage"] for row in trace if row["action"] == "promote"], [50, 100])
        self.assertEqual(trace[-1]["action"], "complete")

    def test_regression_routes_simulated_traffic_to_stable(self):
        result = self.result(1, "regression.json")
        self.assertEqual(result["candidate_traffic_percent"], 0)
        self.assertEqual(result["trace"][-1]["reasons"], ["error-rate", "latency"])
        self.assertEqual(result["trace"][-1]["stable_traffic_percent"], 100)

    def test_gap_resets_health_streak(self):
        data = self.fixture("healthy.json")
        data["observations"] = data["observations"][:2]
        data["observations"][-1]["minute"] = 3
        result = self.result(3, self.file(data))
        trace = result["trace"]
        self.assertEqual(result["status"], "insufficient-evidence")
        self.assertEqual(trace[1]["reason"], "telemetry-gap")
        self.assertEqual(trace[-1]["healthy_streak"], 1)

    def test_low_traffic_does_not_promote(self):
        data = self.fixture("healthy.json")
        data["observations"] = data["observations"][:2]
        data["observations"][-1]["requests"] = 20
        result = self.result(3, self.file(data))
        self.assertEqual(result["trace"][-1]["reason"], "low-traffic")

    def test_wrong_stage_fails_closed_instead_of_skipping(self):
        data = self.fixture("healthy.json")
        data["observations"][0]["stage"] = 50
        run = self.invoke(self.file(data))
        self.assertEqual(run.returncode, 2)
        self.assertIn("expected stage", run.stderr)
