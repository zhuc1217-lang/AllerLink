"""Shared results for the report and static demonstration."""
import csv
import shutil
from pathlib import Path

LABELS = {"guarded":"Guarded Adaptive","equal":"Equal share","priority":"Importance first",
          "pf":"Weighted PF","voi":"VoI","voi_ml":"VoI + ML","voi_guard":"Alert-first VoI"}


def read(name):
    with (Path("shared_results")/name).open() as stream:
        return list(csv.DictReader(stream))


def comparison(profile):
    return [[LABELS[r["policy"]],f'{float(r["payload_B"])/1000:.2f}',f'{float(r["timely"]):.1%}',
             f'{float(r["aoi"]):.2f}',f'{float(r["jain"]):.3f}',f'{float(r["minimum"]):.1%}',
             f'{float(r["p95"]):.2f}'] for r in read("summary.csv") if r["profile"]==profile]


def paired():
    return {r["metric"]:tuple(float(r[k]) for k in ("mean_delta","lower95","upper95"))
            for r in read("paired.csv") if r["profile"]=="limited" and r["policy"]=="voi_guard"}


def web(site,table):
    # Original figures 9 and 10 from the concise research report.
    for name in ("limited-timely-scatter.png", "limited-timely-ci.png"):
        shutil.copyfile(Path("figures")/name, site/name)
    for name in ("runs.csv","summary.csv","paired.csv","mqtt_aoi.csv"):
        shutil.copyfile(Path("shared_results")/name,site/("shared-"+name))
    panels=[]
    for key,label in [("limited","One slot per second"),("variable","Variable capacity and outages"),("open","Five slots per second")]:
        body=table(["Policy","kB","Timely ACK","AoI (s)","Jain","Worst user","P95 (s)"],comparison(key))
        panels.append(f'<section class="profile" id="{key}"><h3>{label}</h3>{body}</section>')
    return """<article><h2>Scheduling policies across three link profiles</h2>
<p>Shared-link computer simulation · 12 virtual users · 40 seeds · 840 runs. Each comparison holds the trace, personal thresholds and slot outcomes fixed. Every policy samples once per simulated second.</p>
<label>Capacity profile <select id="capacity"><option value="limited">Limited</option><option value="variable">Variable</option><option value="open">Open</option></select></label>"""+"".join(panels)+"""
<script>const capacity=document.getElementById('capacity');function selectProfile(){for(const panel of document.querySelectorAll('.profile'))panel.hidden=panel.id!==capacity.value}capacity.onchange=selectProfile;selectProfile()</script>
<p>Each cell averages 40 run-level statistics. Jain measures equality of delivered counts. Worst user is the minimum per-person timely alert rate within each run. P95 includes confirmed alerts only. AoI measures the age of the newest delivered source timestamp.</p>
<style>
article figure{max-width:840px;margin:20px 0 30px}
article figure img{display:block;width:100%;height:auto}
article figcaption{font-size:14px;line-height:1.5;color:#52655e;margin-top:9px}
</style>
<h3>Overall and worst-user service on the limited link</h3>
<figure>
<a href="limited-timely-scatter.png"><img src="limited-timely-scatter.png" width="840" height="360" alt="Overall and worst-user timely rates were 62.89% and 34.12% for Alert-first VoI, compared with 57.83% and 20.95% for Guarded Adaptive."></a>
<figcaption>One slot per second, 12 users. Each point shows a <a href="shared-summary.csv">limited-link policy mean</a> over all 40 seeds (201–240). VoI and VoI + ML coincide.</figcaption>
</figure>
<h3>Independent validation on the limited link</h3><p>With one slot per second, Alert-first VoI raised timely acknowledgement by 5.56 percentage points versus Guarded Adaptive. The paired bootstrap interval was +3.92 to +7.08 points. Mean age fell 0.64 s while conditional P95 rose 1.98 s. On the open link the interval included zero. The ML gate made no additional transmission changes.</p>
<figure>
<a href="limited-timely-ci.png"><img src="limited-timely-ci.png" width="840" height="254" alt="Alert-first VoI versus Guarded Adaptive. Overall timely rate increased by 5.56 percentage points (95% CI 3.92 to 7.08), and the worst-user rate by 11.97 points (95% CI 6.61 to 17.25)."></a>
<figcaption>Alert-first VoI versus Guarded Adaptive, one slot per second. Dots show <a href="shared-paired.csv">mean paired changes</a> across 20 held-out seeds (221–240). Lines show 95% confidence intervals from 5,000 paired bootstrap resamples.</figcaption>
</figure>
<p><a download href="shared-runs.csv">840 runs</a> · <a download href="shared-summary.csv">Policy means</a> · <a download href="shared-paired.csv">Paired intervals</a> · <a href="https://github.com/zhuc1217-lang/AllerLink/tree/main/shared_results">Raw logs and per-user data</a></p></article>
<h2>Windows MQTT measurements</h2><p>Separate analysis of archived cloud timestamps gives mean Age of Information of 1.24 s for Guarded Adaptive and 1.54 s for Adaptive on the severe three-node profile. This uses a 4.5-second window with a fresh initial state. <a download href="shared-mqtt_aoi.csv">Download reconstructed age by node</a></p>"""

def cohort_view():
    """Aggregate per-user records for a local, read-only policy explorer."""
    import json
    from collections import defaultdict
    from statistics import mean
    users=json.loads(Path("shared_results/config.json").read_text())["users"]
    groups=defaultdict(list)
    for r in read("users.csv"):
        i=int(r["user"])
        groups[(r["profile"],r["policy"],users[i]["deadline"])].append(r)
    values={}
    for (profile,policy,deadline),records in groups.items():
        values.setdefault(profile,{}).setdefault(policy,[]).append(
            [deadline,mean(float(r["service"]) for r in records),mean(float(r["aoi"]) for r in records)])
    options="".join(f'<option value="{k}">{v}</option>' for k,v in LABELS.items())
    return """<h2>Timely confirmation and data age by user deadline</h2>
<p>Each bar shows the timely confirmation rate for four users with the same deadline, averaged over 40 seeds. Your browser reads the results from the archive of 840 simulations.</p>
<label>Link <select id="linkProfile"><option value="limited">Limited</option><option value="open">Open</option><option value="variable">Variable</option></select></label>
<label>Queue scheduler <select id="scheduler">"""+options+"""</select></label>
<div id="groupChart" aria-live="polite"></div>
<script>
const saved="""+json.dumps(values)+""";
const linkProfile=document.getElementById('linkProfile');
const scheduler=document.getElementById('scheduler');
function paintGroups(){
 const target=document.getElementById('groupChart');
 target.replaceChildren();
 for(const [deadline,rate,age] of saved[linkProfile.value][scheduler.value]){
    const row=document.createElement('p');
    row.textContent=deadline+' s deadline · '+(rate*100).toFixed(1)+'% timely · '+age.toFixed(2)+' s mean age';
    const line=document.createElement('span');
    line.style.cssText='display:block;height:10px;background:#e8efec;margin-top:6px';
    const fill=document.createElement('span');
    fill.style.cssText='display:block;height:100%;background:#21654f;width:'+100*rate+'%';
    line.append(fill);row.append(line);target.append(row);
 }
}
linkProfile.onchange=scheduler.onchange=paintGroups;
paintGroups();
</script>"""
