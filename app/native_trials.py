"""Execute local, real-time service trials and archive service output."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import Request, urlopen

def api(path, config=None):
    req = Request("http://127.0.0.1:8000/api/"+path,
                  data=json.dumps(config).encode() if config is not None else None,
                  headers={"Content-Type":"application/json"})
    with urlopen(req,timeout=5) as response:
        return json.load(response)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--formal",action="store_true")
    parser.add_argument("--resume",action="store_true")
    args = parser.parse_args()
    logdir = Path("results/service_logs")
    logdir.mkdir(parents=True,exist_ok=True)
    processes, streams = [], []
    env = dict(os.environ, ALLERLINK_NATIVE="1", PYTHONUNBUFFERED="1")
    try:
        for module in ["app.local_broker","app.proxy","app.cloud","uvicorn"]:
            stream = (logdir/f"{module}.log").open("a",encoding="utf-8")
            streams.append(stream)
            command = [sys.executable,"-m",module]
            if module == "uvicorn":
                command += ["app.edge:app","--host","127.0.0.1","--port","8000","--no-access-log"]
            processes.append(subprocess.Popen(command,stdout=stream,stderr=subprocess.STDOUT,env=env))
            time.sleep(.5)
        for _ in range(40):
            if any(child.poll() is not None for child in processes):
                raise RuntimeError("Service exited; inspect results/service_logs")
            try:
                api("state")
                break
            except OSError:
                time.sleep(.3)
        def trial(policy,profile,seed,devices=3,battery=70):
            cfg=dict(policy=policy,profile=profile,seed=seed,devices=devices,battery=battery,
                     duration=45,tick_seconds=.1)
            if args.resume:
                for saved in Path('results').glob('????????????.json'):
                    if any(ch not in '0123456789abcdef' for ch in saved.stem): continue
                    prior=json.loads(saved.read_text())
                    if not prior.get('stopped') and all(prior['config'].get(k)==v for k,v in cfg.items()):
                        return prior
            api("run",cfg)
            while (state:=api("state"))["running"]:
                time.sleep(.2)
            if "error" in state:
                raise RuntimeError(state["error"])
            result=state["result"]
            print(result["run"],cfg,result["remote"],flush=True)
            return result
        first=trial("adaptive_guarded","normal",42)
        if first["remote"]["detected"] != first["remote"]["events"]:
            raise RuntimeError("Normal-network smoke test missed an event")
        if args.formal:
            for seed in (11,12,13,14,15):
                for profile in ("normal","severe","offline"):
                    for policy in ("fixed_cloud","fixed_edge","event","adaptive","adaptive_guarded"):
                        trial(policy,profile,seed)
            for profile,devices,battery in [("dynamic",3,70),("weak",3,70),("normal",3,15),("severe",20,70)]:
                trial("adaptive_guarded",profile,16,devices,battery)
            subprocess.run([sys.executable,"-m","app.train"],check=True)
            for seed in (101,102):
                for profile in ("normal","dynamic","severe"):
                    for policy in ("adaptive_guarded","ml"):
                        trial(policy,profile,seed)
    finally:
        for child in reversed(processes):
            child.terminate()
            child.wait()
        for stream in streams:
            stream.close()

if __name__ == "__main__":
    main()


