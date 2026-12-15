"""Build the six public views from measured artifacts; all links work offline."""
import csv
import html
import json
import sqlite3
from pathlib import Path
from .publish_results import matrix,rows
from .shared_display import web, cohort_view, paired
from . import network_site

def dashboard(run, samples):
    """Plot only the archived node receipts on their original tick scale."""
    return f"""<h1>One node, one recorded trial</h1>
<p>Archived readings from virtual node 0 in measured MQTT run {run}. The environmental values are synthetic. The transport timestamps were measured.</p>
<style>
#reading {{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;font-weight:400;font-size:15px}}
#reading small {{font:14px system-ui;color:#52655e}}
#pos {{display:block;width:100%;accent-color:#17553f;margin:8px 0}}
#pmPlot {{display:block;width:100%;height:218px;font:12px system-ui;fill:#415b53}}
#sampleInfo {{font-weight:600;color:#174431}}
@media(max-width:640px){{#reading {{grid-template-columns:1fr 1fr}} #reading strong {{font-size:28px}}}}
</style>
<output id="reading" class="stats" for="pos">
<span>PM2.5<strong><span id="pm"></span> <small>µg/m³</small></strong></span>
<span>PM10<strong><span id="pm10"></span> <small>µg/m³</small></strong></span>
<span>Temperature<strong><span id="temperature"></span> <small>°C</small></strong></span>
<span>Relative humidity<strong><span id="humidity"></span> <small>%</small></strong></span>
</output>
<h2>PM2.5 by source tick</h2>
<svg id="pmPlot" role="img" aria-label="PM2.5 in micrograms per cubic metre at archived source ticks. The highlighted point follows the recorded receipt."></svg>
<label for="pos">Recorded receipt <span id="sampleInfo"></span>
<input id="pos" type="range" min="0" value="0" max="{len(samples)-1}" step="1"></label>
<p style="font-size:14px;color:#52655e">The line connects {len(samples)} archived readings at their recorded ticks. The dashed line marks the personal threshold of {samples[0]['threshold']} µg/m³.</p>""" + """
<script>
const records=""" + json.dumps(samples) + """;
const get=id=>document.getElementById(id);
const slider=get('pos'), plot=get('pmPlot');
const lastTick=records[records.length-1].sequence;
const ceiling=Math.ceil(Math.max(...records.map(d=>Math.max(d.pm,d.threshold)))/20)*20;
const x=t=>36+t/lastTick*(plot.clientWidth-54);
const y=v=>184-v/ceiling*162;
function draw(){
  const right=x(lastTick);
  let lines='<text x="0" y="12">µg/m³</text>';
  for(let v=0;v<=ceiling;v+=20){
    lines+='<path d="M36 '+y(v)+'H'+right+'" stroke="#dce5df"/>'+
      '<text x="29" y="'+(y(v)+4)+'" text-anchor="end">'+v+'</text>';
  }
  for(let tick=0;tick<=lastTick;tick+=5){
    lines+='<text x="'+x(tick)+'" y="205" text-anchor="middle">'+tick+'</text>';
  }
  const points=records.map(d=>x(d.sequence)+','+y(d.pm)).join(' ');
  plot.innerHTML=lines+
    '<path d="M36 '+y(records[0].threshold)+'H'+right+'" stroke="#687b72" stroke-dasharray="5 4"/>'+
    '<polyline fill="none" stroke="#17553f" stroke-width="2" points="'+points+'"/>'+
    records.map(d=>'<circle r="3" fill="#17553f" cx="'+x(d.sequence)+'" cy="'+y(d.pm)+'"/>').join('')+
    '<circle id="selectedPoint" r="6" fill="#164731" stroke="white" stroke-width="2"/>';
  show();
}
function show(){
  const i=Number(slider.value), record=records[i];
  for(const field of ['pm','pm10','temperature','humidity']) get(field).textContent=record[field];
  get('sampleInfo').textContent=(i+1)+' of '+records.length+' · Tick '+record.sequence+' · '+record.kind;
  slider.setAttribute('aria-valuetext',get('sampleInfo').textContent+' · PM2.5 '+record.pm+' µg/m³');
  get('selectedPoint').setAttribute('cx',x(record.sequence));
  get('selectedPoint').setAttribute('cy',y(record.pm));
}
slider.oninput=show;
window.addEventListener('resize',draw);
draw();
</script>"""


def build():
    site=Path("public")
    pages=[("index","Overview"),("personal","Personal Dashboard"),("network","Intelligent Network"),("lab","Experiment Lab"),("findings","Research Findings"),("method","Methodology & Limitations")]
    data=rows()
    with sqlite3.connect("file:results/cloud.sqlite?mode=ro",uri=True) as db:
        run=next(r["run"] for r in data if r["seed"]=="42")
        samples=[json.loads(p) for p, in db.execute("SELECT payload FROM receipts WHERE run=? AND json_extract(payload,'$.device')=0 ORDER BY json_extract(payload,'$.sequence')",(run,))]
    def table(head,body):
        return "<div class=scroll><table><thead><tr>"+"".join("<th>"+html.escape(v)+"</th>" for v in head)+"</tr></thead><tbody>"+"".join("<tr>"+"".join("<td>"+html.escape(str(v))+"</td>" for v in row)+"</tr>" for row in body)+"</tbody></table></div>"
    css="""*{box-sizing:border-box}body{margin:0;background:white;color:#17313d;font:17px/1.6 system-ui,sans-serif}header,main,footer{max-width:1080px;margin:auto;padding:24px clamp(18px,5vw,64px)}header{border-bottom:1px solid #b6c9bd}.brand{font:700 32px Georgia;color:#143f31;text-decoration:none}nav{display:flex;flex-wrap:wrap;gap:8px 22px;margin-top:18px}nav a{font-size:14px;text-decoration:none}nav [aria-current]{border-bottom:2px solid}a{color:#17553f}h1{font:normal clamp(40px,6vw,66px)/1.04 Georgia;color:#163e31;max-width:800px;margin:24px 0}h2{font:normal 28px Georgia;color:#193e32;margin:32px 0 8px}p{max-width:75ch}table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:9px;border-bottom:1px solid #dce5df;font-size:15px}.scroll{overflow:auto}.stats,.route{display:flex;flex-wrap:wrap;gap:20px 40px;border-block:1px solid #d0dbd4;padding:18px 0}.stats strong{display:block;font:34px Georgia;color:#164731}label{display:block;margin:16px 0}input,select,button{font:inherit}input{max-width:100%}output{display:block;color:#174431;font-weight:600;margin:20px 0}footer{font-size:13px;color:#52655e}"""
    def write(key,body):
        nav="".join(f'<a href="{k}.html" '+('aria-current="page"' if k==key else '')+'>'+html.escape(v)+'</a>' for k,v in pages)
        title=dict(pages)[key]
        (site/(key+".html")).write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)} | AllerLink</title><style>{css}</style><header><a class="brand" href="index.html">AllerLink</a><nav>{nav}</nav></header><main>{body}</main><footer>AllerLink · Engineering research prototype · <a href="https://github.com/zhuc1217-lang/AllerLink">Code and data</a></footer></html>',encoding="utf-8")
    delta = paired()
    write("index",f"""<h1>Scheduling air quality alerts on a shared link</h1>
<p>A gateway can detect a spike in PM2.5 even while its connection to the cloud is down. AllerLink measures the time from the start of the event until the gateway receives an acknowledgement from the cloud.</p>
<h2>Independent limited-link simulation</h2>
<p>Alert-first VoI compared with Guarded Adaptive across 20 held-out seeds (221–240). Twelve users shared one transmission slot per second.</p>
<style>
#results {{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;font-size:15px}}
@media(max-width:760px){{#results {{grid-template-columns:1fr 1fr;font-size:14px}} #results strong {{font-size:clamp(24px,6vw,32px)}}}}
</style>
<div class="stats" id="results">
<div><strong>{delta['timely'][0]*100:+.2f} pp</strong>Timely alert ACK rate</div>
<div><strong>{delta['minimum'][0]*100:+.2f} pp</strong>Worst-user timely rate</div>
<div><strong>{format(delta['aoi'][0], '+.2f').replace('-', '−')} s</strong>Mean AoI</div>
<div><strong>{delta['p95'][0]:+.2f} s</strong>Conditional P95 delay</div>
</div>
<p style="font-size:14px;color:#52655e">Changes are paired means. Rates are in percentage points (pp). AoI measures the age of information. P95 includes only confirmed alerts.</p>
<h2>Alert priority and confirmation delay</h2>
<p>When the gateway ranked all messages by information value, it sometimes sent a new reading ahead of a waiting alert. Alert-first VoI gives ready alerts priority over routine readings. Compared with Guarded Adaptive, it improved the timely confirmation rate for the worst-served user. The 95th percentile of delay among confirmed alerts also increased.</p>
<h2>Delivery and acknowledgement in the MQTT trials</h2>
<p>On the severe three-node profile, Fixed Edge delivered all 30 events to the cloud. None of the application acknowledgements reached the gateway by the five-second deadline. Both adaptive policies confirmed all 30 on time.</p>
<p>The study covers 840 shared-link simulations across seven policies, 800 reproduced simulations and {len(data)} measured MQTT trials.</p>
<a href="findings.html">Compare simulated and measured results →</a>""")
    write("personal",dashboard(run,samples))
    write("network",network_site.build(site))
    write("lab","""<h1>Sampling interval and event detection</h1><p>Interactive browser simulation. A virtual sensor samples every N ticks. The event lasts three ticks, starting at tick 11. Adjust the intervals to see whether the sensor observes it and how often telemetry would be scheduled over 45 ticks.</p><label>Sense every <input id=sense type=number min=1 max=15 value=1> ticks</label><label>Upload opportunity every <input id=upload type=number min=1 max=20 value=6> ticks</label><output id=result></output><script>function calc(){if(!sense.value||!upload.value||!sense.checkValidity()||!upload.checkValidity()){result.textContent='Enter whole numbers within the displayed ranges.';return}let first=null,count=0,next=0;for(let t=0;t<45;t+=Number(sense.value)){if(t>=11&&t<14&&first===null)first=t;if(t>=next){count++;next=t+Number(upload.value)}}result.textContent=(first===null?'Event missed':'Local detection at tick '+first+', delay '+(first-11)+' ticks')+' · '+count+' routine uploads scheduled.'}sense.oninput=upload.oninput=calc;calc()</script><p>This small model runs entirely in your browser. It opens no MQTT session and generates no measurements for the research dataset.</p><a href="simulation.html">Explore the separate 800-run simulation archive</a>"""+cohort_view())
    findings="<h1>Freshness, fairness and delivery</h1>"+web(site,table)+"<p>Five paired environment seeds per policy and profile. Percentages use all ground-truth events. Bytes count submitted application payload per trial, including application retries.</p>"
    for profile in ("normal","severe","offline"):
        findings+="<h2>"+profile.title()+" link</h2>"+table(["Policy","Local detection","Cloud delivery","ACK ≤5 s","Payload B"],[[r["name"],"N/A" if r["local"] is None else f'{r["local"]:.0%}',f'{r["delivery"]:.0%}',f'{r["deadline"]:.1%}',round(r["payload"])] for r in matrix(data,profile)])
    write("findings",findings+'<h2>ML-assisted scheduling</h2><p>The selected logistic regression attained 0.875 balanced accuracy on 72 held-out alerts. Both controllers achieved 100% timely confirmation across the independent paired trials. No timely-confirmation improvement was observed.</p><a download href="evaluation.csv">Download anonymised trial metrics (CSV)</a>')
    write("method","<h1>Methods and limits of inference</h1><h2>Measured communication</h2><p>Windows-native Paho, an aMQTT broker and independent cloud receiver exchanged real messages over loopback. A bidirectional TCP proxy delayed and rate-limited stream chunks or closed sessions. Every 100 ms advances one synthetic trace tick. The acknowledgement deadline is five wall-clock seconds.</p><p>The 92 trials comprise one smoke run, 75 formal comparisons, four supplemental trials and 12 held-out controller comparisons. Node count, battery and concentrations are virtual. Estimated energy uses assumed coefficients.</p><h2>Shared resource optimisation</h2><p>Seven policies compete for equal-sized 256-byte slots. A weighted logarithmic utility model allocates at least 5% of fractional service to each eligible queue. Credits convert shares into packet choices. Class priority can exclude routine queues while alerts wait. The floor concerns scheduling opportunities; delivery depends on link outcomes and waiting time.</p><p>The score combines personal importance, alert status, novelty since the last confirmed observation, freshness, timestamp gain and deadline pressure. All 12 users retain one-second sensing. This extension runs in a discrete-time model. Its 840 runs are separate from the 92 measured MQTT trials.</p><h2>Historical and browser simulations</h2><p>The historical study reproduced 800 discrete-time runs. Its channel loss and capacity are model parameters. The interactive lab illustrates sensing cadence through a separate browser calculation. Neither simulation contributes MQTT measurements.</p><h2>Open validation</h2><p>Docker and Linux NetEm are supplied as configuration for future packet-level experiments. Hardware power, independent radios, user-visible notifications and field performance remain unmeasured.</p>")
