import json
from pathlib import Path
import selectors
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parent


class LiveProcessTest(unittest.TestCase):
    def test_live_promotion_then_modeled_regression(self):
        rows = json.loads((ROOT / "regression.json").read_text())["observations"]
        with subprocess.Popen([sys.executable, ROOT / "rollout_stream.py", ROOT / "healthy.json"],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True) as process, selectors.DefaultSelector() as ready:
            ready.register(process.stdout, selectors.EVENT_READ)
            try:
                results = []
                for row in rows:
                    process.stdin.write(json.dumps(row) + "\n")
                    process.stdin.flush()
                    self.assertTrue(ready.select(timeout=4))
                    results.append(json.loads(process.stdout.readline()))
                self.assertEqual(results[1]["trace"][-1]["action"], "promote")
                self.assertEqual(results[1]["candidate_traffic_percent"], 50)
                self.assertEqual(results[3]["status"], "rolled-back")
                self.assertEqual(results[3]["trace"][-1]["reasons"], ["error-rate", "latency"])
                self.assertEqual(process.wait(timeout=4), 1)
            finally:
                if process.poll() is None:
                    process.kill()

    def test_invalid_and_incomplete_stream(self):
        for data, expected in (("", 3), ("{}\n", 2)):
            result = subprocess.run([sys.executable, ROOT / "rollout_stream.py", ROOT / "healthy.json"],
                                    input=data, capture_output=True, text=True, timeout=4)
            self.assertEqual(result.returncode, expected, result.stderr)
