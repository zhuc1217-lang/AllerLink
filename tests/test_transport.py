import json
import time
from pathlib import Path

import pytest
from app.cloud import Receiver
from app.core import decide
from app.sensing import readings
from app.edge import Config, Run


def envelope():
    return dict(id="1"*32,run="2"*12,device=0,kind="alert",sequence=2,policy="adaptive_guarded",
                pm=81,threshold=45,expires=time.time()+30)

def test_persistent_dedup(tmp_path):
    path=tmp_path/"cloud.sqlite"
    m=envelope()
    receiver=Receiver(path)
    ack=receiver.accept("allerlink/uplink/0",json.dumps(m))
    receiver.db.close()
    again=Receiver(path)
    assert again.accept("allerlink/uplink/0",json.dumps(m))==ack
    assert again.db.execute("SELECT COUNT(*),duplicates FROM receipts").fetchone()==(1,1)
    again.db.close()

def test_stale_alert_and_validation(tmp_path):
    rx=Receiver(tmp_path/"cloud.sqlite")
    m=dict(envelope(), expires=time.time()-1)
    assert not rx.accept("allerlink/uplink/0",json.dumps(m))["alert"]
    with pytest.raises(ValueError):
        rx.accept("allerlink/uplink/1",json.dumps(m))
    rx.db.close()

def test_guarded_model_keeps_sensing():
    assert decide("ml",False,.01,True,80,.1)==(1,12,0)
    assert decide("ml",False,.01,True,80,.9)==(1,6,0)
    assert decide("adaptive_guarded",False,.01,True,80,pending=3)==(1,12,0)

def test_replay_provenance(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    Path("replay").mkdir()
    Path("replay/test.csv").write_text("device,timestamp,source,pm,pm10,temperature,humidity\n0,2020-01-01T12:00:00,fixture,20,32,22,60\n")
    row=readings(42,0,[0],"test")[0]
    assert row["pm"]==20 and row["source"]=="fixture"

def test_outbox_offline_recovery(tmp_path,monkeypatch):
    from app import edge
    monkeypatch.setattr(edge,"ROOT",tmp_path)
    monkeypatch.setattr(edge,"connected",False)
    run=Run(Config(devices=1))
    run.make(0,"alert",81,10)
    assert run.db.execute("SELECT COUNT(*) FROM pending").fetchone()==(1,)
    sent=[]
    def send(mid,raw,qos):
        sent.append((mid,qos))
        run.messages[mid]["first_send"]=time.time()
        return True
    monkeypatch.setattr(run,"send",send)
    run.flush()
    mid,qos=sent[0]
    assert qos==1
    run.ack(dict(id=mid,received=time.time(),alert=True,device=0,sequence=10))
    assert run.db.execute("SELECT COUNT(*) FROM pending").fetchone()==(0,)
    run.db.close()
