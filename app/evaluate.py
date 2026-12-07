"""Match independent cloud receipts to ground truth for every saved native trial."""
import csv
import json
import math
import sqlite3
from pathlib import Path
from .core import match_alerts

def main():
    root=Path("results")
    db=sqlite3.connect(f"file:{(root/'cloud.sqlite').as_posix()}?mode=ro",uri=True)
    out=[]
    for path in sorted(root.glob("????????????.json")):
        if any(ch not in '0123456789abcdef' for ch in path.stem): continue
        run=json.loads(path.read_text())
        if run.get("stopped"):
            continue
        cfg=run["config"]
        by_device=[[] for _ in run["truth"]]
        arrivals=[]
        dup=0
        receipts=0
        for raw,duplicates in db.execute("SELECT ack,duplicates FROM receipts WHERE run=?",(run["run"],)):
            ack=json.loads(raw)
            receipts+=1
            dup+=duplicates
            arrivals.append(ack["received"])
            if ack["alert"]:
                by_device[ack["device"]].append((ack["sequence"]*cfg.get("tick_seconds",1),
                                                  ack["received"]-run["started_at"]))
        delays=[d for events,alerts in zip(run["truth"],by_device) for d in match_alerts(events,alerts)]
        found=sorted(d for d in delays if d is not None)
        n=len(delays)
        restoration=next((b["at"] for a,b in zip(run.get("network_changes",[]),run.get("network_changes",[])[1:])
                          if a["profile"]=="offline" and b["profile"]!="offline"),None)
        after=[t-restoration for t in arrivals if restoration is not None and t>=restoration]
        # Dimensionless descriptive loss with explicit reference scales.
        # Every miss or late receipt incurs the full five-second delay cost.
        D=sum(min(d,5) if d is not None else 5 for d in delays)/(5*n) if n else None
        C=run['payload_bytes']/100000
        E=run['energy_model_mJ']/100
        M=sum(d is None or d>5 for d in delays)/n if n else None
        score=.25*(D+C+E+M) if n else None
        out.append(dict(loss_equal_weights=score,run=run["run"],policy=cfg["policy"],profile=cfg["profile"],seed=cfg["seed"],
                        devices=cfg["devices"],battery=cfg["battery"],events=n,cloud_alerts=len(found),
                        remote_delivery=len(found)/n if n else None,remote_missed=(n-len(found))/n if n else None,
                        cloud_deadline=sum(d<=5 for d in found)/n if n else None,
                        cloud_mean_s=sum(found)/len(found) if found else None,
                        cloud_p95_s=found[math.ceil(.95*len(found))-1] if found else None,
                        local_rate=run["local"]["detection_rate"],ack_deadline=run["remote"]["deadline_rate"],
                        ack_p95_s=run["remote"]["p95_s"],uplink_payload_B=run["payload_bytes"],
                        model_mJ=run["energy_model_mJ"],duplicate_receipts=dup,
                        duplicate_rate=dup/(dup+receipts) if dup+receipts else None,
                        first_cloud_receipt_after_restore_s=min(after,default=None)))
    if out:
        with Path("evaluation.csv").open("w",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=out[0])
            writer.writeheader()
            writer.writerows(out)
    db.close()

if __name__=="__main__":
    main()


