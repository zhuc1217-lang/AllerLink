"""Fast discrete-time application-layer simulation; not MQTT or packet measurement.
Run: python -m app.simulate. Same traces for each policy, deterministic channel outcomes.
"""
import csv, json, math, random, statistics, hashlib
from pathlib import Path
from .core import decide, intervals, match_alerts, DEADLINE
POLICIES=['fixed_cloud','fixed_edge','event','adaptive','adaptive_guarded']
PROFILES=['normal','weak','dynamic','severe']
SEEDS=list(range(11,31)); DURATION=90; DEVICES=12
# application-message delivery assumptions (not packet loss probabilities)
CHANNEL={'normal':(.04,.005,16000),'weak':(.3,.12,2400),'severe':(1.0,.35,800),'offline':(0,1,0)}

def random01(*args):
    return int.from_bytes(hashlib.sha256(repr(args).encode()).digest()[:8],'big')/2**64

def profile_at(profile,t):
    if profile!='dynamic':return profile
    return 'normal' if t<15 or t>=65 else 'weak' if t<35 else 'offline' if t<55 else 'severe'

def trajectory(seed,d):
    rng=random.Random(seed*1009+d); shift=rng.randrange(-3,4)
    return [round(20+rng.uniform(-3,3)+(42 if 12+shift<=t<15+shift else 0)+(65 if 40+shift<=t<53+shift else 0)+(30 if 70+shift<=t<77+shift else 0),2) for t in range(DURATION)]

def run(seed,profile,policy,battery):
    vals=[trajectory(seed,d) for d in range(DEVICES)]; thresholds=[35,50,70]*(DEVICES//3)
    truth=[intervals(v,h) for v,h in zip(vals,thresholds)]
    local=[[] for _ in vals]; remote=[[] for _ in vals]; seen=set(); cloud_state=[False]*DEVICES
    next_sample=[0]*DEVICES; next_upload=[0]*DEVICES; high=[False]*DEVICES
    queue=[]; arrivals=[]; payload=0; samples=0; peak=0; retries=0; dropped=0
    # exact serialized application payload sizes fixed for fair comparison, not wire bytes
    def enqueue(d,t,p,kind):
        queue.append(dict(d=d,t=t,p=p,kind=kind,attempt=0,next=t,size=180 if kind=='alert' else 240))
    for t in range(DURATION+5):
        ch=profile_at(profile,t); delay,loss,capacity=CHANNEL[ch]
        for a in sorted([a for a in arrivals if a[0]<=t],key=lambda a:a[0]):
            _,m=a; key=(m['d'],m['t'],m['kind']); d=m['d']
            if key not in seen:
                seen.add(key)
                if m['kind']=='alert': remote[d].append((m['t'],a[0]))
                elif policy=='fixed_cloud':
                    h=m['p']>=thresholds[d]
                    if h and not cloud_state[d]: remote[d].append((m['t'],a[0]))
                    cloud_state[d]=h
            if m in queue:queue.remove(m)
        arrivals=[a for a in arrivals if a[0]>t]
        if t<DURATION:
            for d in range(DEVICES):
                if t<next_sample[d]:continue
                p=vals[d][t]; samples+=1; h=p>=thresholds[d]; prev=high[d]; high[d]=h
                si,ui,_=decide(policy,h,2*delay if ch!='offline' else None,ch!='offline',battery)
                next_sample[d]=t+si
                if h and not prev and policy!='fixed_cloud':
                    local[d].append((t,t+.005)); enqueue(d,t,p,'alert')
                if t>=next_upload[d]:enqueue(d,t,p,'sample'); next_upload[d]=t+ui
        peak=max(peak,len(queue))
        for m in sorted(queue.copy(),key=lambda m:(m['kind']!='alert',m['t'],m['d'])):
            if m['kind']=='alert' and t-m['t']>=30:queue.remove(m);dropped+=1;continue
            if m['next']>t:continue
            if m['size']>capacity:
                if m['kind']=='sample':queue.remove(m);dropped+=1
                continue
            capacity-=m['size'];payload+=m['size'];m['attempt']+=1
            if m['attempt']>1:retries+=1
            ok=random01(seed,m['d'],m['t'],m['kind'],m['attempt'],t)>=loss
            if ok:
                arrivals.append((t+delay+m['size']/CHANNEL[ch][2],m));m['next']=t+3
                if m['kind']=='sample':queue.remove(m)
            elif m['kind']=='alert':m['next']=t+3
            else:queue.remove(m);dropped+=1
    def metric(alerts):
        ds=[x for tr,al in zip(truth,alerts) for x in match_alerts(tr,al)]
        good=sorted(x for x in ds if x is not None)
        return dict(events=len(ds),missed=len(ds)-len(good),deadline=sum(x<=DEADLINE for x in good)/len(ds),p95=good[math.ceil(.95*len(good))-1] if good else None)
    return dict(seed=seed,profile=profile,policy=policy,battery=battery,payload_bytes=payload,samples=samples,peak_queue=peak,retries=retries,dropped=dropped,**{f'{s}_{k}':v for s,a in [('local',local),('remote',remote)] for k,v in metric(a).items()})

def main():
    out=Path('simulation_results');out.mkdir(exist_ok=True)
    rows=[run(s,p,a,b) for s in SEEDS for p in PROFILES for a in POLICIES for b in (15,70)]
    with (out/'runs.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    summary=[]
    for p in PROFILES:
      for a in POLICIES:
       for b in (15,70):
        r=[r for r in rows if (r['profile'],r['policy'],r['battery'])==(p,a,b)]
        summary.append(dict(profile=p,policy=a,battery=b,runs=len(r),**{k:statistics.mean([x[k] for x in r if x[k] is not None]) if any(x[k] is not None for x in r) else None for k in ['payload_bytes','samples','local_deadline','remote_deadline','local_missed','remote_missed','remote_p95','peak_queue','retries']}))
    (out/'summary.json').write_text(json.dumps(summary,indent=2));print(len(rows),'simulated runs')
if __name__=='__main__':main()
