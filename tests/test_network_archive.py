"""Check the public network replay against the retained experiment archives."""
import csv
import gzip
import json
import math
import sqlite3
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from statistics import mean

import pytest

from app import network_mqtt, network_shared


ROOT = Path(__file__).resolve().parents[1]


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path):
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


@pytest.fixture(scope="module")
def archive(tmp_path_factory):
    site = tmp_path_factory.mktemp("network-site")
    # The service-only Docker image omits the retained research datasets.
    if not (ROOT / "shared_results").exists() and not (ROOT / "results/cloud.sqlite").exists():
        pytest.skip("Requires the complete research checkout")
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(ROOT)
        network_mqtt.build(site)
        network_shared.build(site)
    return site / "network-data"


def test_mqtt_receipt_and_ack_are_independent(archive):
    index = read_json(archive / "mqtt.json")
    evaluation = {r["run"]: r for r in rows("evaluation.csv")}
    assert len(index) == len(evaluation) == 92
    assert {r["run"] for r in index} == set(evaluation)
    db_uri = (ROOT / "results/cloud.sqlite").as_uri() + "?mode=ro"
    missing_ack = unsent = multi_retry = 0
    with closing(sqlite3.connect(db_uri, uri=True)) as db:
        for summary in index:
            run = summary["run"]
            detail = read_json(archive / "mqtt" / f"{run}.json")
            assert all(detail[k] == v for k, v in summary.items())
            start = read_json(ROOT / "results" / f"{run}.json")["started_at"]
            source = {r["id"]: r for r in rows(f"results/{run}.csv")}
            receipts = {mid: json.loads(ack)["received"] for mid, ack in db.execute(
                "SELECT id, ack FROM receipts WHERE run=?", (run,)
            )}
            assert len(detail["messages"]) == len(source)
            assert summary["rate"] == pytest.approx(float(evaluation[run]["ack_deadline"]))
            assert summary["rate"] == summary["timely"] / summary["events"]
            assert summary["bytes"] == sum(int(r["attempts"]) * int(r["payload_bytes"])
                                           for r in source.values())
            assert summary["peakQueue"] == max(int(r["queue"]) for r in source.values())
            for message in detail["messages"]:
                row = source.pop(message["id"])
                stamp = receipts.get(message["id"])
                for field, raw in (("cloud", stamp), ("ack", row["ack"]),
                                   ("first", row["first_send"]), ("last", row["last_send"])):
                    expected = round(float(raw) - start, 6) if raw else None
                    assert message[field] == expected
                    if expected is not None:
                        assert expected <= summary["end"]
                if not row["ack"]:
                    assert message["rtt"] is None and message["alertDelay"] is None
                    missing_ack += stamp is not None
                assert message["attempts"] == int(row["attempts"])
                unsent += message["attempts"] == 0
                multi_retry += message["attempts"] > 2
    assert missing_ack and unsent and multi_retry


@pytest.mark.parametrize("name,source,count,bucket,metrics", [
    ("early", "simulation_results/runs.csv", 800, ("profile", "battery", "policy"),
     {"payload_B": "payload_bytes", "timely": "remote_deadline", "p95": "remote_p95"}),
    ("shared", "shared_results/runs.csv", 840, ("profile", "policy"),
     {key: key for key in ("payload_B", "timely", "p95", "aoi", "jain", "minimum")}),
])
def test_comparisons_preserve_each_archive_metric(archive, name, source, count, bucket, metrics):
    raw = rows(source)
    assert len(raw) == count
    groups = defaultdict(list)
    for row in raw:
        groups[tuple(row[key] for key in bucket)].append(row)
    for summary in read_json(archive / f"{name}.json")["summary"]:
        group = groups.pop(tuple(str(summary[key]) for key in bucket))
        assert summary["runs"] == len(group)
        for field, column in metrics.items():
            values = [float(row[column]) for row in group if row[column]]
            if values:
                assert summary[field] == pytest.approx(mean(values))
            else:
                assert summary[field] is None
    assert not groups


def test_actual_slots_and_fractional_shares(archive):
    config = read_json(ROOT / "shared_results/config.json")
    checked = set()
    with gzip.open(ROOT / "shared_results/raw.jsonl.gz", "rt", encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            if "schedule" in record:
                schedule = record["schedule"]
                pair = read_json(archive / "shared" / f"{record['profile']}-{record['seed']}.json")
                assert pair["input_sha256"] == record["input_sha256"]
                continue
            policy = record["policy"]
            if policy not in ("guarded", "voi_guard"):
                continue
            checked.add((record["profile"], record["seed"], policy))
            assert record["input_sha256"] == pair["input_sha256"]
            slots = [s for s in pair["slots"] if s[policy] is not None]
            assert len(slots) == len(record["attempts"])
            assert pair[policy]["payload_B"] == len(slots) * config["payload_bytes"]
            counts = Counter()
            for slot, attempt in zip(slots, record["attempts"]):
                tick, index, user, born, alert, value, shares, ack, _ = attempt
                assert (slot["tick"], slot["slot"]) == (tick, index)
                assert 0 <= index < schedule[tick]["slots"]
                assert slot[policy] == dict(user=user, born=born, alert=bool(alert),
                                            value=value, shares=shares or None, ack=ack)
                if policy == "voi_guard":
                    assert str(user) in shares
                    assert min(shares.values()) >= config["floor"] - 1e-9
                    assert math.isclose(sum(shares.values()), 1)
                else:
                    assert slot[policy]["shares"] is None
                counts[user] += 1
            for user in pair[policy]["users"]:
                assert user["attemptShare"] == pytest.approx(counts[user["user"]] / len(slots))
    assert len(checked) == len(config["links"]) * len(config["seeds"]) * 2
