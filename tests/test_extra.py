from app.core import match_alerts

def test_delayed_event_cannot_match_next():
    assert match_alerts([(10,14),(28,40)],[(11,30)])==[20,None]
