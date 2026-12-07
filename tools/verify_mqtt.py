"""Real QoS 1 repeat across a TCP interruption, with independent SQLite verification."""
import json
import os
from pathlib import Path
import queue
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import paho.mqtt.client as mqtt

def main():
    src=Path(__file__).resolve().parents[1]
    tmp=Path(tempfile.mkdtemp(prefix="allerlink-mqtt-test-"))
    (tmp/"results").mkdir()
    env=dict(os.environ, ALLERLINK_NATIVE="1",ALLERLINK_BROKER_PORT="22883",
             ALLERLINK_PROXY_PORT="22884",PYTHONPATH=str(src)+os.pathsep+os.environ.get("PYTHONPATH",""))
    procs=[]
    client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id="verify-"+uuid.uuid4().hex[:8])
    client.reconnect_delay_set(1,2)
    ready=threading.Event(); lost=threading.Event(); replies=queue.Queue()
    run=uuid.uuid4().hex[:12]
    def connect(c,u,flags,reason,props):
        if reason==0:c.subscribe("allerlink/ack/"+run,1)
    def disconnect(c,u,flags,reason,props):
        ready.clear();lost.set()
    client.on_connect=connect
    client.on_disconnect=disconnect
    client.on_subscribe=lambda *args:ready.set()
    client.on_message=lambda c,u,p:replies.put(json.loads(p.payload))
    def network(value):
        target=tmp/"results/proxy-profile.json"
        new=target.with_suffix(".new");new.write_text(json.dumps(dict(profile=value)))
        for attempt in range(30):
            try:new.replace(target);return
            except PermissionError:
                if attempt==29:raise
                time.sleep(.025)
    try:
        network("normal")
        for module in ("app.local_broker","app.proxy","app.cloud"):
            procs.append(subprocess.Popen([sys.executable,"-m",module],cwd=tmp,env=env))
            time.sleep(.8)
        client.connect_async("127.0.0.1",22884,keepalive=5);client.loop_start()
        assert ready.wait(15),"connect timeout"
        mid=uuid.uuid4().hex
        alert=dict(id=mid,run=run,kind="alert",pm=80,threshold=45,policy="adaptive_guarded",device=0,
                   sequence=10,created=time.time(),expires=time.time()+30)
        def send():
            info=client.publish("allerlink/uplink/0",json.dumps(alert),qos=1)
            info.wait_for_publish(timeout=5)
            return replies.get(timeout=10)
        first=send()
        network("offline")
        assert lost.wait(8),"proxy did not close TCP"
        network("normal")
        restored=time.time()
        assert ready.wait(12),"reconnect timeout"
        repeated=send()
        confirmed=time.time()
        assert repeated==first and first["alert"]
        with sqlite3.connect(tmp/"results/cloud.sqlite") as conn:
            counts=conn.execute("SELECT COUNT(*),SUM(duplicates) FROM receipts WHERE id=?",(mid,)).fetchone()
        assert counts==(1,1),counts
        result=dict(run=run,message_id=mid,first_ack=first,repeated_ack=repeated,receipt_rows=counts[0],
                    duplicate_uplinks=counts[1],restore_to_repeat_ack_seconds=confirmed-restored)
        out=src/"evidence";out.mkdir(exist_ok=True)
        (out/"mqtt-reconnect-dedup.json").write_text(json.dumps(result,indent=2))
        print(json.dumps(result))
    finally:
        client.disconnect();client.loop_stop()
        for child in reversed(procs):child.terminate();child.wait()
if __name__=="__main__":main()
