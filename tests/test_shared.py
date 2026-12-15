import math
import pytest
from app.shared import shares, value, Message, inputs, run, USERS, SEEDS, POLICIES


def test_pf_active_floor_and_multiplier():
    weights=[100,2,1]
    x=shares(weights)
    assert x==pytest.approx([.90,.05,.05])
    assert shares([1,2,3])==pytest.approx([1/6,2/6,3/6])
    with pytest.raises(ValueError):
        shares([1,2],.51)


def test_value_is_causal_and_personalised():
    alert=Message(0,8,80,True)
    normal=Message(0,8,80,False)
    assert value(alert,8,20,0)>value(normal,8,20,0)
    assert value(alert,8,20,0)>value(alert,8,80,8)
    assert value(alert,8,20,0)>value(alert,14,20,0)


def test_queue_policy_changes_service_and_preserves_truth():
    case=inputs(201,"limited")
    model=dict(bias=-10,coef=[0,0,0])
    trials={p:run(case,p,model) for p in POLICIES}
    assert len({r[0]["events"] for r in trials.values()})==1
    assert all(r[0]["local"]==r[0]["events"] for r in trials.values())
    assert trials["pf"][2]["attempts"]!=trials["equal"][2]["attempts"]
    assert trials["voi_ml"][0]["suppressed"]>0
    assert SEEDS.start>102


def test_total_outage():
    case=inputs(201,"limited")
    for link in case["schedule"]:
        link.update(slots=0,outcomes=[])
    r,users,log=run(case,"voi_guard",None)
    assert r["aoi"]==90.5 and r["timely"]==0
    assert r["p95"] is None and r["jain"] is None
    assert r["local"]==r["events"]>0 and not log["attempts"]
