"""Run from host Python (standard library only); real elapsed-time trials."""
import argparse,json,time,urllib.request

def call(path,body=None):
    req=urllib.request.Request('http://127.0.0.1:8000'+path,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=10) as r: return json.load(r)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--policies',nargs='+',default=['fixed_cloud','fixed_edge','event','adaptive']); p.add_argument('--profiles',nargs='+',default=['normal','dynamic','severe']); p.add_argument('--seeds',nargs='+',type=int,default=[11,22,33,44]); p.add_argument('--devices',type=int,default=3); p.add_argument('--battery',type=float,default=70); args=p.parse_args()
    for seed in args.seeds:
        for profile in args.profiles:
            for policy in args.policies:
                config=dict(seed=seed,profile=profile,policy=policy,devices=args.devices,duration=50,battery=args.battery)
                print('START',config,flush=True); call('/api/run',config)
                while True:
                    time.sleep(3); s=call('/api/state')
                    if not s['running']: break
                if 'error' in s: raise RuntimeError(s['error'])
                r=s['result']; print(r['run'],r['local']['deadline_rate'],r['remote']['deadline_rate'],r['payload_bytes'],flush=True)
                time.sleep(8) # allow reconnect/late messages to drain
if __name__=='__main__': main()
