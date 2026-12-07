"""Deterministic synthetic environment and explainable network policy."""
import random

POLICIES = ('fixed_cloud','fixed_edge','event','adaptive','adaptive_guarded','ml')
PROFILES = {'normal': ('15ms','0%','20mbit'), 'weak': ('100ms','2%','2mbit'),
            'severe': ('200ms','10%','128kbit'), 'offline': ('0ms','100%','20mbit')}
DEADLINE = 5.0  # engineering target; not medical guidance

def trace(seed, device, seconds):
    rng = random.Random(seed * 1009 + device)
    values = []
    for t in range(seconds):
        # two synthetic pollution events; one short, one sustained
        p = 18 + rng.uniform(-2, 2)
        if 10 <= t < 14 or 28 <= t < 40: p = 82 + rng.uniform(-3, 3)
        values.append(round(p, 2))
    return values

def intervals(values, threshold):
    out=[]; start=None
    for t,v in enumerate(values + [float('-inf')]):
        if v >= threshold and start is None: start=t
        if v < threshold and start is not None:
            out.append((start,t)); start=None
    return out

def decide(policy, high, rtt, connected, battery, predicted=1.0, pending=0, urgent=False):
    """Return sample interval, ordinary upload interval, ordinary QoS.
    High-priority transitions are always sent with QoS1 (except cloud baseline).
    """
    if policy.startswith('fixed'): return 1,1,0
    if policy == 'event': return (1,1,0) if high else (3,6,0)
    degraded = not connected or rtt is None or rtt > .15 or battery <= 20 or (policy=='ml' and predicted<.6)
    if policy in ("adaptive_guarded","ml") and (pending >= 3 or urgent):
        degraded = True
    if high: return 1, (5 if degraded else 2), 0
    if policy in ('adaptive_guarded', 'ml'): return 1, (12 if degraded else 6), 0
    return (4,12,0) if degraded else (2,6,0)

def match_alerts(truth, alerts, deadline=DEADLINE):
    """Each alert is assigned to at most one event; late alerts are separate from misses."""
    used=set(); delays=[]
    for start,end in truth:
        candidates=[]
        for i,a in enumerate(alerts):
            if i in used: continue
            if isinstance(a,(list,tuple)):
                source,t=a
                if start<=source<end and t>=start: candidates.append((i,t))
            elif start<=a<end+deadline: candidates.append((i,a))
        if candidates:
            i,t=min(candidates,key=lambda z:z[1]); used.add(i); delays.append(t-start)
        else: delays.append(None)
    return delays


