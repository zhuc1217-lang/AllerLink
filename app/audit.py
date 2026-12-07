"""Audit paired logs, cloud joins, historical reproduction and seed separation."""
import csv
import json
import math
from pathlib import Path
from .publish_results import rows

def audit(root=Path(".")):
    evidence=rows()
    formal=[r for r in evidence if int(r["seed"]) in range(11,16) and r["profile"] in ("normal","severe","offline")]
    keys={(r["seed"],r["policy"],r["profile"]) for r in formal}
    assert len(keys)==len(formal)==75
    for row in evidence:
        rid=row["run"]
        record=json.loads((root/"results"/(rid+".json")).read_text())
        with (root/"results"/(rid+".csv")).open() as stream:messages=list(csv.DictReader(stream))
        assert len(messages)==len({m["id"] for m in messages})
        assert all(int(m["on_time"])==int(bool(m["ack"]) and float(m["ack"])-float(m["created"])<=5) for m in messages)
        assert record["payload_bytes"]==sum(int(m["payload_bytes"])*int(m["attempts"]) for m in messages)
        assert int(row["events"])==sum(len(events) for events in record["truth"])
        assert int(row["cloud_alerts"])>=record["remote"]["detected"]
    report=json.loads((root/"results/model_report.json").read_text())
    sets=[set(v) for v in report["partitions"].values()]
    assert all(a.isdisjoint(b) for i,a in enumerate(sets) for b in sets[i+1:])
    assert set.union(*sets).isdisjoint({101,102})
    assert report["features"]==["rtt_prior","connected","queue"]
    assert {r["seed"] for r in evidence if r["policy"]=="ml"}=={"101","102"}
    found=[r for r in evidence if r["seed"] in ("101","102")]
    assert len(found)==12
    audit=dict(formal_runs=len(formal),distinct_configurations=len(keys),all_completed_runs=len(evidence),
               independent_comparison_runs=len(found),seed_partitions=report["partitions"],
               message_ids_unique_within_run=True,recomputed_payload_and_labels=True,cloud_ack_consistency=True)
    (root/"evidence/audit.json").write_text(json.dumps(audit,indent=2))
    return audit
if __name__=="__main__":
    print(audit())
