"""Build static MQTT replay files by joining gateway logs to cloud receipts.

Times are seconds from each trial's own start, preserving the source timestamps
to microsecond precision. Only public fields from the synthetic campaign leave
the build. Missing observations stay null, including intermediate retry times.
"""
import csv
import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from statistics import median

from .core import decide


RESULTS = Path("results")


def policy_cadences(config):
    """Possible rule outputs for the trial battery, not observed sensor times."""
    choices = [
        decide(config["policy"], high, rtt, True, config["battery"])
        for high in (False, True)
        for rtt in (None, 0.01)
    ]
    return sorted({d[0] for d in choices}), sorted({d[1] for d in choices})


def nodes_for(trial):
    config = trial["config"]
    sense, upload = policy_cadences(config)
    nodes = []
    for device in range(config["devices"]):
        threshold = min(75, max(25, config["threshold"] + (device % 3 - 1) * 5))
        nodes.append(dict(
            device=device, threshold=threshold, senseTicks=sense, uploadTicks=upload,
            truth=trial["truth"][device], local=trial["local_times"][device],
            remote=trial["remote_times"][device],
        ))
    return nodes


def messages_for(trial, nodes, db):
    run = trial["run"]
    start = trial["started_at"]
    tick = trial["config"]["tick_seconds"]

    def relative(stamp):
        return round(float(stamp) - start, 6) if stamp not in (None, "") else None

    receipts = {
        mid: (json.loads(raw), json.loads(ack), duplicates)
        for mid, raw, ack, duplicates in db.execute(
            "SELECT id,payload,ack,duplicates FROM receipts WHERE run=?", (run,)
        )
    }
    # The edge logger appends one local detection immediately before make(alert).
    # This order also identifies the source tick of an unsent offline alert.
    local_events = [iter(node["local"]) for node in nodes]
    previous_submit = {}
    gaps = [[] for _ in nodes]
    messages = []
    with (RESULTS / f"{run}.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            mid = row["id"]
            device = int(row["device"])
            node = nodes[device]
            payload, ack, duplicates = receipts.pop(mid, ({}, {}, None))
            first = relative(row["first_send"])
            received = relative(ack.get("received"))
            observed = relative(row["ack"])
            kind = row["kind"]
            if row["run"] != run or (observed is not None and received is None):
                raise ValueError(f"Invalid gateway and receiver join in {run}")
            if payload and (payload["device"], payload["kind"], payload["threshold"]) != (
                device, kind, node["threshold"]
            ):
                raise ValueError(f"Conflicting cloud payload for {mid}")
            if row["cloud_received"] and relative(row["cloud_received"]) != received:
                raise ValueError(f"Conflicting receipt timestamp for {mid}")
            sequence = payload.get("sequence")
            onset = None
            gap = None
            if kind == "alert":
                scheduled, _ = next(local_events[device])
                if sequence is not None and scheduled != sequence * tick:
                    raise ValueError(f"Conflicting alert source time for {mid}")
                sequence = round(scheduled / tick)
            elif first is not None:
                if device in previous_submit:
                    gap = round(first - previous_submit[device], 6)
                    gaps[device].append(gap)
                previous_submit[device] = first
            if kind == "alert" or ack.get("alert"):
                onset = next((a for a, b in node["truth"] if a <= sequence * tick < b), None)
            prior = float(row["rtt_prior"])
            messages.append(dict(
                id=mid, device=device, kind=kind, created=relative(row["created"]),
                first=first, last=relative(row["last_send"]), cloud=received, ack=observed,
                attempts=int(row["attempts"]), queue=int(row["queue"]),
                prior=round(prior, 6) if prior >= 0 else None,
                connected=bool(int(row["connected"])), profile=row["profile"],
                bytes=int(row["payload_bytes"]), qos=int(kind == "alert"),
                pm=payload.get("pm"), threshold=node["threshold"], sequence=sequence,
                cloudAlert=ack.get("alert"), duplicates=duplicates, uploadGap=gap,
                rtt=round(observed-first, 6) if observed is not None else None,
                onset=onset,
                alertDelay=round(observed-onset, 6) if observed is not None and onset is not None else None,
            ))
    if receipts or any(next(it, None) is not None for it in local_events):
        raise ValueError(f"Unmatched receipt or local alert for {run}")
    for node, history in zip(nodes, gaps):
        node["observedUpload"] = round(median(history), 6) if history else None
    return messages


def export_run(record, db):
    run = record["run"]
    if not re.fullmatch("[a-f0-9]{12}", run):
        raise ValueError("Unexpected trial identifier")
    trial = json.loads((RESULTS / f"{run}.json").read_text())
    config = trial["config"]
    if trial["run"] != run or trial.get("stopped") or config.get("replay"):
        raise ValueError("Public replay requires a completed synthetic-input trial")
    nodes = nodes_for(trial)
    messages = messages_for(trial, nodes, db)
    remote = trial["remote"]
    window = config["duration"] * config["tick_seconds"]
    last = max(m[k] for m in messages for k in ("created", "last", "cloud", "ack") if m[k] is not None)
    changes = [dict(at=round(c["at"] - trial["started_at"], 6), profile=c["profile"])
               for c in trial.get("network_changes", [])]
    if sum(m["attempts"] * m["bytes"] for m in messages) != trial["payload_bytes"]:
        raise ValueError(f"Inconsistent application payload for {run}")
    if sum(m["alertDelay"] is not None for m in messages) != remote["detected"]:
        raise ValueError(f"Unmatched remote event count for {run}")
    summary = dict(
        run=run, policy=config["policy"], profile=config["profile"], seed=config["seed"],
        devices=config["devices"], battery=config["battery"], events=remote["events"],
        confirmed=remote["detected"], timely=remote["within_5s"], rate=remote["deadline_rate"],
        mean=remote["mean_s"], p95=remote["p95_s"], bytes=trial["payload_bytes"],
        attempts=trial["publish_attempts"], retries=sum(max(0, m["attempts"]-1) for m in messages),
        peakQueue=max(m["queue"] for m in messages), cloudAlerts=int(record["cloud_alerts"]),
        samples=trial["samples"], tick=config["tick_seconds"], window=window, end=max(window, last),
    )
    return summary, dict(**summary, changes=changes, nodes=nodes, messages=messages)


def write_json(path, data):
    path.write_text(json.dumps(data, allow_nan=False, separators=(",", ":")), encoding="utf8")


def build(site: Path):
    root = site / "network-data"
    destination = root / "mqtt"
    destination.mkdir(parents=True, exist_ok=True)
    index = []
    with closing(sqlite3.connect("file:results/cloud.sqlite?mode=ro", uri=True)) as db:
        with Path("evaluation.csv").open(newline="") as stream:
            for record in csv.DictReader(stream):
                summary, replay = export_run(record, db)
                index.append(summary)
                write_json(destination / f"{summary['run']}.json", replay)
    write_json(root / "mqtt.json", index)
