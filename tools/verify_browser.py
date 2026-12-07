from pathlib import Path
import subprocess,sys,os,time,json,shutil,urllib.request
from playwright.sync_api import sync_playwright
import tempfile
src=Path(__file__).resolve().parents[1]
work=Path(tempfile.mkdtemp(prefix="allerlink-browser-qa-"))
evidence=src/"evidence";work.mkdir(exist_ok=True);evidence.mkdir(exist_ok=True)
for folder in ("app","simulation_results","replay"):
    shutil.copytree(src/folder,work/folder,dirs_exist_ok=True)
env=dict(os.environ, ALLERLINK_NATIVE="1",ALLERLINK_BROKER_PORT="21883",ALLERLINK_PROXY_PORT="21884")
children=[]
base="http://127.0.0.1:18080"
def api(path,cfg=None):
    with urllib.request.urlopen(urllib.request.Request(base+"/api/"+path,
            data=json.dumps(cfg).encode() if cfg is not None else None,headers={"Content-type":"application/json"}),timeout=8) as response:
        return json.load(response)
def done():
    for _ in range(150):
        s=api("state")
        if not s["running"]:
            assert "error" not in s,s
            return s["result"]
        time.sleep(.25)
    raise TimeoutError
try:
    for module in ("app.local_broker","app.proxy","app.cloud","uvicorn"):
        cmd=[sys.executable,"-m",module]
        if module=="uvicorn":cmd+=["app.edge:app","--host","127.0.0.1","--port","18080","--no-access-log"]
        children.append(subprocess.Popen(cmd,cwd=work,env=env))
        time.sleep(.6)
    for _ in range(30):
        try:api("state");break
        except OSError:time.sleep(.3)
    with sync_playwright() as p:
        shell=os.environ.get("CHROMIUM_EXECUTABLE")
        browser=p.chromium.launch(executable_path=shell,headless=True,args=["--no-proxy-server"])
        page=browser.new_page(viewport=dict(width=1280,height=840))
        errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
        page.goto(base)
        page.get_by_role("link",name="Experiment Lab",exact=True).click()
        page.get_by_role("button",name="Start trial").click()
        page.get_by_role("link",name="Intelligent Network",exact=True).click()
        page.wait_for_function("document.getElementById('network').textContent.includes('Connected') && !document.getElementById('network').textContent.includes('Awaiting ACK')")
        page.screenshot(path=str(evidence/"network.png"))
        page.get_by_role("link",name="Experiment Lab",exact=True).click()
        page.get_by_role("button",name="Stop trial").click()
        stopped=done()
        assert stopped["stopped"]
        page.set_viewport_size(dict(width=390,height=844))
        for name in ("Overview","Personal Dashboard","Intelligent Network","Experiment Lab","Research Findings","Methodology & Limitations"):
            page.get_by_role("link",name=name,exact=True).click()
            assert page.locator("main section:visible").count()==1
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),name
        page.get_by_role("link",name="Experiment Lab",exact=True).click()
        page.screenshot(path=str(evidence/"mobile.png"))
        page.get_by_role("link",name="Research Findings",exact=True).click()
        anchor=page.locator("#runs a").first
        with page.expect_download() as download:
            anchor.click()
        filename=download.value.suggested_filename
        assert filename.endswith(".csv")
        browser.close()
    api("run",dict(policy="adaptive_guarded",profile="dynamic",duration=45,tick_seconds=.1,devices=3,replay="beijing_hourly",seed=78))
    history=done()
    assert history["config"]["replay"]=="beijing_hourly"
    tests=dict(browser="Chrome Headless Shell",navigation_views=6,mobile_width=390,console_errors=errors,
               start_stop=stopped["stopped"],download=filename,historical_trial=history["run"])
    assert not errors,errors
    (evidence/"browser-tests.json").write_text(json.dumps(tests,indent=2))
    for suffix in ("json","csv"):
        shutil.copyfile(work/"results"/(history["run"]+"."+suffix),evidence/("historical-replay."+suffix))
    print(tests)
finally:
    for child in reversed(children):
        child.terminate()
        child.wait()



