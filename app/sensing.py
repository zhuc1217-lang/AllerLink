"""Replay per-node chronological historical rows, retaining source and timestamp."""
import csv
import math
import random
from pathlib import Path

def readings(seed, device, pm_values, replay):
    if replay:
        path = Path("replay") / (replay + ".csv")
        with path.open(encoding="utf-8-sig",newline="") as stream:
            rows = [r for r in csv.DictReader(stream) if int(r["device"]) == device]
        if len(rows) < len(pm_values):
            raise ValueError(f"Insufficient historical rows for node {device}")
        result = []
        previous = None
        from datetime import datetime
        for row in rows[:len(pm_values)]:
            stamp = datetime.fromisoformat(row["timestamp"])
            if previous is not None and stamp <= previous:
                raise ValueError("Timestamps must increase per node")
            previous = stamp
            values = {k:float(row[k]) for k in ("pm","pm10","temperature","humidity")}
            if not all(map(math.isfinite,values.values())) or not row["source"].strip():
                raise ValueError("Historical rows need finite readings and provenance")
            result.append(dict(values,source=row["source"],timestamp=row["timestamp"]))
        return result
    rng = random.Random(7919*seed+device)
    return [dict(pm=pm,pm10=round(pm+rng.uniform(4,15),2),
                 temperature=round(22+rng.uniform(-1,1),2),humidity=round(55+rng.uniform(-3,3),2),
                 source="synthetic") for pm in pm_values]
