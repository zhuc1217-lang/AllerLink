"""Prepare a static, offline research site from recorded evidence."""
import csv
import json
import statistics as st
from pathlib import Path

NAMES={"fixed_cloud":"Fixed Cloud","fixed_edge":"Fixed Edge","event":"Event-triggered",
       "adaptive":"Adaptive","adaptive_guarded":"Guarded Adaptive","ml":"ML-assisted Guarded"}
def rows():
    with Path("evaluation.csv").open() as stream:
        return list(csv.DictReader(stream))
def matrix(data,profile):
    out=[]
    for policy,name in NAMES.items():
        r=[v for v in data if v["policy"]==policy and v["profile"]==profile and
           int(v["seed"]) in range(11,16) and int(v["devices"])==3 and float(v["battery"])==70]
        if r:
            def mean(key):
                vals=[float(v[key]) for v in r if v[key]]
                return st.mean(vals) if vals else None
            out.append(dict(name=name,n=len(r),delivery=mean("remote_delivery"),deadline=mean("ack_deadline"),
                            local=mean("local_rate"),payload=mean("uplink_payload_B"),p95=mean("ack_p95_s")))
    return out
def main():
    site=Path("public")
    site.mkdir(exist_ok=True)
    import shutil
    shutil.copyfile("simulation_viewer.html",site/"simulation.html")
    shutil.copyfile("evaluation.csv",site/"evaluation.csv")
    from .public_views import build
    build()
if __name__=="__main__":
    main()

