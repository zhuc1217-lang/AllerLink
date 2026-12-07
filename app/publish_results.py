"""Prepare a static, offline research site from recorded evidence."""
import csv
import html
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
    data=rows()
    tables=[]
    for profile in ("normal","severe","offline"):
        body=""
        for r in matrix(data,profile):
            pct=lambda v:"—" if v is None else f"{100*v:.1f}%"
            body+=f"<tr><th>{r['name']}</th><td>{r['n']}</td><td>{pct(r['local'])}</td><td>{pct(r['delivery'])}</td><td>{pct(r['deadline'])}</td><td>{r['payload']:,.0f}</td></tr>"
        tables.append(f"<section><h2>{profile.title()} link</h2><div><table><thead><tr><th>Strategy</th><th>Runs</th><th>Local detection</th><th>Cloud delivery</th><th>ACK ≤5 s</th><th>Payload B</th></tr></thead><tbody>{body}</tbody></table></div></section>")
    model=Path("results/model_report.json")
    report=json.loads(model.read_text()) if model.exists() else {}
    modeltext="No completed model evaluation."
    if report:
        name=report["selected"]
        m=report["test"][name]
        modeltext=f"Validation selected {name}. Held-out balanced accuracy was {m['balanced_accuracy']:.3f} across {m['rows']} alerts. Training, validation and test partitions used distinct seeds."
    text="""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>AllerLink | Communication research</title>
<style>*{box-sizing:border-box}body{margin:0;color:#152f3c;background:#fafbf8;font:16px/1.55 system-ui}main{max-width:1040px;margin:auto;padding:24px clamp(16px,5vw,70px) 70px}header{font:bold 27px Georgia;color:#174a38;border-bottom:1px solid #cdd9d2;padding:10px 0}h1{font:normal clamp(36px,6vw,64px)/1.07 Georgia;color:#194536;max-width:760px;margin:52px 0 22px}h2{font:normal 28px Georgia;margin:32px 0 10px}p{max-width:72ch}section div{overflow:auto}table{width:100%;border-collapse:collapse}td,th{text-align:left;font-size:14px;padding:9px 6px;border-bottom:1px solid #dde3df}a{color:#17543f}footer{margin-top:40px}</style><main><header>AllerLink</header><h1>Local alerts under constrained connectivity</h1><p>A gateway can keep sampling when its cloud link fails. These experiments compare five ways to schedule sensing and transmission against the same personalised event deadlines.</p><p><a href="evaluation.csv" download>Download measured trial statistics</a> · <a href="simulation.html">Explore the 800-run historical simulation</a></p><h2>Measured MQTT communication</h2><p>Each table reports equal-weight means across matched environment seeds. Three virtual nodes share a Windows loopback TCP proxy and an aMQTT broker. Each trace tick lasts 100 ms. An event succeeds on time when the gateway receives the application acknowledgement within five seconds of onset.</p>"""
    text+="".join(tables)+"<h2>Predicting a timely acknowledgement</h2><p>"+html.escape(modeltext)+"</p><h2>Interpretation</h2><p>Cloud delivery and acknowledgement can differ when the return path fails. Payload bytes count submitted application data including application retries. The static tables reproduce local experiments; the simulation viewer explores a separate discrete-time model.</p><footer>Virtual sensors · Loopback communication · Engineering thresholds</footer></main>"
    (site/"index.html").write_text(text,encoding="utf-8")
    from .public_views import build
    build()
if __name__=="__main__":
    main()

