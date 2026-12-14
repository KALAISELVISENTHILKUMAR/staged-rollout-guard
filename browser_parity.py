"""Compare the browser's policy logic against the Python reference."""
import copy
import json
from pathlib import Path
import random
import subprocess
import unittest

from main import simulate

ROOT = Path(__file__).resolve().parent

class BrowserParity(unittest.TestCase):
    def test_python_reference(self):
        good = json.loads((ROOT / "healthy.json").read_text())
        bad = json.loads((ROOT / "regression.json").read_text())
        rng = random.Random(20261214)
        cases = [good, bad, {**good, "observations": []}, {"policy": {}, "observations": []}]
        for i in range(200):
            case = copy.deepcopy(good)
            obs = case["observations"]
            if i % 3:
                obs[rng.randrange(len(obs))][rng.choice(["minute", "stage", "requests", "errors", "p95_ms"])] = rng.choice([0, 1, 4, 10, 50, 100, 1000])
            if i % 7 == 0:
                obs[0]["errors"] = 2
            if i % 5 == 0:
                del obs[rng.randrange(len(obs)):]
            cases.append(case)
        expected = []
        for case in cases:
            try:
                expected.append(simulate(case))
            except (ValueError, TypeError):
                expected.append(None)
        code = """
const a=require('node:assert/strict');
const {replay}=require('./docs/rollout.js');
const scenarios=JSON.parse(require('node:fs').readFileSync(0,'utf8'));
for(const [data,want] of scenarios) {
  if(want===null) a.throws(()=>replay(data));
  else a.deepEqual(replay(data),want);
}
console.log(scenarios.length+' Python parity cases passed');
"""
        result = subprocess.run(["node", "-e", code], input=json.dumps(list(zip(cases, expected))),
                                text=True, capture_output=True, cwd=ROOT)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("204 Python parity cases passed", result.stdout)
