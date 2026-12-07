from app.core import trace,intervals,decide,match_alerts

def test_reproducible_trace():
    assert trace(1,0,50)==trace(1,0,50)
    assert trace(1,0,50)!=trace(2,0,50)
    assert intervals(trace(1,0,50),45)==[(10,14),(28,40)]
def test_weak_policy():
    assert decide('adaptive',False,.3,True,90)==(4,12,0)
    assert decide('adaptive',True,.3,True,90)[0]==1
    assert decide('adaptive',False,.03,True,10)==(4,12,0)
def test_matching():
    assert match_alerts([(10,14),(28,40)],[11,35])==[1,7]
    assert match_alerts([(10,14),(28,40)],[11])==[1,None]

def test_guarded_sensing():
    assert decide('adaptive_guarded',False,.3,True,15)==(1,12,0)
    assert decide('adaptive_guarded',True,None,False,15)==(1,5,0)
