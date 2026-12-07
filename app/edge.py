"""Local gateway, real MQTT, SQLite outbox, local API and experiment runner."""
import csv,json,os,re,socket,sqlite3,subprocess,threading,time,uuid,math
from pathlib import Path
from contextlib import asynccontextmanager
import paho.mqtt.client as mqtt
from fastapi import FastAPI,HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel,Field
from .sensing import readings
from .core import POLICIES,PROFILES,DEADLINE,trace,intervals,decide,match_alerts

ROOT=Path('results'); ROOT.mkdir(exist_ok=True)
NATIVE = os.environ.get('ALLERLINK_NATIVE') == '1'
stop_requested=threading.Event()
lock=threading.RLock(); state={'running':False}; active=None
client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='allerlink-edge')
client.max_queued_messages_set(1000); client.max_inflight_messages_set(20)
client.reconnect_delay_set(1,4)
connected=False

def on_connect(c,u,f,r,p):
    global connected
    if r==0:
        c.subscribe('allerlink/ack/#',qos=1); connected=True

def on_disconnect(c,u,f,r,p):
    global connected
    connected=False

def on_message(c,u,msg):
    try: a=json.loads(msg.payload)
    except ValueError: return
    with lock:
        if not isinstance(a,dict) or not isinstance(a.get('id'),str): return
        if not isinstance(a.get('received'),(int,float)) or not math.isfinite(a['received']): return
        if type(a.get('sequence')) is not int or type(a.get('device')) is not int: return
        if active and a.get('run')==active.run and 0<=a['device']<active.c.devices:
            active.ack(a)

client.on_connect=on_connect; client.on_disconnect=on_disconnect; client.on_message=on_message

@asynccontextmanager
async def lifespan(app):
    client.connect_async('127.0.0.1' if NATIVE else 'broker',int(os.getenv("ALLERLINK_PROXY_PORT","1884")) if NATIVE else 1883,keepalive=5); client.loop_start()
    yield
    client.disconnect(); client.loop_stop()

app=FastAPI(lifespan=lifespan)

class Config(BaseModel):
    policy:str='adaptive'; profile:str='dynamic'
    devices:int=Field(3,ge=1,le=50); seed:int=Field(42,ge=0,le=100000)
    duration:int=Field(50,ge=45,le=300); threshold:float=Field(45,ge=25,le=75)
    replay:str | None=Field(None,pattern=r'^[a-zA-Z0-9_-]{1,64}$')
    tick_seconds:float=Field(1.0,ge=.1,le=2.0)
    battery:float=Field(70,gt=0,le=100)

def net(profile):
    if NATIVE:
        config = ROOT / 'proxy-profile.json'
        staging = config.with_suffix('.tmp')
        staging.write_text(json.dumps({'profile': profile, 'changed_at': time.time()}))
        for attempt in range(30):
            try:
                staging.replace(config)
                break
            except PermissionError:
                if attempt == 29: raise
                time.sleep(.025)
        return 'loopback-tcp-proxy'
    ip=socket.gethostbyname('broker')
    route=subprocess.check_output(['ip','route','get',ip],text=True)
    iface=re.search(r'\bdev (\S+)',route).group(1)
    delay,loss,rate=PROFILES[profile]
    subprocess.run(['tc','qdisc','replace','dev',iface,'root','netem','delay',delay,'loss',loss,'rate',rate],check=True,capture_output=True,text=True)
    return iface

def reset_net():
    if NATIVE:
        net('normal')
        return
    try:
        ip=socket.gethostbyname('broker'); route=subprocess.check_output(['ip','route','get',ip],text=True)
        iface=re.search(r'\bdev (\S+)',route).group(1)
        subprocess.run(['tc','qdisc','del','dev',iface,'root'],capture_output=True)
    except Exception: pass

def profile_at(profile,t):
    if profile!='dynamic': return profile
    if t<8: return 'normal'
    if t<18: return 'weak'
    if t<26: return 'normal'
    if t<36: return 'offline'
    return 'normal'

class Run:
    def __init__(self,c):
        self.c=c; self.run=uuid.uuid4().hex[:12]; self.start=time.time()
        self.values=[trace(c.seed,d,c.duration) for d in range(c.devices)]
        self.readings=[readings(c.seed,d,v,c.replay) for d,v in enumerate(self.values)]
        self.values=[[row['pm'] for row in rows] for rows in self.readings]
        self.windows=[[] for _ in self.values]
        self.thresholds=[min(75,max(25,c.threshold+(d%3-1)*5)) for d in range(c.devices)]
        self.truth=[[(a*c.tick_seconds,b*c.tick_seconds) for a,b in intervals(v,h)] for v,h in zip(self.values,self.thresholds)]
        self.high=[False]*c.devices; self.next_sample=[0]*c.devices; self.next_upload=[0]*c.devices
        self.local=[[] for _ in self.values]; self.remote=[[] for _ in self.values]
        self.transitions=[]; self.messages={}; self.rtt=None; self.payload_bytes=0; self.attempts=0; self.duplicates=0
        self.samples=0; self.current=[]; self.last_device={}; self.battery=[c.battery]*c.devices
        self.db=sqlite3.connect(ROOT/'outbox.sqlite',check_same_thread=False)
        self.db.execute('CREATE TABLE IF NOT EXISTS pending (id TEXT PRIMARY KEY,run TEXT,payload TEXT,expires REAL,last REAL)'); self.db.commit()
        self.queue_drops=0
        self.model=None
        if c.policy=='ml':
            import joblib
            self.model=joblib.load(ROOT/'delivery.joblib')
    def elapsed(self): return time.time()-self.start
    def ack(self,a):
        m=self.messages.get(a['id'])
        if not m: return
        if m['ack'] is not None: self.duplicates+=1; return
        now=time.time(); m['ack']=now; m['cloud_received']=a['received']; self.rtt=now-m['first_send']
        self.db.execute('DELETE FROM pending WHERE id=?',(a['id'],)); self.db.commit()
        if a.get('alert'): self.remote[int(a['device'])].append((a['sequence']*self.c.tick_seconds,now-self.start))
    def make(self,d,kind,pm,t):
        mid=uuid.uuid4().hex
        m={'id':mid,'run':self.run,'device':d,'kind':kind,'pm':pm,'threshold':self.thresholds[d], 'policy':self.c.policy,'created':time.time(),'sequence':t,'expires':time.time()+30}
        m.update(self.readings[d][t])
        raw=json.dumps(m,separators=(',',':'))
        q=self.db.execute('SELECT COUNT(*) FROM pending WHERE run=?',(self.run,)).fetchone()[0]
        self.messages[mid]={'id':mid,'run':self.run,'device':d,'kind':kind,'created':m['created'],'first_send':None,'last_send':None,'ack':None,'cloud_received':None,'rtt_prior':self.rtt if self.rtt is not None else -1,'connected':int(connected),'queue':q,'payload_bytes':len(raw.encode()),'attempts':0,'profile':profile_at(self.c.profile,t),'seed':self.c.seed,'policy':self.c.policy}
        if kind=='alert':
            if q >= 256:
                self.queue_drops += 1
                return
            self.db.execute('INSERT INTO pending VALUES (?,?,?,?,?)',(mid,self.run,raw,time.time()+30,0)); self.db.commit()
        else: self.send(mid,raw,0)
    def send(self,mid,raw,qos):
        if not connected: return False
        info=client.publish('allerlink/uplink/'+str(self.messages[mid]['device']),raw,qos=qos)
        if info.rc!=mqtt.MQTT_ERR_SUCCESS: return False
        m=self.messages[mid]; now=time.time(); m['last_send']=now
        if m['first_send'] is None: m['first_send']=now
        m['attempts']+=1; self.attempts+=1; self.payload_bytes+=len(raw.encode()); return True
    def flush(self):
        now=time.time()
        self.db.execute('DELETE FROM pending WHERE expires<=?',(now,)); self.db.commit()
        for mid,raw,last in self.db.execute('SELECT id,payload,last FROM pending WHERE run=? ORDER BY expires',(self.run,)).fetchall():
            if now-last>=3 and self.send(mid,raw,1):
                self.db.execute('UPDATE pending SET last=? WHERE id=?',(now,mid))
        self.db.commit()
    def tick(self,t):
        self.flush() # event messages before ordinary telemetry
        self.current=[]; ordinary=[]
        for d,vs in enumerate(self.values):
            if t<self.next_sample[d]: continue
            pm=vs[t]; self.samples+=1; self.battery[d]=max(0,self.battery[d]-.002)
            previous=self.high[d]
            window=self.windows[d]
            window.append(pm)
            del window[:-4]
            trend=(window[-1]-window[0])/max(1,len(window)-1)
            high=pm >= self.thresholds[d]-(2 if previous else 0)
            self.high[d]=high
            q,oldest=self.db.execute('SELECT COUNT(*),MIN(expires) FROM pending WHERE run=?',(self.run,)).fetchone()
            urgent=oldest is not None and oldest-30+DEADLINE-time.time() < 1
            pred=1.0
            if self.model is not None:
                q=self.db.execute('SELECT COUNT(*) FROM pending WHERE run=?',(self.run,)).fetchone()[0]
                pred=float(self.model.predict_proba([[self.rtt if self.rtt is not None else -1,int(connected),q]])[0,1])
            si,ui,_=decide(self.c.policy,high,self.rtt,connected,self.battery[d],pred,q,urgent)
            self.next_sample[d]=t+si
            if high and not previous and self.c.policy!='fixed_cloud':
                self.local[d].append((t*self.c.tick_seconds,self.elapsed())); self.make(d,'alert',pm,t)
            if t>=self.next_upload[d]:
                ordinary.append((d,pm)); self.next_upload[d]=t+ui
            self.current.append({**self.readings[d][t],'trend_per_sample':trend,'device':d,'pm':pm,'threshold':self.thresholds[d],'high':high,'sampling':si,'upload':ui,'battery':round(self.battery[d],2),'predicted':round(pred,3)})
        self.last_device.update({item['device']:item for item in self.current})
        self.current=list(self.last_device.values())
        self.flush()
        for d,pm in ordinary: self.make(d,'sample',pm,t)
    def summary(self):
        def metrics(alerts):
            delays=[x for d in range(self.c.devices) for x in match_alerts(self.truth[d],alerts[d])]
            found=sorted(x for x in delays if x is not None); n=len(delays)
            return {'events':n,'detected':len(found),'missed':n-len(found),'within_5s':sum(x<=DEADLINE for x in found),'deadline_rate':sum(x<=DEADLINE for x in found)/n if n else None,'mean_s':sum(found)/len(found) if found else None,'p95_s':found[math.ceil(.95*len(found))-1] if found else None}
        local=metrics(self.local)
        remote=metrics(self.remote)
        for group in (local,remote):
            group['detection_rate']=group['detected']/group['events'] if group['events'] else None
        if self.c.policy=='fixed_cloud':
            local=dict.fromkeys(local,None)
        return {'energy_model_mJ':0.05*self.samples+0.001*self.payload_bytes,'run':self.run,'stopped':stop_requested.is_set(),'config':self.c.model_dump(),'transport':'loopback TCP stream proxy' if NATIVE else 'Linux NetEm egress','started_at':self.start,'payload_bytes':self.payload_bytes,'publish_attempts':self.attempts,'samples':self.samples,'network_changes':self.transitions,'queue_capacity':256,'queue_drops':self.queue_drops,'duplicate_acks':self.duplicates,'local':local,'remote':remote,'truth':self.truth,'local_times':self.local,'remote_times':self.remote}
    def save(self):
        result=self.summary(); (ROOT/f'{self.run}.json').write_text(json.dumps(result,indent=2))
        rows=list(self.messages.values())
        for m in rows: m['on_time']=int(m['ack'] is not None and m['first_send'] is not None and m['ack']-m['created']<=DEADLINE)
        if rows:
            with (ROOT/f'{self.run}.csv').open('w',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        return result

def worker(c):
    global active,state
    run=None
    try:
        # Configure initial network before starting experiment clock.
        net(profile_at(c.profile,0))
        time.sleep(2)
        with lock: run=Run(c); active=run
        old=None
        for t in range(c.duration):
            if stop_requested.is_set(): break
            target=run.start+t*c.tick_seconds; time.sleep(max(0,target-time.time()))
            p=profile_at(c.profile,t)
            if p!=old:
                net(p); old=p
                run.transitions.append({'profile':p,'at':time.time()})
            with lock:
                run.tick(t); state={'running':True,'run':run.run,'t':t,'profile':p,'connected':connected,'rtt':run.rtt,'payload_bytes':run.payload_bytes,'attempts':run.attempts,'samples':run.samples,'pending':run.db.execute('SELECT COUNT(*) FROM pending WHERE run=?',(run.run,)).fetchone()[0],'recent_messages':[{k:m[k] for k in ('id','device','kind','attempts','ack')} for m in list(run.messages.values())[-5:]],'devices':run.current,'local_alerts':sum(map(len,run.local)),'remote_alerts':sum(map(len,run.remote))}
        # Observe late delivery for a fixed 5 s tail; restore network only afterwards.
        for _ in range(5):
            time.sleep(1)
            with lock: run.flush()
        with lock:
            result=run.save(); active=None
        reset_net()
        with lock: state={**state,'running':False,'result':result}
    except Exception as e:
        reset_net()
        with lock: state={'running':False,'error':str(e)}; active=None
    finally:
        if run: run.db.close()

@app.get('/',response_class=HTMLResponse)
def home(): return Path('app/index.html').read_text(encoding='utf-8-sig')
@app.get('/api/state')
def status():
    with lock: return state
@app.get('/api/results')
def results():
    return [json.loads(p.read_text()) for p in sorted(ROOT.glob('*.json')) if re.fullmatch(r'[0-9a-f]{12}',p.stem)]
@app.post('/api/run')
def start(c:Config):
    global state
    if c.policy not in POLICIES or c.profile not in (*PROFILES,'dynamic'): raise HTTPException(400,'Unknown policy/profile')
    if c.policy=='ml' and not (ROOT/'delivery.joblib').exists(): raise HTTPException(400,'Train model first')
    with lock:
        if state.get('running'): raise HTTPException(409,'Already running')
        stop_requested.clear()
        state={'running':True,'phase':'starting'}
    threading.Thread(target=worker,args=(c,),daemon=True).start(); return {'started':True}







@app.post('/api/stop')
def stop():
    with lock:
        if not state.get('running'):
            raise HTTPException(409,'No active trial')
        stop_requested.set()
    return {'stopping': True}

@app.get('/api/export/{run}')
def export(run:str):
    from fastapi.responses import FileResponse
    if not re.fullmatch(r'[0-9a-f]{12}',run):
        raise HTTPException(404)
    path=ROOT/f'{run}.csv'
    if not path.exists(): raise HTTPException(404)
    return FileResponse(path,filename=path.name,media_type='text/csv')

@app.get('/api/simulation')
def simulation():
    return json.loads(Path('simulation_results/summary.json').read_text())

@app.get('/api/model')
def model_report():
    path=ROOT/'model_report.json'
    return json.loads(path.read_text()) if path.exists() else None






@app.get('/api/findings/{artifact}')
def findings(artifact:str):
    from fastapi.responses import FileResponse
    paths={'comparison.png':Path('figures/mqtt-comparison.png'),
           'evaluation.csv':Path('evaluation.csv'),
           'paired.csv':Path('figures/paired-differences.csv')}
    path=paths.get(artifact)
    if not path or not path.is_file(): raise HTTPException(404)
    return FileResponse(path)
