(() => {
"use strict";
const $ = id => document.getElementById(id);
const cache = window.allerlinkData = Object.create(null);
const pending = new Map();
const policyName = {
  fixed_cloud:"Fixed Cloud", fixed_edge:"Fixed Edge", event:"Event-triggered", adaptive:"Adaptive",
  adaptive_guarded:"Guarded Adaptive", ml:"ML-assisted Guarded", guarded:"Guarded Adaptive",
  equal:"Equal share", priority:"Importance first", pf:"Weighted PF", voi:"VoI",
  voi_ml:"VoI + ML", voi_guard:"Alert-first VoI"
};
const linkName = {
  normal:"Normal", severe:"Severe", weak:"Weak", dynamic:"Dynamic", offline:"Offline",
  limited:"Limited", variable:"Variable", open:"Open"
};
const nameOf = key => policyName[key] || linkName[key] || key;
const seconds = x => x == null ? "—" : x.toFixed(3)+" s";
const percent = (x, places=1) => x == null ? "—" : (100*x).toFixed(places)+"%";
const kb = x => (x/1000).toFixed(2)+" kB";
const nodeName = n => "N"+String(n).padStart(2,"0");
const mean = values => {
  const valid = values.filter(v => v != null);
  return valid.length ? valid.reduce((a,b)=>a+b,0) / valid.length : null;
};
function options(id, entries, value) {
  const select = $(id);
  select.replaceChildren(...entries.map(([key,label]) => new Option(label,String(key))));
  if (entries.some(([key])=>String(key)===String(value))) select.value=String(value);
}
function table(headers, rows) {
  return "<table><thead><tr>"+headers.map(h=>"<th scope='col'>"+h+"</th>").join("")+
    "</tr></thead><tbody>"+rows.map(row=>"<tr>"+row.map(v=>"<td>"+v+"</td>").join("")+"</tr>").join("")+
    "</tbody></table>";
}
function data(path) {
  if (cache[path]) return Promise.resolve(cache[path]);
  if (pending.has(path)) return pending.get(path);
  const task = new Promise((resolve,reject)=>{
    const script=document.createElement("script");
    script.src="network-data/"+path+".js";
    script.onload=script.onerror=()=>{
      script.remove();
      pending.delete(path);
      if (cache[path]) resolve(cache[path]);
      else reject(new Error("Could not load "+path+". Check the connection and reload this page."));
    };
    document.head.append(script);
  });
  pending.set(path,task);
  return task;
}
function showError(err) {
  pause();
  $("error").hidden=false;
  $("error").textContent=err.message;
}
let archive, shared, early, trial, pair;
let playhead=0, playing=false, frame=0, previousTime=0, selected=null, following=true;
let currentMessages=[], trialRequest=0, pairRequest=0;
let metric="attemptShare";
const compact = matchMedia("(max-width: 615px)");
const initialRun="709d5db4742f";
function fillProfiles() {
  options("profile",["severe","normal","weak","offline","dynamic"].map(k=>[k,linkName[k]]),"severe");
  $("profile").onchange=()=>updateRuns();
  $("policy").onchange=()=>updateRuns();
  $("run").onchange=()=>loadTrial().catch(showError);
  updateRuns("adaptive_guarded",initialRun);
}
function updateRuns(policy=$("policy").value, target) {
  const matches=archive.filter(r=>r.profile===$("profile").value);
  const policies=[...new Set(matches.map(r=>r.policy))];
  options("policy",policies.map(k=>[k,policyName[k]]),policies.includes(policy)?policy:"adaptive_guarded");
  const trials=matches.filter(r=>r.policy===$("policy").value).sort((a,b)=>a.seed-b.seed);
  $("runCount").textContent="· "+trials.length+" of "+archive.length;
  options("run",trials.map(r=>[r.run,`Seed ${r.seed} · ${r.devices} nodes · ${r.battery}% · ${r.run}`]),target);
  loadTrial().catch(showError);
}
async function loadTrial() {
  pause();
  const request=++trialRequest;
  $("error").hidden=true;
  for(const id of ["topology","messages","decisions","whatif","metrics"]) $(id).setAttribute("aria-busy","true");
  $("download").disabled=true;
  const r=await data("mqtt/"+$("run").value);
  if (request!==trialRequest) return;
  trial=r;
  for(const id of ["topology","messages","decisions","whatif","metrics"]) $(id).removeAttribute("aria-busy");
  $("download").disabled=false;
  const metrics=[
    ["Alert ACK · P95",seconds(r.p95),r.mean==null?"No confirmed event":"Mean "+seconds(r.mean)],
    ["Timely ACK ≤ 5 s",percent(r.rate,1),`${r.timely} of ${r.events} events on time`],
    ["Peak queue sample",r.peakQueue,"Pending alerts before enqueue"],
    ["Submitted payload",kb(r.bytes),`${r.attempts} publishes · ${r.retries} retries`]
  ];
  $("metrics").innerHTML=metrics.map(([k,v,d])=>`<div><span>${k}</span><strong>${v}</strong><small>${d}</small></div>`).join("");
  $("position").max=r.end;
  $("ticks").innerHTML=r.messages.map(m=>`<i class="${m.kind}" style="left:${100*m.created/r.end}%"></i>`+
    (m.ack==null?"":`<i class="ack" style="left:${100*m.ack/r.end}%"></i>`)).join("");
  $("limit").value=5;
  whatIf();
  options("nodeFilter",[["all","All nodes"],...r.nodes.map(n=>[n.device,nodeName(n.device)])],"all");
  $("kindFilter").value="all";
  selected=null;
  following=true;
  decisionSignature="";
  drawNetwork();
  drawQueue();
  filterMessages(false);
  const firstAlert=r.messages.find(m=>m.onset!=null);
  const intro=firstAlert ? firstAlert.created+.06 : .1;
  seek(Math.min(r.end, r.run===initialRun?1.55:intro));
  $("rule").textContent=decisionRule(r);
}
function whatIf() {
  if (!trial) return;
  const limit=Number($("limit").value);
  const count=trial.messages.filter(m=>m.alertDelay!=null && m.alertDelay<=limit).length;
  $("limitText").textContent=limit.toFixed(1)+" s";
  $("hypothetical").textContent=`${count} of ${trial.events} events on time · ${percent(count/trial.events)}`;
}
function exportTrace() {
  const keys=Object.keys(trial.messages[0]);
  const csv=[keys.join(","), ...trial.messages.map(m=>keys.map(k=>m[k]??"").join(","))].join("\r\n");
  const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));
  const anchor=document.createElement("a");
  anchor.href=url;
  anchor.download="AllerLink-"+trial.run+"-seconds.csv";
  anchor.click();
  setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function pause() {
  playing=false;
  cancelAnimationFrame(frame);
  $("play").textContent="Play";
}
function animate(timestamp) {
  const delta=(timestamp-previousTime)/1000;
  previousTime=timestamp;
  seek(playhead+delta*Number($("speed").value));
  if (playhead>=trial.end) pause();
  else frame=requestAnimationFrame(animate);
}
function togglePlay() {
  if(!trial || playing) return pause();
  if(playhead>=trial.end) seek(0);
  playing=true;
  $("play").textContent="Pause";
  previousTime=performance.now();
  frame=requestAnimationFrame(animate);
}
function recorded(t) {return t!=null && t<=playhead}
function drawQueue() {
  const width=compact.matches?350:950;
  const left=29,right=width-12;
  const x=t=>left+t/trial.end*(right-left);
  const top=Math.max(1,trial.peakQueue);
  const y=q=>58-48*q/top;
  const n=compact.matches?4:8;
  const columns=Array.from({length:n+1},(_,i)=>{
    const t=trial.end*i/n;
    return `<path class="guide" d="M${x(t)} 10V58"/><text x="${x(t)}" y="76" text-anchor="middle">${t.toFixed(1)}</text>`;
  });
  const levels=[...new Set([top,Math.floor(top/2),0])].map(q=>
    `<path class="guide" d="M${left} ${y(q)}H${right}"/><text x="18" y="${y(q)+4}" text-anchor="end">${q}</text>`);
  const dots=trial.messages.map(m=>`<circle cx="${x(m.created)}" cy="${y(m.queue)}" r="3"><title>${seconds(m.created)} · ${nodeName(m.device)} · ${m.queue} pending</title></circle>`);
  $("queuePlot").innerHTML=`<svg viewBox="0 0 ${width} 82" role="img" aria-label="Pending alert samples at message creation. Peak ${trial.peakQueue}.">
    ${columns.join("")}${levels.join("")}${dots.join("")}<path id="queueCursor" d="M0 3V63"/></svg>`;
  $("queuePlot").onclick=e=>{
    const rect=$("queuePlot").getBoundingClientRect();
    pause();
    seek(trial.end*((e.clientX-rect.left)*width/rect.width-left)/(right-left));
  };
}
function seek(time) {
  if (!trial) return;
  playhead=Math.min(trial.end,Math.max(0,time));
  $("position").value=playhead;
  $("clock").textContent=seconds(playhead)+" / "+seconds(trial.end);
  $("position").setAttribute("aria-valuetext",seconds(playhead));
  $("queueCursor").setAttribute("transform",`translate(${29+playhead/trial.end*((compact.matches?350:950)-41)} 0)`);
  const created=trial.messages.filter(m=>recorded(m.created));
  const status=trial.changes.filter(c=>recorded(c.at)).at(-1)?.profile ?? (trial.profile==="dynamic" ? created.at(-1)?.profile : trial.profile);
  const peak=created.at(-1)?.queue;
  $("linkStatus").textContent=`${nameOf(status)||"Initialising"} · Last queue sample ${peak??"—"}`;
  const count=k=>created.filter(m=>recorded(m[k])).length;
  $("counts").textContent=`${created.length} created · ${count("first")} submitted · ${count("cloud")} received · ${count("ack")} ACKs`;
  if(following) {
    const candidates=currentMessages.filter(m=>recorded(m.created));
    const focused=candidates.findLast(m=>m.kind==="alert" && !recorded(m.ack) && m.attempts>0) || candidates.at(-1) || currentMessages[0];
    if(focused!==selected) {
      selected=focused;
      if(selected) $("message").value=selected.id;
      renderStages();
    }
  }
  updateFlow(created,status);
  updateStages();
  updateDecisions(created);
}
function decisionRule(r) {
  let explanation;
  if(r.policy==="fixed_cloud") explanation="Threshold decisions are made at the cloud. No local alert is generated.";
  else if(r.policy==="fixed_edge") explanation="One sample and one routine upload per tick. Threshold crossings also create a QoS 1 alert.";
  else if(r.policy==="event") explanation="A high reading changes sensing from every third tick to every tick and accelerates routine uploads.";
  else {
    explanation=r.policy==="adaptive"?"Adaptive can slow both sensing and telemetry.":"Guarded sensing stays at one tick. Backlog or an imminent deadline can slow routine traffic.";
    explanation+=" Missing or slow prior ACKs (>150 ms), disconnection or battery ≤20% also reduce uploads.";
    if(r.policy==="ml") explanation+=" The ML gate uses a 0.6 probability threshold. Per-decision probabilities were not archived.";
  }
  return explanation+" Sensing rates and upload intervals are policy settings. Observed rates count first telemetry submissions in the sensing window. Gaps are full-run medians.";
}
let decisionSignature="";
function updateDecisions(created) {
  const latest=Array(trial.devices).fill(null);
  for(const m of created) latest[m.device]=m;
  const signature=latest.map(m=>m?.id).join("|");
  if(signature===decisionSignature) return;
  decisionSignature=signature;
  $("decisionTime").textContent="Last message per node · "+trial.samples+" samples in full run";
  const rows=trial.nodes.map(n=>{
    const m=latest[n.device];
    const cadence=values=>values.map(x=>Math.round(x*trial.tick*1000)).join(" / ")+" ms";
    const priority=!m?"—":m.kind==="alert"?"High · alert":m.cloudAlert?"Telemetry · cloud alert":"Telemetry";
    const evidence=[];
    if(m) {
      if (m.pm!=null) evidence.push(`PM ${m.pm} ${m.pm>=m.threshold?"≥":"<"} ${m.threshold}`);
      if (!m.connected) evidence.push("Disconnected");
      if (m.prior==null) evidence.push("No prior ACK");
      else evidence.push("Prior ACK "+Math.round(1000*m.prior)+" ms");
      evidence.push("Queue "+m.queue);
      if(trial.battery<=20) evidence.push("Low battery");
    }
    const sense=n.senseTicks.map(t=>Number((1/(t*trial.tick)).toFixed(2))).join(" / ")+" Hz";
    const submitted=trial.messages.filter(msg=>msg.device===n.device&&msg.kind==="sample"&&msg.first!=null&&msg.first<trial.window).length;
    const observed=(submitted/trial.window).toFixed(2)+" Hz";
    return [nodeName(n.device), priority, sense, cadence(n.uploadTicks),
      observed+" · "+seconds(n.observedUpload),evidence.join(" · ")||"No record yet"];
  });
  const headers=["Node","Last priority","Sensing rule","Upload rule","Rate · median gap","Recorded inputs"];
  $("nodeTable").innerHTML=compact.matches ?
    rows.map(row=>`<div class="nodeRow"><b>${row[0]} · ${row[1]}</b><span>Sensing ${row[2]} · Upload ${row[3]}</span><span>Rate and median gap · ${row[4]}</span><span>${row[5]}</span></div>`).join("") :
    table(headers,rows);
}

function drawNetwork() {
  const mobile=compact.matches;
  const width=mobile?350:950;
  const height=mobile?327:235;
  const green="#14523e", blue="#2e6088";
  const [gx,gy,px,py,bx,by,cx,cy,sx,sy]=mobile
    ? [171,93,296,93,296,249,68,249,171,169]
    : [248,95,466,95,665,95,879,95,248,193];
  const nodeX=mobile?24:41;
  const out=mobile? "M200 93 H296 V249 H100": "M283 95 H840";
  const back=mobile? "M68 219 V190 H106 V31 H171 V64": "M879 62 V27 H248 V61";
  const label=(x,y,text,cls="",anchor="middle")=>
    `<text class="${cls}" x="${x}" y="${y}" text-anchor="${anchor}">${text}</text>`;
  const scale=mobile?.8:1;
  const group=(x,y,shapes,id)=>`<g id="${id}" class="device" transform="translate(${x} ${y}) scale(${scale})">${shapes}</g>`;
  const gateway='<rect x="-28" y="-23" width="56" height="46" rx="3"/><path d="M-27 -7H27 M-27 8H27 M-7 -15H18 M-7 0H18 M-7 16H18"/><g fill="#14523e"><circle cx="-17" cy="-15" r="1.7"/><circle cx="-17" r="1.7"/><circle cx="-17" cy="16" r="1.7"/></g>';
  const proxy='<path d="M-26 -17H26 V17H-26Z M-15 -6H15 L9 -12 M15 6H-15 L-9 12"/>';
  const broker='<circle r="27"/><path d="M-12 11L0 -12L12 11Z M0 -12V3L-12 11M0 3L12 11"/><circle cy="-12" r="4"/><circle cx="-12" cy="11" r="4"/><circle cx="12" cy="11" r="4"/>';
  const cloud='<path d="M-22 16C-42 16 -43 -12 -23 -13C-19 -35 14 -35 18 -13C39 -16 43 16 22 16Z"/><path d="M0 -13V6M-7 -1L0 6L7 -1"/>';
  const db='<path d="M-20 -12V11C-20 20 20 20 20 11V-12 M-20 0C-20 9 20 9 20 0"/><ellipse cy="-12" rx="20" ry="6"/>';
  const n=trial.devices;
  const nodeLabels=[];
  const connections=[];
  if(n<=4) {
    for(let i=0;i<n;i++) {
      const y=gy+(i-(n-1)/2)*(mobile?39:52);
      const bend=mobile?90:154;
      connections.push(`<path class="wire" id="wire${i}" d="M${nodeX+15} ${y}H${bend-20}Q${bend} ${y} ${bend+14} ${(gy+y)/2}T${gx-35} ${gy}"/>`);
      nodeLabels.push(group(nodeX,y,'<circle r="17"/><circle fill="#14523e" r="3.4"/><path d="M-6 -6Q-11 0 -6 6M6 -6Q11 0 6 6"/>',"v"+i));
      nodeLabels.push(label(nodeX+(mobile?22:31),y-7,nodeName(i),"minor","start"));
    }
  } else {
    const spacing=mobile?11:16;
    for(let i=0;i<n;i++) {
      const x=nodeX+(i%4)*spacing-1.5*spacing+(mobile?2:7);
      const y=gy+(Math.floor(i/4)-2)*spacing;
      nodeLabels.push(group(x,y,'<circle r="5"/>',"v"+i));
    }
    connections.push(`<path class="wire" d="M${nodeX+(mobile?25:45)} ${gy}H${gx-30}"/>`);
  }
  const mobileLabel=mobile?"mcaption":"";
  const diag=`<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${n} virtual nodes feed an edge gateway with SQLite alert storage. Uplinks cross a TCP proxy and an MQTT broker to a cloud receiver. Application acknowledgements return to the gateway.">
    <defs>
      <marker id="arrowUp" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L8 4L0 8Z" fill="${green}"/></marker>
      <marker id="arrowDown" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0 0L8 4L0 8Z" fill="${blue}"/></marker>
    </defs>
    ${connections.join("")}
    <path id="outbound" class="wire out" d="${out}" marker-end="url(#arrowUp)"/>
    <path id="inbound" class="wire back" d="${back}" marker-end="url(#arrowDown)"/>
    <path class="wire" d="M${gx} ${gy+23}V${sy-16}" stroke-dasharray="3 3"/>
    ${label(mobile?124:565,mobile?19:17,"Application ACK","label")}
    ${nodeLabels.join("")}
    ${label(mobile?9:9,mobile?164:190,n+" virtual nodes",mobileLabel,"start")}
    ${group(gx,gy,gateway,"gateway")}
    ${group(px,py,proxy,"proxy")}
    ${group(bx,by,broker,"broker")}
    ${group(cx,cy,cloud,"receiver")}
    ${group(sx,sy,db,"sqlite")}
    <rect x="${gx-(mobile?50:63)}" y="${gy+(mobile?25:33)}" width="${mobile?100:126}" height="20" fill="white"/>
    ${label(gx,gy+(mobile?39:48),"Edge Gateway",mobileLabel)}
    ${label(sx+(mobile?0:33),sy+(mobile?32:5),"SQLite",mobileLabel,mobile?"middle":"start")}
    ${label(px,py+(mobile?-30:48),"TCP Proxy",mobileLabel)}
    ${label(bx,by+(mobile?42:48),"MQTT Broker",mobileLabel)}
    ${label(cx,cy+(mobile?42:48),"Cloud Receiver",mobileLabel)}
    ${label(bx,by+(mobile?60:68),"aMQTT","minor")}
    ${label(cx,cy+(mobile?60:68),"First receipt","minor")}
    ${mobile?"":label(px,py+68,"Stream shaping","minor")}
    <g id="packets"></g>
    </svg>`;
  $("diagram").innerHTML=diag;
  for (const id of ["outbound","inbound"]) {
    const path=$(id);
    path.lengthPx=path.getTotalLength();
  }
}
function updateFlow(created,status) {
  const nodes=new Set();
  let outbound=0, inbound=0, waiting=0;
  const markers=[];
  function dot(pathId,fraction,id) {
    const path=$(pathId);
    const point=path.getPointAtLength(path.lengthPx*fraction);
    const fill=pathId==="outbound"?"#147350":"#2e6088";
    markers.push(`<circle class="packet" cx="${point.x}" cy="${point.y}" r="${id===selected?.id?6:4}" fill="${fill}"/>`);
  }
  for (const m of created) {
    if(playhead-m.created<.18) nodes.add(m.device);
    if (m.kind==="alert" && !recorded(m.ack)) waiting++;
    if (m.cloud!=null && recorded(m.first) && !recorded(m.cloud)) {
      outbound++;
      dot("outbound",(playhead-m.first)/(m.cloud-m.first),m.id);
    }
    if (m.ack!=null && recorded(m.cloud) && !recorded(m.ack)) {
      inbound++;
      dot("inbound",(playhead-m.cloud)/(m.ack-m.cloud),m.id);
    }
  }
  $("packets").innerHTML=markers.join("");
  for(const n of trial.nodes) $("v"+n.device).classList.toggle("active",nodes.has(n.device));
  $("gateway").classList.toggle("active",nodes.size>0||inbound>0||outbound>0);
  $("sqlite").classList.toggle("active",waiting>0);
  $("receiver").classList.toggle("active",inbound>0);
  $("outbound").classList.toggle("unavailable",status==="offline");
  $("inbound").classList.toggle("unavailable",status==="offline");
}
function filterMessages(pin=true) {
  const node=$("nodeFilter").value;
  const kind=$("kindFilter").value;
  currentMessages=trial.messages.filter(m=>(node==="all"||m.device===Number(node)) &&
    (kind==="all"||kind===m.kind||(kind==="retry" && m.attempts>1)||(kind==="missing" && m.ack==null)));
  options("message",currentMessages.map(m=>[m.id,`${seconds(m.created)} · ${nodeName(m.device)} · ${m.kind} · ${m.id.slice(0,8)}`]),null);
  $("message").disabled=!currentMessages.length;
  $("follow").disabled=!currentMessages.length;
  const rows=currentMessages.map(m=>[
    `<button class="textbutton" data-id="${m.id}">${m.id.slice(0,8)}</button>`,
    nodeName(m.device),m.kind,seconds(m.created),seconds(m.first),seconds(m.cloud),seconds(m.ack),m.attempts
  ]);
  $("ledgerTable").innerHTML=table(["Trace","Node","Type","Created","First submit","Cloud","ACK","Attempts"],rows);
  $("ledger").querySelector("summary").textContent="Browse "+rows.length+" matching records";
  if(pin) chooseMessage($("message").value);
  else {
    selected=currentMessages[0];
    renderStages();
  }
}
function chooseMessage(id) {
  pause();
  following=false;
  selected=currentMessages.find(m=>m.id===id);
  if(selected) $("message").value=id;
  renderStages();
  seek(selected?.created??playhead);
}
function renderStages() {
  $("follow").setAttribute("aria-pressed",String(following));
  $("follow").textContent=following?"Following replay · Pin message":"Follow replay";
  const m=selected;
  if (!m) {
    $("trace").textContent="No message matches these filters.";
    $("traceNote").textContent="";
    return;
  }
  const stages=[["Created",m.created],["First publish",m.first],["Cloud receipt",m.cloud],["Application ACK",m.ack]];
  if (m.attempts>1) stages.push(["Last retry",m.last]);
  stages.sort((a,b)=>(a[1]??Infinity)-(b[1]??Infinity));
  const buttons=stages.map(([label,t])=>
    `<button class="stage ${t==null?"missing":""}" ${t==null?"disabled":'data-at="'+t+'"'}>${label}<strong>${seconds(t)}</strong></button>`).join("");
  $("trace").innerHTML=`<div class="traceHead"><code>${m.id}</code><span>QoS ${m.qos} · ${m.bytes} B · ${m.attempts} attempt${m.attempts===1?"":"s"}</span></div><div class="stages">${buttons}</div>`;
  const context=[];
  if(m.rtt!=null) context.push("First publish to ACK "+seconds(m.rtt)+".");
  if(m.alertDelay!=null) context.push("Event onset to ACK "+seconds(m.alertDelay)+".");
  if(m.first==null) context.push("No accepted publish recorded.");
  else if(m.cloud==null) context.push("No independent cloud receipt recorded.");
  else if(m.ack==null) context.push("Cloud received the message. No gateway ACK was recorded.");
  if(m.attempts>2) context.push("Intermediate retry times were not logged.");
  if(m.duplicates) context.push("Cloud duplicates: "+m.duplicates+".");
  $("traceNote").textContent=context.join(" ")+" Select a timestamp to seek.";
}
function updateStages() {
  for(const el of $("trace").querySelectorAll("[data-at]")) {
    const past=Number(el.dataset.at)<=playhead;
    el.classList.toggle("past",past);
    el.classList.toggle("future",!past);
  }
}
const pairedPolicies=["guarded","voi_guard"];
const userName=i=>"U"+String(i).padStart(2,"0");
const metricNames={attemptShare:"Transmission share",aoi:"Mean AoI",service:"Timely ACK rate"};
async function loadPair() {
  const request=++pairRequest;
  $("distribution").setAttribute("aria-busy","true");
  $("slot").disabled=true;
  const next=await data("shared/"+$("linkChoice").value+"-"+$("seed").value);
  if(request!==pairRequest) return;
  pair=next;
  $("slot").disabled=false;
  $("distribution").removeAttribute("aria-busy");
  options("slot",pair.slots.map((s,i)=>[i,`Tick ${s.tick} · slot ${s.slot}`]),
    Math.max(0,pair.slots.findIndex(s=>s.tick===9 && s.slot===0)));
  drawPairStats();
  drawSlot();
  drawDistribution();
}
function drawPairStats() {
  const rows=pairedPolicies.map(policy=>{
    const r=pair[policy];
    return [nameOf(policy),percent(r.timely),r.aoi.toFixed(2)+" s",r.jain.toFixed(3),percent(r.minimum),seconds(r.p95)];
  });
  const headers=["Full run","Timely ACK","Mean AoI","Jain index","Worst user","ACK P95"];
  $("pairStats").innerHTML=compact.matches ?
    table(["Full run","Guarded Adaptive","Alert-first VoI"],headers.slice(1).map((h,i)=>[h,rows[0][i+1],rows[1][i+1]])) :
    table(headers,rows);
}
function drawSlot() {
  const slot=pair.slots[Number($("slot").value)];
  const highlight=pairedPolicies.map((policy,i)=>{
    const m=slot[policy];
    const label=`<span class="key ${i?"voi":"base"}">${nameOf(policy)}</span>`;
    if(!m) return `<div>${label}<small>No attempt in this slot.</small></div>`;
    const person=shared.users[m.user];
    return `<div>${label}<br><b>${userName(m.user)}</b> · ${m.alert?"Alert":"Telemetry"} · VoI ${m.value.toFixed(3)}
      <small>Created at ${m.born} s · ${m.ack==null?"No ACK":"ACK at "+seconds(m.ack)}<br>Weight ${person.weight} · Deadline ${person.deadline} s</small></div>`;
  }).join("");
  const v=slot.voi_guard;
  const grants=Object.entries(v?.shares||{});
  const strip=grants.length ? `<div class="grants"><strong>Alert-first VoI · eligible shares at tick ${slot.tick}, slot ${slot.slot}</strong>
    <div class="grantLine" aria-hidden="true">${grants.map(([id,s])=>`<i class="${+id===v.user?"winner":""}" style="width:${s*100}%"></i>`).join("")}</div>
    <div class="grantKey">${grants.map(([id,s])=>`<span class="${+id===v.user?"winner":""}">${userName(id)} ${percent(s)}${+id===v.user?" · sent":""}</span>`).join("")}</div>
    <small>The ${percent(shared.floor,0)} floor applies to eligible shares. Credits accumulate across slots. Guarded assigns no fractional shares.</small></div>`:"";
  $("slotStats").innerHTML=highlight+strip;
}
function drawDistribution() {
  if(!pair) return;
  for(const btn of $("userMetric").children) btn.setAttribute("aria-pressed",String(btn.dataset.metric===metric));
  const duration=metric==="aoi";
  const fmt=x=>duration?x.toFixed(1)+" s":percent(x);
  const all=pairedPolicies.flatMap(k=>pair[k].users.map(u=>u[metric]));
  const max=metric==="service"?1:Math.max(...all);
  const cols=pair.guarded.users.map((u,i)=>{
    const [a,b]=pairedPolicies.map(k=>pair[k].users[i][metric]);
    return `<div class="barCol" title="${userName(i)} · Guarded Adaptive ${fmt(a)} · Alert-first VoI ${fmt(b)}">
      <div class="barSet" aria-hidden="true"><i style="height:${100*a/max}%"></i><i style="height:${100*b/max}%"></i></div>
      <b>${userName(i)}</b><span class="seriesA"><span class="sr">Guarded Adaptive </span>${fmt(a)}</span>
      <span class="seriesB"><span class="sr">Alert-first VoI </span>${fmt(b)}</span></div>`;
  });
  $("distribution").innerHTML='<div class="bars">'+cols.join("")+"</div>";
  const meaning={
    attemptShare:"Share of all transmission attempts in each run, including retries.",
    aoi:"Age of Information is time since the freshest delivered update was generated. Lower is fresher.",
    service:"Fraction of each user’s alerts confirmed by their personal deadline. Worst user is the lowest of these rates."
  };
  $("shareNote").textContent=meaning[metric]+" The Jain index measures equality of delivered counts across 12 users.";
}
function changeDataset() {
  const source=$("dataset").value;
  const profiles=source==="mqtt"?["severe","normal","offline"]:source==="shared"?shared.profiles:early.profiles;
  options("compareLink",profiles.map(k=>[k,linkName[k]]),source==="shared"?"limited":"severe");
  $("batteryControl").hidden=source!=="early";
  compare();
}
function compare() {
  const source=$("dataset").value;
  const link=$("compareLink").value;
  const arrival=source==="early";
  let rows;
  if(source==="mqtt") {
    const matched=archive.filter(r=>r.profile===link&&r.devices===3&&r.battery===70&&r.seed>=11&&r.seed<=15);
    rows=["fixed_cloud","fixed_edge","event","adaptive","adaptive_guarded"].map(policy=>{
      const group=matched.filter(r=>r.policy===policy);
      return {policy, runs:group.length,payload_B:mean(group.map(r=>r.bytes)),timely:mean(group.map(r=>r.rate)),p95:mean(group.map(r=>r.p95))};
    });
    $("scope").textContent="75 matched runs from the 92-run archive · 3 nodes · 70% battery · seeds 11–15 · 5 trials per policy and profile.";
  } else if(arrival) {
    rows=early.summary.filter(r=>r.profile===link&&r.battery===Number($("battery").value));
    $("scope").textContent="800 early simulations · 20 trials per policy, battery level and profile · first remote arrival within 5 s.";
  } else {
    rows=shared.summary.filter(r=>r.profile===link);
    $("scope").textContent="840 shared-link simulations · 12 users · 40 trials per policy and profile · personal deadlines of 3, 5 or 8 s.";
  }
  const scale=k=>Math.max(...rows.map(r=>r[k]??0));
  const mark=(v,max,format)=>v==null?"—":`<span class="mark" aria-hidden="true"><i style="width:${max>0?100*v/max:0}%"></i></span><span class="val">${format(v)}</span>`;
  $("comparison").innerHTML=table(["Policy","Payload",arrival?"Timely arrival":"Timely ACK",arrival?"Arrival P95":"ACK P95"],
    rows.map(r=>[nameOf(r.policy),mark(r.payload_B,scale("payload_B"),kb),mark(r.timely,1,percent),mark(r.p95,scale("p95"),seconds)]));
  $("metricNote").textContent=(arrival?"The early model has no return ACK. ":source==="mqtt"?"Timely means an application ACK within 5 s of event onset. ":"")+
    "Cells average run-level metrics. P95 includes only "+(arrival?"received":"confirmed")+" events. A dash means no observed delay. Payload excludes protocol overhead.";
}
function initialise() {
  fillProfiles();
  $("play").onclick=togglePlay;
  $("restart").onclick=()=>{pause(); seek(0)};
  $("position").oninput=e=>{pause();seek(Number(e.target.value))};
  $("download").onclick=exportTrace;
  $("follow").onclick=()=>{following=!following;renderStages();seek(playhead)};
  for(const id of ["nodeFilter","kindFilter"]) $(id).onchange=()=>filterMessages();
  $("message").onchange=e=>chooseMessage(e.target.value);
  $("trace").onclick=e=>{
    const stage=e.target.closest("[data-at]");
    if(!stage) return;
    pause();
    following=false;
    renderStages();
    seek(Number(stage.dataset.at));
  };
  $("ledgerTable").onclick=e=>{
    const trace=e.target.closest("[data-id]");
    if(trace) chooseMessage(trace.dataset.id);
  };
  $("limit").oninput=whatIf;
  $("resetLimit").onclick=()=>{$("limit").value=5;whatIf()};
  compact.addEventListener("change",()=>{
    if(trial){decisionSignature="";drawNetwork();drawQueue();seek(playhead)}
    if(pair) drawPairStats();
  });
  options("linkChoice",shared.profiles.map(p=>[p,linkName[p]]),"limited");
  options("seed",shared.seeds.map(n=>[n,"Seed "+n]),221);
  for(const id of ["linkChoice","seed"]) $(id).onchange=()=>loadPair().catch(showError);
  $("slot").onchange=drawSlot;
  $("userMetric").innerHTML=Object.entries(metricNames).map(([key,label])=>`<button data-metric="${key}">${label}</button>`).join("");
  $("userMetric").onclick=e=>{
    if(!e.target.dataset.metric) return;
    metric=e.target.dataset.metric;
    drawDistribution();
  };
  loadPair().catch(showError);
  options("battery",early.batteries.map(b=>[b,b+"%"]),70);
  $("dataset").onchange=changeDataset;
  $("battery").onchange=$("compareLink").onchange=compare;
  changeDataset();
}
Promise.all(["mqtt","shared","early"].map(data)).then(values=>{
  [archive,shared,early]=values;
  initialise();
}).catch(showError);
})();
