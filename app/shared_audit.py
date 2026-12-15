"""Independent reconstruction of simulated service and archived cloud freshness."""
import csv
import gzip
import hashlib
import json
import math
import sqlite3
import statistics as st
from pathlib import Path

import numpy as np

from .shared import OUT, POLICIES, SEEDS, LINKS, SIZE, USERS, DURATION, FLOOR, write_csv


def archive_aoi():
    """Time integral with a virtual fresh state at trial start, including outages."""
    db = sqlite3.connect("file:results/cloud.sqlite?mode=ro",uri=True)
    rows = []
    with Path("evaluation.csv").open() as stream:
        for record in csv.DictReader(stream):
            run = record["run"]
            meta = json.loads(Path(f"results/{run}.json").read_text())
            cfg = meta["config"]
            horizon = cfg["duration"] * cfg["tick_seconds"]
            receipts = [[] for _ in range(cfg["devices"])]
            for raw in db.execute("SELECT ack FROM receipts WHERE run=?", (run,)):
                ack = json.loads(raw[0])
                t = ack["received"] - meta["started_at"]
                if 0 <= t <= horizon:
                    receipts[ack["device"]].append((t, ack["sequence"] * cfg["tick_seconds"]))
            for i, records in enumerate(receipts):
                area = last = stamp = 0.
                for t, generated in sorted(records):
                    assert generated <= t + .001
                    area += (t-last) * ((t+last)/2-stamp)
                    stamp = max(stamp,generated)
                    last = t
                area += (horizon-last) * ((horizon+last)/2-stamp)
                rows.append(dict(run=run,policy=cfg["policy"],seed=cfg["seed"],profile=cfg["profile"],
                                 devices=cfg["devices"],user=i,receipts=len(records),
                                 horizon_s=horizon,aoi_s=area/horizon))
    db.close()
    write_csv(OUT/"mqtt_aoi.csv",rows)


def verify():
    with (OUT/"runs.csv").open() as stream:
        runs=list(csv.DictReader(stream))
    lookup={(r["profile"],int(r["seed"]),r["policy"]):r for r in runs}
    assert len(lookup)==len(runs)==len(POLICIES)*len(LINKS)*len(SEEDS)
    seen=set()
    allocations=0
    with gzip.open(OUT/"raw.jsonl.gz","rt") as stream:
        for line in stream:
            raw=json.loads(line)
            if "schedule" in raw:
                case={k:raw[k] for k in ("traces","schedule")}
                digest=hashlib.sha256(json.dumps(case).encode()).hexdigest()
                assert digest==raw["input_sha256"]
                truth={(i,t) for i,vs in enumerate(raw["traces"]) for t,v in enumerate(vs)
                       if v>=USERS[i].threshold and (t==0 or vs[t-1]<USERS[i].threshold)}
                continue
            key=raw["profile"],raw["seed"],raw["policy"]
            row=lookup[key]
            assert key not in seen and digest==raw["input_sha256"]==row["input_sha256"]
            seen.add(key)
            assert len(raw["attempts"])*SIZE==int(row["payload_B"])
            assert truth=={(i,t) for i,t,_ in raw["events"]}
            confirmed={}
            successes=[0]*len(USERS)
            last=np.zeros((len(USERS),DURATION))
            used=set()
            for tick,slot,i,born,is_alert,score,x,ack,prob in raw["attempts"]:
                assert born<=tick and (tick,slot) not in used
                used.add((tick,slot))
                link=case["schedule"][tick]
                assert (ack is not None)==link["outcomes"][slot]
                if x:
                    assert str(i) in x and min(x.values())>=FLOOR-1e-9 and abs(sum(x.values())-1)<1e-8
                    allocations+=1
                if ack is None:
                    continue
                assert tick<=ack<tick+1
                if is_alert:
                    assert (i,born) in truth and (i,born) not in confirmed
                    confirmed[i,born]=ack-born
                if tick<DURATION:
                    successes[i]+=1
                    last[i,tick]=max(last[i,tick],born)
            assert all(confirmed.get((i,t))==d for i,t,d in raw["events"])
            aoi=np.mean(np.arange(1,DURATION+1)-np.maximum.accumulate(last,axis=1))
            timely=sum(d<=USERS[i].deadline for (i,t),d in confirmed.items())/len(truth)
            jain=sum(successes)**2/(len(USERS)*sum(x*x for x in successes))
            worst=min(sum(confirmed.get((i,t),math.inf)<=user.deadline for j,t in truth if j==i)/
                      sum(j==i for j,t in truth) for i,user in enumerate(USERS))
            ds=sorted(confirmed.values())
            for metric,expected in dict(aoi=aoi,timely=timely,jain=jain,minimum=worst,
                                        p95=ds[math.ceil(.95*len(ds))-1],confirmed=len(ds),local=len(truth)).items():
                assert math.isclose(float(row[metric]),expected), (key,metric)
    assert seen==set(lookup)
    paired=[]
    rng=np.random.default_rng(17)
    validation=[s for s in SEEDS if s>=221]
    for link in LINKS:
        draws=rng.integers(0,len(validation),size=(5000,len(validation)))
        for p in POLICIES[1:]:
            for metric in ("payload_B","timely","aoi","minimum","jain","p95"):
                delta=np.array([float(lookup[link,s,p][metric])-float(lookup[link,s,"guarded"][metric])
                                for s in validation])
                low,high=np.quantile(delta[draws].mean(axis=1),[.025,.975])
                paired.append(dict(profile=link,policy=p,metric=metric,mean_delta=delta.mean(),
                                   lower95=low,upper95=high))
    write_csv(OUT/"paired.csv",paired)
    archive_aoi()
    audit=dict(runs=len(seen),share_vectors_verified=allocations,events=sum(int(r["events"]) for r in runs),
               matching_traces=True,metrics_recomputed=True)
    (OUT/"audit.json").write_text(json.dumps(audit,indent=2))
    print(audit)


if __name__=="__main__":
    verify()
