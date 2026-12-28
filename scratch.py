"""Forecast scratch bytes and inodes from an offline solver output schedule."""
import argparse
from collections import defaultdict
import json
from pathlib import Path


RESOURCES = ("bytes", "inodes")


def object_fields(value, required, optional=()):
    if not isinstance(value, dict) or not set(required) <= value.keys() <= set(required) | set(optional):
        raise ValueError(f"expected fields {', '.join(required)} with optional fields {', '.join(optional)}")
    return value


def integer(value, label, low=0, high=10**18):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} must be an integer from {low} to {high}")
    return value


def resources(raw, label, low=0):
    fields = object_fields(raw, RESOURCES)
    return tuple(integer(fields[key], f"{label}.{key}", low) for key in RESOURCES)


def job(raw):
    item = object_fields(raw, ("id", "start_s", "events"))
    name = item["id"]
    if not isinstance(name, str) or not name.strip() or name != name.strip():
        raise ValueError("job id must be nonempty with no surrounding whitespace")
    start = integer(item["start_s"], f"{name}.start_s")
    events = item["events"]
    if not isinstance(events, list) or not 1 <= len(events) <= 10000:
        raise ValueError(f"{name} needs 1 to 10000 events")
    offsets = {}
    for raw_event in events:
        event = object_fields(raw_event, ("offset_s", "delta"))
        offset = integer(event["offset_s"], "offset_s")
        if offset in offsets:
            raise ValueError(f"{name}: combine simultaneous events into one net change")
        offsets[offset] = resources(event["delta"], "delta", -10**18)
    active = [0, 0]
    for offset, delta in sorted(offsets.items()):
        for index, count in enumerate(delta):
            active[index] += count
            if active[index] < 0:
                raise ValueError(f"{name}: {RESOURCES[index]} cleanup exceeds the job's output at +{offset}s")
    return name, start, sorted(offsets.items())


def timeline(jobs, baseline, limits, horizon, first_pressure_only=False):
    pending = defaultdict(list)
    for name, start, events in jobs:
        for offset, delta in events:
            at = start + offset
            if at >= horizon:
                raise ValueError(f"{name}: events must occur before the horizon")
            pending[at].append((name, delta))
    totals = list(baseline)
    peaks = [dict(value=0, at_s=0) for _ in RESOURCES]
    active = {}
    windows = []
    pending.setdefault(0, [])
    for now, changes in sorted(pending.items()):
        for name, delta in changes:
            old = active.get(name, (0, 0))
            active[name] = tuple(a + b for a, b in zip(old, delta))
            for index, change in enumerate(delta):
                totals[index] += change
        pressure = [key for i, key in enumerate(RESOURCES) if totals[i] > limits[i]]
        for index, value in enumerate(totals):
            if value > peaks[index]["value"]:
                peaks[index] = dict(value=value, at_s=now)
        if windows and windows[-1]["until_s"] is None:
            windows[-1]["until_s"] = now
        if pressure and (not first_pressure_only or not windows):
            windows.append(dict(from_s=now, until_s=None, exceeded=pressure,
                                usage=dict(zip(RESOURCES, totals)),
                                contributors=[dict(id=name, **dict(zip(RESOURCES, usage)))
                                              for name, usage in sorted(active.items()) if any(usage)]))
    if windows and windows[-1]["until_s"] is None:
        windows[-1]["until_s"] = horizon
    return dict(peaks=dict(zip(RESOURCES, peaks)), pressure_windows=windows)


def forecast(raw):
    config = object_fields(raw, ("horizon_s", "capacity", "baseline", "jobs"),
                           ("reserve", "launch_options"))
    horizon = integer(config["horizon_s"], "horizon_s", 1)
    capacity = resources(config["capacity"], "capacity", 1)
    baseline = resources(config["baseline"], "baseline")
    reserve = resources(config.get("reserve", dict.fromkeys(RESOURCES, 0)), "reserve")
    limits = tuple(total - margin for total, margin in zip(capacity, reserve))
    if min(limits) < 0:
        raise ValueError("reserve exceeds capacity")
    if not isinstance(config["jobs"], list) or len(config["jobs"]) > 200:
        raise ValueError("expected up to 200 jobs")
    jobs = [job(item) for item in config["jobs"]]
    by_name = {item[0]: item for item in jobs}
    if len(by_name) != len(jobs):
        raise ValueError("job ids must be unique")
    if sum(len(item[2]) for item in jobs) > 10000:
        raise ValueError("total schedule exceeds 10000 events")
    report = dict(horizon_s=horizon, limits=dict(zip(RESOURCES, limits)),
                  **timeline(jobs, baseline, limits, horizon))
    if "launch_options" in config:
        option = object_fields(config["launch_options"], ("id", "start_s"))
        selected = option["id"]
        if not isinstance(selected, str) or selected not in by_name:
            raise ValueError("launch_options needs an existing job id")
        slots = option["start_s"]
        if not isinstance(slots, list) or not 1 <= len(slots) <= 50:
            raise ValueError("supply 1 to 50 allowed launch times")
        alternatives = sorted({integer(t, "launch time") for t in slots})
        other = [item for item in jobs if item[0] != selected]
        events = by_name[selected][2]
        checks = []
        for start in alternatives:
            check = dict(start_s=start)
            if start + events[-1][0] >= horizon:
                check.update(status="outside_horizon")
            else:
                revised = timeline([*other, (selected, start, events)], baseline, limits, horizon,
                                   first_pressure_only=True)
                windows = revised["pressure_windows"]
                check.update(status="pressure" if windows else "safe", peaks=revised["peaks"],
                             first_pressure=windows[0] if windows else None)
            checks.append(check)
        report["launch_options"] = dict(id=selected, candidates=checks,
                                        earliest_safe_s=next((c["start_s"] for c in checks
                                                              if c["status"] == "safe"), None))
    return report


def unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field {key}")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("schedule", type=Path)
    args = parser.parse_args()
    try:
        report = forecast(json.loads(args.schedule.read_text(encoding="utf8"),
                                     object_pairs_hook=unique_fields))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
    return int(bool(report["pressure_windows"]))


if __name__ == "__main__":
    raise SystemExit(main())
