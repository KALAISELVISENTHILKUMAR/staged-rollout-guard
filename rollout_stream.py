"""Emit read-only rollout recommendations from a local JSONL telemetry pipe."""
import argparse
import json
from pathlib import Path
import sys

from main import Rollout, load


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario", type=Path, help="existing scenario file; only its policy is used")
    args = parser.parse_args()
    try:
        with args.scenario.open("rb") as source:
            raw = source.read(65537)
        if len(raw) > 65536:
            raise ValueError("policy input exceeds 64 KiB")
        policy = json.loads(raw)["policy"]
        *settings, _ = load({"policy": policy, "observations": []})
        state, prior = Rollout(*settings), 0
        while line := sys.stdin.readline(4097):
            if len(line) > 4096:
                raise ValueError("telemetry row exceeds 4096 characters")
            packet = json.loads(line)
            if not isinstance(packet, dict) or packet.keys() != {"minute", "stage", "requests", "errors", "p95_ms"}:
                raise ValueError("telemetry row must contain only the five aggregate fields")
            *_, (record,) = load({"policy": policy, "observations": [packet]})
            if record[0] <= prior:
                raise ValueError("observation minutes must strictly increase")
            prior = record[0]
            transitions = state.observe(record)
            print(json.dumps({"minute": prior, "status": state.status, "trace": transitions,
                              "candidate_traffic_percent": state.candidate}, sort_keys=True), flush=True)
            if state.status != "insufficient-evidence":
                return 0 if state.status == "healthy-release" else 1
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        print(f"Invalid observation or policy: {exc}", file=sys.stderr)
        return 2
    return 3


if __name__ == "__main__":
    sys.exit(run())
