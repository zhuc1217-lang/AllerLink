"""Prepare read-only network comparisons from the two simulation archives."""

import csv
import gzip
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path


ARCHIVE = Path("shared_results")
PAIR = ("guarded", "voi_guard")


def _rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        yield from csv.DictReader(stream)


def _write(path, data):
    path.write_text(json.dumps(data, separators=(",", ":"), allow_nan=False), encoding="utf-8")


def _early_summary():
    # This archive counts first remote arrival. It has no return ACK timestamps.
    groups = defaultdict(list)
    for row in _rows(Path("simulation_results/runs.csv")):
        groups[row["profile"], int(row["battery"]), row["policy"]].append(row)
    summary = []
    for (profile, battery, policy), rows in groups.items():
        p95 = [float(row["remote_p95"]) for row in rows if row["remote_p95"]]
        summary.append(dict(
            profile=profile, battery=battery, policy=policy, runs=len(rows),
            payload_B=statistics.mean(int(r["payload_bytes"]) for r in rows),
            timely=statistics.mean(float(r["remote_deadline"]) for r in rows),
            p95=statistics.mean(p95) if p95 else None,
        ))
    return dict(profiles=list(dict.fromkeys(r["profile"] for r in summary)),
                batteries=sorted({r["battery"] for r in summary}), summary=summary)


def _metrics(row):
    return {key: float(row[key]) if row[key] else None
            for key in ("payload_B", "timely", "p95", "aoi", "jain", "minimum")}


def _key(row):
    return row["profile"], int(row["seed"]), row["policy"]


def _paired_runs(config):
    runs = {}
    for row in _rows(ARCHIVE / "runs.csv"):
        if row["policy"] in PAIR:
            runs[_key(row)] = dict(**_metrics(row), users=[], digest=row["input_sha256"])
    for row in _rows(ARCHIVE / "users.csv"):
        if row["policy"] not in PAIR:
            continue
        run = runs[_key(row)]
        if row["input_sha256"] != run["digest"]:
            raise ValueError(f"User record belongs to another trial: {_key(row)}")
        run["users"].append(dict(
            user=int(row["user"]), service=float(row["service"]), aoi=float(row["aoi"]),
            delivered=int(row["delivered"]), events=int(row["events"]), timely=int(row["timely"]),
        ))
    expected = list(range(len(config["users"])))
    for key, run in runs.items():
        run["users"].sort(key=lambda user: user["user"])
        if [u["user"] for u in run["users"]] != expected:
            raise ValueError(f"Missing or repeated users: {key}")
    return runs


def _join_attempts(case, raw, run, config):
    policy = raw["policy"]
    if run.pop("digest") != raw["input_sha256"] or case["input_sha256"] != raw["input_sha256"]:
        raise ValueError(f"Unpaired source traces: {_key(raw)}")
    count = len(raw["attempts"])
    if count * config["payload_bytes"] != run["payload_B"]:
        raise ValueError(f"Payload mismatch: {_key(raw)}")
    attempts = Counter()
    for tick, slot, user, born, alert, score, shares, ack, _ in raw["attempts"]:
        # Guarded prioritises alerts then FIFO. Its diagnostic score is logged,
        # but no fractional allocation is computed for this policy.
        if policy == "voi_guard" and (
            str(user) not in shares or min(shares.values()) < config["floor"] - 1e-9
            or not math.isclose(sum(shares.values()), 1)
        ):
            raise ValueError(f"Invalid entitlement: {_key(raw)} at {tick}/{slot}")
        pair = case["slots"].setdefault((tick, slot), dict(
            tick=tick, slot=slot, guarded=None, voi_guard=None,
        ))
        if pair[policy] is not None:
            raise ValueError(f"Two transmissions in one slot: {_key(raw)} at {tick}/{slot}")
        pair[policy] = dict(user=user, born=born, alert=bool(alert), value=score,
                            shares=shares or None, ack=ack)
        attempts[user] += 1
    for user in run["users"]:
        user["attempts"] = attempts[user["user"]]
        user["attemptShare"] = user["attempts"] / count if count else None
    case[policy] = run


def build(site: Path):
    """Write one small metadata file per archive and one paired trace per link/seed."""
    out = site / "network-data"
    traces = out / "shared"
    traces.mkdir(parents=True, exist_ok=True)
    config = json.loads((ARCHIVE / "config.json").read_text(encoding="utf-8"))
    summary = [dict(profile=r["profile"], policy=r["policy"], runs=int(r["runs"]), **_metrics(r))
               for r in _rows(ARCHIVE / "summary.csv")]
    profiles = ["limited", "variable", "open"]
    runs = _paired_runs(config)
    pending = {}
    with gzip.open(ARCHIVE / "raw.jsonl.gz", "rt", encoding="utf-8") as stream:
        for line in stream:
            raw = json.loads(line)
            if raw.get("policy") not in PAIR:
                continue
            profile, seed, policy = _key(raw)
            case = pending.setdefault((profile, seed), dict(
                profile=profile, seed=seed, input_sha256=raw["input_sha256"], slots={},
            ))
            _join_attempts(case, raw, runs.pop((profile, seed, policy)), config)
            if all(name in case for name in PAIR):
                # Match by actual tick and slot. One side can have no transmission.
                case["slots"] = [entry for _, entry in sorted(case["slots"].items())]
                _write(traces / f"{profile}-{seed}.json", case)
                del pending[profile, seed]
    if pending or runs:
        raise ValueError("Incomplete paired simulation logs")
    _write(out / "shared.json", dict(profiles=profiles, seeds=config["seeds"],
                                     users=config["users"], floor=config["floor"], summary=summary))
    _write(out / "early.json", _early_summary())
