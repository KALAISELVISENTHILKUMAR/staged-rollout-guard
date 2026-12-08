"""Deterministic staged rollout simulator over supplied health telemetry."""
import argparse
import json
from pathlib import Path
import sys


def integer(value, lower, upper, name):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError(f"{name} must be an integer in {lower}..{upper}")
    return value


def load(data):
    if not isinstance(data, dict) or set(data) != {"policy", "observations"}:
        raise ValueError("expected policy and observations")
    p, raw = data["policy"], data["observations"]
    if not isinstance(p, dict) or not isinstance(raw, list):
        raise ValueError("invalid policy/observations")
    stages = p.get("stages")
    if not isinstance(stages, list) or not stages:
        raise ValueError("provide rollout stages")
    stages = [integer(s, 1, 100, "stage") for s in stages]
    if stages != sorted(set(stages)) or stages[-1] != 100:
        raise ValueError("stages must strictly increase and finish at 100")
    windows = integer(p.get("consecutive_windows"), 1, 100, "consecutive_windows")
    min_requests = integer(p.get("minimum_requests"), 1, 10**9, "minimum_requests")
    p95_max = integer(p.get("p95_ms_max"), 1, 10**9, "p95_ms_max")
    error_bp = integer(p.get("max_error_basis_points"), 0, 10000, "max_error_basis_points")
    records, previous = [], 0
    for row in raw:
        if not isinstance(row, dict):
            raise ValueError("invalid observation")
        at = integer(row.get("minute"), 1, 10**9, "minute")
        if at <= previous:
            raise ValueError("observation minutes must strictly increase")
        previous = at
        stage = integer(row.get("stage"), 1, 100, "stage")
        requests = integer(row.get("requests"), 0, 10**9, "requests")
        errors = integer(row.get("errors"), 0, requests, "errors")
        p95 = integer(row.get("p95_ms"), 0, 10**9, "p95_ms")
        if stage not in stages or (requests == 0 and p95 != 0):
            raise ValueError("invalid telemetry stage or nonzero latency without traffic")
        records.append((at, stage, requests, errors, p95))
    return stages, windows, min_requests, p95_max, error_bp, records


def simulate(data):
    stages, windows, min_requests, p95_max, error_bp, records = load(data)
    index, streak, trace, last_minute = 0, 0, [], None
    for at, stage, count, errors, p95 in records:
        if stage != stages[index]:
            raise ValueError(f"minute {at}: expected stage {stages[index]}, got {stage}")
        if last_minute is not None and at != last_minute + 1:
            streak = 0
            trace.append({"minute": at, "stage": stage, "action": "reset", "reason": "telemetry-gap"})
        last_minute = at
        if count < min_requests:
            streak = 0
            trace.append({"minute": at, "stage": stage, "action": "hold", "reason": "low-traffic"})
            continue
        reasons = []
        if errors * 10000 > count * error_bp:
            reasons.append("error-rate")
        if p95 > p95_max:
            reasons.append("latency")
        if reasons:
            trace.append({"minute": at, "stage": stage, "action": "rollback",
                          "reasons": reasons, "stable_traffic_percent": 100})
            return {"status": "rolled-back", "candidate_traffic_percent": 0, "trace": trace}
        streak += 1
        trace.append({"minute": at, "stage": stage, "action": "observe", "healthy_streak": streak})
        if streak != windows:
            continue
        if stage == 100:
            trace.append({"minute": at, "stage": stage, "action": "complete"})
            return {"status": "healthy-release", "candidate_traffic_percent": 100, "trace": trace}
        index += 1
        streak, last_minute = 0, None
        trace.append({"minute": at, "stage": stage, "action": "promote", "next_stage": stages[index]})
    return {"status": "insufficient-evidence", "candidate_traffic_percent": stages[index], "trace": trace}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scenario")
    args = parser.parse_args()
    try:
        result = simulate(json.loads(Path(args.scenario).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError) as exc:
        print(f"Invalid scenario: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return {"healthy-release": 0, "rolled-back": 1, "insufficient-evidence": 3}[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
