"""Durable cloud receipt and idempotent event classification before application ACK."""
import json
import math
import os
import re
import sqlite3
import time
from pathlib import Path

import paho.mqtt.client as mqtt


class Receiver:
    def __init__(self, database):
        self.db = sqlite3.connect(database)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS receipts(
                id TEXT PRIMARY KEY, run TEXT, payload TEXT, ack TEXT, duplicates INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS levels(
                run TEXT, device INTEGER, high INTEGER, PRIMARY KEY(run, device));
        """)

    def accept(self, topic, raw):
        msg = json.loads(raw)
        if not isinstance(msg, dict):
            raise ValueError("Expected a JSON object")
        mid, run, device = msg["id"], msg["run"], msg["device"]
        if not (re.fullmatch(r"[0-9a-f]{32}", mid) and re.fullmatch(r"[0-9a-f]{12}", run)
                and type(device) is int and device >= 0 and topic == f"allerlink/uplink/{device}"
                and msg["kind"] in ("sample", "alert") and type(msg["sequence"]) is int
                and all(math.isfinite(msg[k]) for k in ("pm", "threshold", "expires"))):
            raise ValueError("Invalid envelope")
        with self.db:
            row = self.db.execute("SELECT payload,ack FROM receipts WHERE id=?", (mid,)).fetchone()
            if row:
                if json.loads(row[0]) != msg:
                    raise ValueError("Conflicting message ID")
                self.db.execute("UPDATE receipts SET duplicates=duplicates+1 WHERE id=?", (mid,))
                return json.loads(row[1])
            now = time.time()
            alert = msg["kind"] == "alert" and now <= msg["expires"]
            if msg["kind"] == "sample" and msg["policy"] == "fixed_cloud" and now <= msg["expires"]:
                high = msg["pm"] >= msg["threshold"]
                old = self.db.execute("SELECT high FROM levels WHERE run=? AND device=?", (run, device)).fetchone()
                alert = high and not (old and old[0])
                self.db.execute("INSERT OR REPLACE INTO levels VALUES(?,?,?)", (run, device, high))
            ack = dict(id=mid, run=run, device=device, kind=msg["kind"], alert=bool(alert),
                       sequence=msg["sequence"], received=now)
            self.db.execute("INSERT INTO receipts(id,run,payload,ack) VALUES(?,?,?,?)",
                            (mid, run, json.dumps(msg), json.dumps(ack)))
            return ack


def main():
    Path("results").mkdir(exist_ok=True)
    receiver = Receiver("results/cloud.sqlite")
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="allerlink-cloud")
    def connect(c, userdata, flags, reason, properties):
        if reason == 0:
            c.subscribe("allerlink/uplink/#", qos=1)

    def message(c, userdata, packet):
        try:
            ack = receiver.accept(packet.topic, packet.payload)
            c.publish("allerlink/ack/" + ack["run"], json.dumps(ack), qos=1)
        except (ValueError, KeyError, TypeError) as exc:
            print("Invalid uplink", exc, flush=True)

    client.on_connect = connect
    client.on_message = message
    host = "127.0.0.1" if os.environ.get("ALLERLINK_NATIVE") == "1" else "broker"
    client.connect_async(host, int(os.getenv("ALLERLINK_BROKER_PORT","1883")), keepalive=5)
    client.loop_forever(retry_first_connection=True)


if __name__ == "__main__":
    main()

