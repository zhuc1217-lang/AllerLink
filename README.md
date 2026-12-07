# AllerLink

[Public research demonstration](https://zhuc1217-lang.github.io/AllerLink/) · [Source repository](https://github.com/zhuc1217-lang/AllerLink)
## Human-centred adaptive communication for personal environmental protection

### Project motivation and research question
A gateway can warn a person about a local threshold crossing even when a remote service is unreachable. Routine sensor traffic competes with short-lived alerts for the same connection. How much routine traffic can a gateway avoid while preserving timely local detection and cloud delivery?

### System architecture
Seeded virtual nodes or chronological CSV replay → local detector and policy → SQLite event outbox → MQTT broker → independent cloud receiver and receipt database → application ACK. A loopback FastAPI console reads gateway state. Node identities share one gateway connection. The default synthetic environment generates PM2.5, PM10, temperature and relative humidity. Detection uses PM2.5, a personalised threshold and a 2 µg/m³ release band. The dashboard exposes a four-observation trend. Thresholds are research settings.

### Installation and quick start
Use Python 3.12 and a virtual environment in the repository. From Windows PowerShell:

    python -m venv .venv
    .\.venv\Scripts\python -m pip install -r requirements.txt amqtt==0.12.2
    .\.venv\Scripts\python -m pytest -q
    .\.venv\Scripts\python -m app.native_trials

The last command starts the loopback broker, TCP proxy, cloud receiver and HTTP server as separate processes, runs a three-device smoke trial, checks its six remote events, and shuts down those processes. To keep the console open, install Mosquitto and run the following command. The broker and API bind only to loopback. Use a fresh results directory for each campaign to avoid pooling repeated configurations.

    .\start-windows.ps1 -Python .\.venv\Scripts\python.exe -Broker mosquitto
    # Open http://127.0.0.1:8000

Docker alternative for a Linux kernel with NetEm support:

    docker compose up --build
    docker compose exec edge python -m pytest -q

Native and Docker results describe different impairments. The native proxy delays and rate-limits each forwarded TCP stream chunk in both directions; the offline profile closes sessions. The Docker gateway shapes outgoing packets on its broker-facing interface. Docker execution remains to be verified on a suitable host.

### Experimental reproduction
    python -m app.simulate
    python -m app.native_trials --formal
    python -m app.evaluate
    python -m app.aggregate

The deterministic simulation writes 800 runs in simulation_results. The MQTT campaign uses seeds 11–15, three virtual devices, normal/severe/offline profiles, and five policies. Native trials use 45 synthetic ticks at 100 ms each, two induced episodes per node, a five-second observation tail, a five-second wall-clock deadline, three-second retry spacing and 30-second TTL. A fresh trial resets controller state. The broker and gateway MQTT client remain alive across the campaign. Supplemental trials vary network transitions, node count or battery. Application timing depends on OS scheduling and TCP connection history.

Set the API run parameter replay to a local file stem to read replay/<stem>.csv. Supply device,timestamp,source,pm,pm10,temperature,humidity. Each node needs at least duration rows with strictly increasing ISO timestamps. One row advances per tick. Record the original sampling interval, citation and replay speed with any external dataset. The delivered campaign uses synthetic measurements throughout.

### Methodology
Fixed Cloud detects threshold crossings at the cloud; Fixed Edge samples and uploads every tick. Event-triggered changes intervals with event state. Adaptive can reduce sensing as well as uploads. Guarded Adaptive preserves one-tick sensing and adjusts routine uploads using observed ACK duration, connectivity, queue pressure and battery. A newly detected event gets priority and QoS 1. ML-assisted Guarded adds a probability estimate to the resource rule. The inference features are prior ACK duration, connectivity and pending queue size at decision time.

For comparison define J = αD + βC + γE + δM. D is successful alert delay, C is attempted uplink payload bytes, E is illustrative energy in mJ, and M counts missed or late events. The evaluator also exports an illustrative equal-weight score using mean capped cloud delay divided by 5 seconds (a miss costs the full 5 seconds), payload divided by 100,000 bytes, estimated energy divided by 100 mJ and the fraction late or missed. Components are reported separately so weights and reference scales can be reconsidered. Averaging per-run scores estimates the empirical expected loss. The implemented scheduling rules are heuristics. Energy uses 0.05 mJ per sample plus 0.001 mJ per submitted byte. Wire-level retransmissions, sleep states and radio hardware power are unmeasured.

### Results and evidence
Open evaluation.csv for independently joined cloud receipts and gateway truth. For each run, results/<id>.csv contains pre-decision features, payload bytes, attempts and ACK status. Its JSON contains config, onset intervals, local detections and end-to-end ACK timing. Cloud SQLite retains the first receipt and duplicate count. P95 excludes misses; deadline success includes all events. Local metrics are inapplicable to Fixed Cloud. Run the individual-seed comparison before interpreting aggregate rankings. Open simulation_viewer.html for the original simulation only.

### Limitations and future work
Physical sensors, person-facing wearable notifications, link-layer traffic and hardware energy require device measurements. Multiple logical nodes exercise gateway contention on one TCP stream. The lossless loopback path plus proxy gives controlled congestion and cuts; field wireless fading remains untested. SQLite event retention supports within-trial reconnect. Full gateway-process resumption would also require restoring the run clock, node state and pending-message index. The static demo contains research findings only. Keep NET_ADMIN and anonymous MQTT within the isolated local environment.

### Research ownership
AI assistance covered code changes, execution, data processing and drafting. Applicant review should establish which design decisions and experiments the applicant can independently explain or reproduce. Preserve source logs with any submitted figures.

### Independent receipt statistics and figures
Run python -m app.evaluate, python -m app.figures and python -m app.publish_results after the campaign. The last command generates public/index.html and the CSV it links. Host only public/ on a static server. The downloadable statistics contain aggregate run information, and the static site uses local assets. The dynamic lab and broker are local-only.

The native matrix uses the same episode timing for every seed. Seeds alter concentration noise, and all episodes are well above threshold. Seed isolation protects against record-level leakage but offers limited evidence of environmental diversity. Reconnect scheduling and OS load can influence inter-run outcomes. Recovery latency is available only in trials recording an actual offline-to-online profile timestamp and a subsequent cloud receipt. It measures time from restoration to first received application message.

The historical CSV excerpt is attributed in HISTORY_SOURCE.md. PM2.5, PM10, temperature and dew point come from archived hourly records. Relative humidity is derived. The historical excerpt is distinct from the comparison campaign.

The supplied ML artifact is locally generated. Reproduce it from the logs before independent review. The model predicts timely acknowledgement conditional on an alert candidate, including alerts generated during disconnection.


### Browser verification and report
Install playwright, run python -m playwright install chromium, then python tools/verify_browser.py. The script starts isolated loopback services, tests mobile navigation, starts and stops a trial through the browser, downloads a CSV and runs the archived Beijing data. Set CHROMIUM_EXECUTABLE to use a local Chromium executable. The diagnostic working directory uses a temporary location.

With reportlab installed, python -m app.report generates the six-page A4 PDF one directory above the checkout. Generate evaluation.csv and capture the browser evidence first.
