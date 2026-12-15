from pathlib import Path
import json, math, statistics as st
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph
from reportlab.pdfgen.canvas import Canvas
from .publish_results import rows,matrix

data=rows()
out=Path("../AllerLink_Technical_Report.pdf")
c=Canvas(str(out),pagesize=A4)
W,H=A4
ink="#152E40"; green="#17503A"; grey="#546660"
c.setTitle("AllerLink | Adaptive Communication and Edge Intelligence")
def page(number,section,title):
    global y
    c.setFillColor(green);c.setFont("Helvetica-Bold",11);c.drawString(46,H-44,"AllerLink")
    c.setFillColor(grey);c.setFont("Helvetica",10);c.drawRightString(W-46,H-44,"Engineering research report")
    c.setStrokeColor(colors.HexColor("#B6C8BD"));c.line(46,H-57,W-46,H-57)
    c.setFont("Helvetica",9);c.drawString(46,32,section);c.drawRightString(W-46,32,f"{number} / 8")
    y=H-95
    para(title,25,30,green,"Times-Bold")
def para(text,size=11.5,lead=17,color=ink,font="Helvetica"):
    global y
    style=ParagraphStyle("body",fontName=font,fontSize=size,leading=lead,textColor=colors.HexColor(color))
    p=Paragraph(text,style); w,h=p.wrap(W-92,800)
    y-=h;p.drawOn(c,46,y);y-=12
def sub(s):para(s,16,20,green,"Times-Bold")
def finish():
    assert y>=42, f"Page overflow {y}"
    c.showPage()
def chart(records,key,label,scale=1):
    global y
    sub(label)
    vals=[r[key]*scale for r in records]
    peak=max(vals) or 1
    for r,v in zip(records,vals):
        c.setFont("Helvetica",9);c.setFillColor(ink);c.drawString(46,y-9,r["name"])
        c.setFillColor(green);c.rect(165,y-11,245*v/peak,9,fill=1,stroke=0)
        c.setFillColor(ink);c.drawRightString(W-46,y-9,f"{v:,.1f}");y-=20
    y-=12
page(1,"Research motivation","What should a gateway protect when the link degrades?")
para("Human-centred risk-aware adaptive communication and edge intelligence for personal environmental protection",14,19,grey)
para("A short environmental excursion can begin and end during an outage. If a gateway responds to network pressure by slowing its sensor, it may never observe the event. If it keeps sensing and reduces routine transmission, it may still alert locally and retain an event for later delivery.")
sub("Research question")
para("When users share a constrained gateway, how should it divide transmission opportunities between new information and urgent alerts while preserving local detection?")
sub("Three experimental designs")
para("The packaged discrete-time study spans 20 seeds, five policies, four network profiles and two battery levels. We reproduced all 800 rows and their grouped summary. Its channel capacity, loss and delay are model assumptions.")
para(f"The Windows testbed contains {len(data)} completed trials in the evaluated snapshot. Virtual environmental nodes feed a real Paho client, TCP proxy, aMQTT broker and independent cloud receiver. Timestamps record processing and acknowledgement on one host.")
para("A further 840 shared-link simulations compare seven scheduling rules. In held-out one-slot trials, prioritising alerts before applying information value improved timely confirmation by 5.56 percentage points and increased conditional P95 by 1.98 seconds.")
sub("Interpretive boundary")
para("The measured outcome is delivery of an engineering event. The paired studies use synthetic exposure traces and research thresholds. A separate replay used 45 hourly records at each of three Beijing stations (Chen, 2017, UCI dataset 501). No health outcome, clinical sensitivity or wearable notification time was measured.")
para('Source: <a href="https://github.com/zhuc1217-lang/AllerLink" color="#17503A">https://github.com/zhuc1217-lang/AllerLink</a><br/>Demo: <a href="https://zhuc1217-lang.github.io/AllerLink/" color="#17503A">https://zhuc1217-lang.github.io/AllerLink/</a>',10,15)
finish()
page(2,"Architecture and information lifecycle","From a threshold crossing to a durable receipt")
for name,txt in [
("1   Acquisition and truth","Each virtual node has its own environmental series, battery input and threshold. The evaluator scans the complete PM2.5 trace for event intervals. The controller observes only scheduled samples. Historical CSV replay preserves source and observation time when supplied."),
("2   Edge decision","The detector records local threshold crossings, uses a two-unit release band to suppress chatter and retains a four-observation trend. A crossing creates an event identifier. Loss of cloud connectivity leaves the local decision loop running."),
("3   Transport","The gateway serialises regular telemetry at QoS 0. It persists alerts in SQLite and flushes pending alerts before ordinary publishes. Attempts share a single MQTT connection. Queued TCP data can still delay a newly important alert."),
("4   Cloud and return path","The receiver validates the envelope, checks the topic, de-duplicates by ID and commits a receipt. It then publishes an application ACK. The gateway removes the pending record when it sees this confirmation."),
("5   Evaluation","The join from message ID to cloud receipt, source sample and truth interval identifies unique deliveries. A separate join to gateway ACK time measures confirmed delivery. Exported per-message CSV retains unsuccessful candidates.")]:
    sub(name);para(txt)
finish()
page(3,"Controller and evaluation objective","Guard the sensing interval")
para("Fixed Cloud uploads each tick and detects events remotely. Fixed Edge also samples and uploads every tick, adding a local alert. Event-triggered increases sensing and upload intervals in routine conditions. Adaptive also responds to uncertain connectivity and low battery.")
sub("Rule executed at each sampled point")
para("A degraded state is triggered by a missing or slow previous ACK (over 150 ms), disconnected MQTT session, or battery at or below 20%. The guarded controller additionally treats three pending alerts or an imminent queued deadline as pressure. The ML variant adds a predicted timely-ACK probability below 0.6.")
para("Guarded sensing stays at one tick. Routine uploads occur every six ticks under ordinary conditions and every twelve under pressure. During a high-priority interval the upload cadence is two or five ticks respectively. Event creation bypasses the routine upload schedule.")
sub("A cost model for comparison")
para("J = alpha D + beta C + gamma E + delta M",15,20,green,"Courier")
para("D measures delay, C counts submitted payload bytes, E estimates energy, and M penalises missed or late events. The evaluator averages four dimensionless components with equal illustrative weights. It scales capped delay by 5 s, bytes by 100,000 and energy by 100 mJ; misses cost the full delay cap. These weights describe performance and were never fitted. Scheduling remains heuristic.")
sub("Ablation")
para("Comparing Adaptive with Guarded Adaptive tests the effect of preserving routine sensing under pressure, together with the guarded queue rules. Comparing Guarded with ML-assisted Guarded on unseen seeds tests the additional probability rule. Queue pressure and sensing are coupled in the first comparison, limiting causal attribution.")
finish()
page(4,"Implementation and resilience","What an acknowledgement proves")
para("The Windows experiment places a TCP byte-stream proxy between gateway and broker. Each forwarding direction independently delays a chunk and charges its length against a configured byte rate. Offline mode closes the session. The cloud remains connected to the broker.")
para("Normal, weak and severe links add 5, 100 and 350 ms per chunk respectively, with per-direction caps of 2,500,000, 32,000 and 4,000 bytes/s. Chunk boundaries depend on TCP reads. The proxy introduces no controlled IP packet loss.")
para("Integrating age from cloud receipt timestamps over the 4.5-second sensing window gave 1.24 s for Guarded and 1.54 s for Adaptive on the severe three-node link. This reconstruction assumes a fresh initial state. The shared-link simulation uses a separate one-second sampling grid.",10,14)
sub("Offline behaviour")
para("High-priority events stay in a capacity-limited SQLite outbox (256 records per run). Retry spacing is three seconds; TTL is thirty seconds. Retries reuse IDs. The cloud returns the stored ACK for a duplicate and records a duplicate counter. Within-run reconnection was the design target.")
img=Path("evidence/network.png")
if img.exists():
    from PIL import Image
    im=Image.open(img);w,h=im.size
    ht=min(270,(W-92)*h/w);c.drawImage(str(img),46,y-ht,width=ht*w/h,height=ht);y-=ht+8
    para("Figure 1. Browser capture of the local network console during a real experiment. Node readings are synthetic.",9,13,grey)
else:
    sub("Recorded smoke trial")
    smoke=next(r for r in data if r["seed"]=="42")
    para(f"Run {smoke['run']} delivered {smoke['cloud_alerts']} of {smoke['events']} truth events to the cloud. Independent receipts are stored in results/cloud.sqlite. The paired JSON and CSV preserve onset times and message-level evidence.")
finish()
page(5,"Experimental evaluation","A paired comparison on the severe stream profile")
rec=matrix(data,"severe");chart(rec,"payload","Mean submitted uplink payload (bytes per run)")
chart(rec,"deadline","Mean event-to-ACK deadline success (%)",100)
measured={r["name"]:r for r in rec}
ga=measured["Guarded Adaptive"];ad=measured["Adaptive"];fe=measured["Fixed Edge"]
para(f"Guarded and Adaptive achieved {ga['deadline']:.1%} and {ad['deadline']:.1%} timely ACKs respectively. Fixed Edge cloud delivery was {fe['delivery']:.1%}; its timely ACK rate was {fe['deadline']:.1%}. Five environment seeds per policy in the complete matrix. Three virtual devices share one connection, with 45 ticks at 100 ms and a five-second observation tail. Each run includes six ground-truth events. Rates use all six; conditional P95 uses only confirmed events.",10,14)
sim=json.loads(Path("simulation_results/summary.json").read_text())
s=[r for r in sim if r["profile"]=="severe" and r["battery"]==70]
a,b=[next(r for r in s if r["policy"]==p) for p in ("adaptive","adaptive_guarded")]
sub("Historical simulation")
para(f"At 70% battery on the modelled severe channel, Adaptive achieved {a['local_deadline']:.1%} local deadline success and Guarded achieved {b['local_deadline']:.1%}. The underlying interval, channel and event generator differ from the Windows trials.")
finish()
page(6,"Multi-user resource allocation","How much service should each user receive?")
para("Twelve virtual users share one gateway. Four users in each group have a PM2.5 threshold, an alert deadline, a utility weight and a battery setting. The three profiles are (35, 3 s, 3, 80%), (50, 5 s, 1.5, 65%) and (65, 8 s, 1, 15%). These are engineering preferences. Each user keeps one-second local sensing.")
sub("A causal value score")
para("V = w exp(-a / L) [1 + 4 I + N + G + 2 U]",13,18,green,"Courier")
para("Here a is queue age and L is the user deadline for an alert or 12 seconds for telemetry. I marks an alert. N measures the absolute change from the last confirmed value divided by the personal threshold. G measures the increase in source timestamp over the last confirmed timestamp divided by 12 seconds. Both are clipped to [0,1]. U is reciprocal remaining time with a one-second floor and becomes zero after expiry of the deadline.")
sub("A constrained choice at every service opportunity")
para("max  sum w_i log(x_i)    subject to sum x_i = 1, x_i >= 0.05",11,16,green,"Courier")
para("The active set consists of eligible user queues. For a fixed set, concavity gives x_i = max(0.05, w_i / lambda). SciPy solves the scalar budget equation when a floor binds. Each queue accumulates its share. The largest credit wins a 256-byte slot and spends one unit. The bound applies to fractional entitlement. It cannot guarantee a deadline across outages or discrete scheduling.")
sub("What changes between policies")
para("Equal sharing uses unit weights. Weighted proportional fairness (PF) uses personal weights. VoI uses the highest current message score in each queue as its weight. An exploratory result led to an alert-first variant that restricts eligibility to ready alerts whenever any are waiting. Two additional comparators use Guarded alert FIFO and strict user importance. A seventh adds the archived ML gate to VoI.")
finish()
page(7,"Shared-link simulation","Fresher information can leave alerts waiting")
from .shared_display import comparison, paired
para("The new study pairs seven policies across three link profiles and 40 seeds. The table shows mean run statistics on the one-slot-per-second link. Alert deadlines differ by user. Each of the 840 simulated runs includes 180 sensing ticks and eight seconds to observe late confirmations.",11,16)
sub("Limited link  /  40 seeds per policy")
columns=[46,198,257,320,380,438,502]
for j,row in enumerate([["Policy","kB","Timely","AoI (s)","Jain","Min.","P95 (s)"]]+comparison("limited")):
    c.setFont("Helvetica-Bold" if j in (0,7) else "Helvetica",9.5)
    c.setFillColor(green if j in (0,7) else ink)
    for x,v in zip(columns,row):
        c.drawString(x,y-10,v)
    c.line(46,y-16,W-46,y-16)
    y-=23
y-=4
para("Timely counts all alerts. AoI is the age of the most recent source timestamp at the receiver, sampled each second. Jain uses delivered message counts. Min. is the lowest individual timely fraction in a run. P95 conditions on confirmed alerts. Decimal kB include failed and retried attempts.",9,13,grey)
sub("Independent check  /  seeds 221 through 240")
para("Seeds 201 through 220 informed the alert-first modification. The following changes compare alert-first VoI with Guarded on 20 further seeds. Brackets show 95% percentile intervals from 5,000 paired seed resamples.",10.5,15)
for key,label,scale,units in [("timely","Timely ACK",100,"pp"),("minimum","Worst user",100,"pp"),("aoi","Mean age",1,"s"),("p95","Confirmed P95",1,"s"),("payload_B","Payload",1,"B")]:
    delta,low,high=paired()[key]
    c.setFont("Helvetica",10);c.setFillColor(ink);c.drawString(46,y-9,label)
    c.drawString(175,y-9,f"{delta*scale:+.2f} {units}")
    c.drawString(305,y-9,f"[{low*scale:+.2f}, {high*scale:+.2f}]")
    y-=18
y-=8
para("The benefit depends on scarcity. On the open link, the timely-rate interval included zero. Under saturation, plain VoI favoured fresh telemetry over older alerts. Alert priority recovered much of that service, at a cost in tail delay. Percentage-point differences are labelled pp.",10.5,15)
finish()

page(8,"Limitations and programme relevance","From a loopback testbed to a personal network")
m=Path("results/model_report.json")
if m.exists():
    report=json.loads(m.read_text());selected=report["selected"];metrics=report["test"][selected]
    sub("ML-assisted decision")
    para(f"The validation partition selected {selected}. Its independent test contained {metrics['rows']} alert candidates, with balanced accuracy {metrics['balanced_accuracy']:.3f} and F1 {metrics['f1']:.3f}. The three features describe prior ACK time, connectivity and queue length. A permanent outage is an easy negative; it limits generalisation to intermittent field conditions.")
    for p in ["adaptive_guarded","ml"]:
        r=[v for v in data if v['policy']==p and int(v['seed']) in (101,102)]
        if r:para(f"{p}: {len(r)} held-out trials, mean ACK deadline success {st.mean(float(v['ack_deadline']) for v in r):.1%}, mean submitted payload {st.mean(float(v['uplink_payload_B']) for v in r):,.0f} bytes.",10,14)
para("The shared-link extension reused the fitted logistic model without retraining. Its 0.6 gate suppressed no connected routine uploads. VoI and VoI + ML therefore produced identical results. The model learned from different timing and traffic conditions.",10,14)
sub("Limits of inference")
para("The gateway shares a TCP stream across logical nodes. All processes use one computer and a common clock. Submitted payload excludes MQTT headers, ACK traffic and TCP retransmissions. Estimated energy uses illustrative coefficients. Conditional latency hides failures unless paired with the deadline denominator.")
sub("Future experiments")
para("Separate wireless devices would introduce contention and independent battery costs. A wearable endpoint could measure user-visible notification time. Measurements from a current monitor would allow the assumed energy coefficients to be replaced with device-specific values.")
sub("Relevance to intelligent networks")
para("The full lifecycle connects acquisition, local inference, message scheduling, acknowledgement and user-facing timeliness. The research question links communication resource allocation to the cost of missing a person's event. It motivates deeper study of networked sensing, edge computing and statistical evaluation.")
para("The applicant specified the research objectives, comparisons and evaluation criteria. AI assistance covered software implementation, execution, analysis and drafting.",9,13,grey)
finish();c.save()



