"""Verify expected outcomes using the real streaming CLI and synthetic windows."""
import json
import os
from pathlib import Path
import subprocess
import sys


def observations(fixture):
    return Path(fixture).read_text(encoding="utf-8")


def encode(rows):
    return "".join(json.dumps(row) + "\n" for row in rows)


def invoke(label, data, expected):
    process = subprocess.run([sys.executable, "rollout_stream.py", "healthy.json"],
                             input=data, text=True, capture_output=True, timeout=10)
    if process.returncode != expected:
        raise SystemExit(f"{label}: expected {expected}, got {process.returncode}")
    if expected == 2 and (process.stdout or not process.stderr):
        raise SystemExit("Malformed first input must provide an error and no recommendation")
    return [json.loads(line) for line in process.stdout.splitlines()]


def main():
    healthy = json.loads(observations("healthy.json"))["observations"]
    regression = json.loads(observations("regression.json"))["observations"]
    promoted = invoke("healthy", encode(healthy), 0)
    rollback = invoke("regression", encode(regression), 1)
    held = invoke("incomplete", encode(healthy[:1]), 3)
    invoke("malformed", '{"minute":1}\n', 2)
    advances = [event["next_stage"] for packet in promoted for event in packet["trace"]
                if event["action"] == "promote"]
    if (advances != [50, 100] or promoted[-1]["status"] != "healthy-release"
            or promoted[-1]["candidate_traffic_percent"] != 100):
        raise SystemExit("The modeled rollout did not advance from 10% to 50% to 100%")
    if (rollback[-1]["minute"] != 4 or rollback[-1]["status"] != "rolled-back"
            or rollback[-1]["candidate_traffic_percent"] != 0):
        raise SystemExit("Regression must recommend returning all traffic to the stable release")
    if (held[-1]["status"] != "insufficient-evidence"
            or held[-1]["candidate_traffic_percent"] != 10):
        raise SystemExit("Incomplete evidence must not advance the recommendation")
    summary = """# Staged rollout recommendation
- Healthy control: 10% → 50% → 100% candidate traffic recommended.
- Error/latency regression: return all traffic to the stable release recommended.
- Insufficient and malformed evidence never approved.
- Synthetic windows only; this run does not deploy or change traffic.
"""
    print(summary)
    if location := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(location, "a", encoding="utf-8") as target:
            target.write(summary)


if __name__ == "__main__":
    main()
