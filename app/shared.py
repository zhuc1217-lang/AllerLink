"""Paired slotted uplink experiments. All clocks and deliveries here are simulated."""
import csv
import gzip
import hashlib
import json
import math
import random
import statistics as stats
from dataclasses import asdict, dataclass
from pathlib import Path

from scipy.optimize import brentq
from scipy.special import expit

from .core import decide, intervals

OUT = Path("shared_results")
POLICIES = ("guarded", "equal", "priority", "pf", "voi", "voi_ml", "voi_guard")
LINKS = {"open": (5, .02, .10), "limited": (1, .12, .75), "variable": (2, .08, .45)}
SEEDS = range(201, 241)
DURATION = 180
SIZE = 256
FLOOR = .05


@dataclass(frozen=True)
class User:
    threshold: int
    deadline: int
    weight: float
    battery: int


USERS = [User(35, 3, 3., 80), User(50, 5, 1.5, 65), User(65, 8, 1., 15)] * 4


@dataclass(frozen=True)
class Message:
    user: int
    born: int
    pm: float
    alert: bool


def shares(weights, floor=FLOOR):
    """Solve weighted log utility using the KKT multiplier for one unit of service."""
    if not weights or min(weights) <= 0 or floor < 0 or floor * len(weights) > 1:
        raise ValueError("Invalid demand or infeasible service floor")
    if floor * len(weights) == 1:
        return [floor] * len(weights)
    total = sum(weights)
    if min(weights) >= floor * total:
        return [w / total for w in weights]
    def excess(price):
        return sum(max(floor, w / price) for w in weights) - 1
    price = brentq(excess, total / 2, 2 * max(weights) / floor)
    return [max(floor, w / price) for w in weights]


def value(msg, now, last_pm, last_stamp):
    """Only ACKed information and the pending message enter the score."""
    user = USERS[msg.user]
    age = now - msg.born
    limit = user.deadline if msg.alert else 12
    novelty = min(1., abs(msg.pm - last_pm) / user.threshold)
    freshness = math.exp(-age / limit)
    gain = min(1., max(0, msg.born - last_stamp) / 12)
    urgency = min(1., 1 / max(1, limit - age)) if age <= limit else 0
    return user.weight * freshness * (1 + 4 * msg.alert + novelty + gain + 2 * urgency)


def inputs(seed, profile):
    traces = []
    for i in range(len(USERS)):
        rng = random.Random(seed * 101 + i)
        levels = [round(rng.uniform(14, 25), 2) for _ in range(DURATION)]
        for centre in range(9, DURATION - 5, 16):
            start = centre + rng.randrange(-2, 3)
            height = rng.choice([44, 58, 78, 90]) if centre % 32 != 9 else 85
            for t in range(start, start + rng.randint(1, 4)):
                levels[t] = round(height + rng.uniform(-2, 2), 2)
        traces.append(levels)
    rng = random.Random(seed + 17777)
    slots, loss, rtt = LINKS[profile]
    schedule = []
    for t in range(DURATION + 8):
        count = slots
        if profile == "variable":
            count = 0 if 38 <= t % 80 < 46 else (1 if t % 80 < 38 else 4)
        schedule.append(dict(slots=count, rtt=round(rtt * rng.uniform(.85, 1.15), 5),
                             outcomes=[rng.random() >= loss for _ in range(count)]))
    return dict(traces=traces, schedule=schedule)


def predict(model, rtt, connected, count):
    features = [rtt if rtt is not None else -1, int(connected), count]
    return float(expit(model["bias"] + sum(w*x for w, x in zip(model["coef"], features))))


def run(case, policy, model):
    indices = range(len(USERS))
    queues = [[] for _ in USERS]
    stamps = [0 for _ in USERS]
    known = [20. for _ in USERS]
    credit = [0. for _ in USERS]
    next_upload = [0 for _ in USERS]
    high = [False for _ in USERS]
    ages = [0 for _ in USERS]
    delivered = [0 for _ in USERS]
    events = {(i, t): None for i in indices for t, _ in intervals(case["traces"][i], USERS[i].threshold)}
    detected = set()
    logs = []
    last_try = {}
    prior = None
    suppressed = 0
    for t, link in enumerate(case["schedule"]):
        connected = link["slots"] > 0
        alerts = [m for q in queues for m in q if m.alert]
        urgent = any(t - m.born >= 5 for m in alerts)
        forecast = predict(model, prior, connected, len(alerts)) if alerts and policy == "voi_ml" else None
        if t < DURATION:
            for i, user in enumerate(USERS):
                pm = case["traces"][i][t]
                previous = high[i]
                high[i] = pm >= user.threshold - 2 * previous
                sense, upload, _ = decide("adaptive_guarded", high[i], prior, connected,
                                          user.battery, pending=len(alerts), urgent=urgent)
                assert sense == 1
                if high[i] and not previous:
                    queues[i].append(Message(i, t, pm, True))
                    detected.add((i, t))
                if t >= next_upload[i]:
                    next_upload[i] = t + upload
                    queues[i] = [m for m in queues[i] if m.alert]
                    if connected and forecast is not None and forecast < .6:
                        suppressed += 1
                    elif connected:
                        queues[i].append(Message(i, t, pm, False))
        for i in indices:
            queues[i] = [m for m in queues[i] if t - m.born < (30 if m.alert else 12)]
        # Outcomes are indexed by wall-clock slot, independent of the policy.
        receipts = []
        for slot, success in enumerate(link["outcomes"]):
            heads = {}
            for i in indices:
                ready = [m for m in queues[i] if t - last_try.get(m, -3) >= 3]
                if not ready:
                    credit[i] = 0.
                    continue
                if policy == "voi_guard" and any(m.alert for m in ready):
                    ready = [m for m in ready if m.alert]
                def rank(m):
                    if policy.startswith("voi"):
                        return value(m, t, known[i], stamps[i])
                    return (m.alert, -m.born)
                heads[i] = max(ready, key=rank)
            if not heads:
                break
            if policy == 'voi_guard' and any(m.alert for m in heads.values()):
                heads = {i:m for i,m in heads.items() if m.alert}
            active = list(heads)
            scores = {i:value(m,t,known[i],stamps[i]) for i,m in heads.items()}
            fractions = {}
            if policy in ("guarded", "priority"):
                def key(i):
                    m = heads[i]
                    return (m.alert, USERS[i].weight if policy == "priority" else 1, -m.born, -i)
                chosen = max(active, key=key)
            else:
                weights = [USERS[i].weight for i in active]
                if policy == "equal":
                    weights = [1.] * len(active)
                if policy.startswith("voi"):
                    weights = [scores[i] for i in active]
                fractions = dict(zip(active, shares(weights)))
                for i in active:
                    credit[i] += fractions[i]
                chosen = max(active, key=lambda i:(credit[i], -heads[i].born, -i))
                credit[chosen] -= 1
            msg = heads[chosen]
            tx = t + slot * .01
            ack = tx + link["rtt"] if success else None
            logs.append([t,slot,chosen,msg.born,int(msg.alert),round(scores[chosen],5),
                         fractions,ack,forecast])
            if success or not msg.alert:
                queues[chosen].remove(msg)
            else:
                last_try[msg] = t
            if success:
                receipts.append((msg,ack))
        # The largest slot offset plus RTT is below one second.
        for msg,ack in receipts:
            i = msg.user
            prior = link["rtt"]
            if msg.alert:
                events[i,msg.born] = ack - msg.born
            if msg.born > stamps[i]:
                stamps[i] = msg.born
                known[i] = msg.pm
            if t < DURATION:
                delivered[i] += 1
        if t < DURATION:
            for i in indices:
                ages[i] += t + 1 - stamps[i]
    assert detected == set(events)
    users = []
    for i in indices:
        ds = [d for (u,_),d in events.items() if u == i]
        timely = sum(d is not None and d <= USERS[i].deadline for d in ds)
        users.append(dict(user=i,events=len(ds),timely=timely,service=timely/len(ds),
                          delivered=delivered[i],aoi=ages[i]/DURATION))
    delays = sorted(d for d in events.values() if d is not None)
    result = dict(payload_B=SIZE*len(logs), events=len(events), local=len(detected),
                  timely=sum(u["timely"] for u in users)/len(events), confirmed=len(delays),
                  aoi=stats.mean(u["aoi"] for u in users),
                  jain=sum(delivered)**2/(len(USERS)*sum(x*x for x in delivered)) if any(delivered) else None,
                  minimum=min(u["service"] for u in users),
                  p95=delays[math.ceil(.95*len(delays))-1] if delays else None, suppressed=suppressed)
    return result, users, dict(attempts=logs, events=[[i,t,d] for (i,t),d in events.items()])


def write_csv(path, rows):
    with path.open("w",newline="",encoding="utf8") as stream:
        w=csv.DictWriter(stream,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)


def main():
    import joblib
    pipeline = joblib.load("results/delivery.joblib")
    scale, estimator = pipeline.steps[0][1], pipeline.steps[1][1]
    coef = estimator.coef_[0] / scale.scale_
    model = dict(coef=coef.tolist(),bias=float(estimator.intercept_[0]-coef@scale.mean_))
    OUT.mkdir(exist_ok=True)
    config = dict(users=[asdict(u) for u in USERS],links=LINKS,seconds=DURATION,seeds=list(SEEDS),
                  floor=FLOOR,payload_bytes=SIZE,logistic=model,
                  attempts="tick,slot,user,born,alert,value,active_shares,ack_s,forecast",
                  events="user,onset,ack_delay_or_null")
    (OUT/"config.json").write_text(json.dumps(config,indent=2))
    runs, users = [], []
    with gzip.open(OUT/"raw.jsonl.gz","wt",encoding="utf8") as stream:
        for profile in LINKS:
            for seed in SEEDS:
                case = inputs(seed,profile)
                digest = hashlib.sha256(json.dumps(case).encode()).hexdigest()
                meta = dict(profile=profile,seed=seed,input_sha256=digest)
                print(json.dumps(dict(**meta,**case)),file=stream)
                for policy in POLICIES:
                    result, service, raw = run(case,policy,model)
                    key = dict(**meta,policy=policy)
                    runs.append(dict(**key,**result))
                    users.extend(dict(**key,**u) for u in service)
                    print(json.dumps(dict(**key,**raw)),file=stream)
    write_csv(OUT/"runs.csv",runs)
    write_csv(OUT/"users.csv",users)
    means = []
    for profile in LINKS:
        for policy in POLICIES:
            subset=[r for r in runs if r["policy"]==policy and r["profile"]==profile]
            means.append(dict(profile=profile,policy=policy,runs=len(subset),
                              **{k:stats.mean(r[k] for r in subset) for k in result}))
    write_csv(OUT/"summary.csv",means)
    print(len(runs),"paired shared-link trials")

if __name__=="__main__":
    main()
